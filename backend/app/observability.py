"""Structured, redacted logging, request correlation and security headers.

Nothing here records a message, a token, a password, an authorization header or a request body. HTTP access lines carry the route
*template* (`/api/orders/{order_id}`), never the concrete path or query string.
"""
import contextvars
import json
import logging
import re
import secrets
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_PATTERNS = [
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [redacted]"),
    (re.compile(r"\btg_[A-Za-z0-9_-]{8,}"), "tg_[redacted]"),
    (re.compile(r"(?i)\b(password|passwd|authorization|api[_-]?key|secret|token)(\"?\s*[:=]\s*\"?)[^\s,\"'}&]+"), r"\1\2[redacted]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?i)([?&](?:q|query|message|token|key)=)[^&\s]*"), r"\1[redacted]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg, record.args = redact(record.getMessage()), None
        except Exception:
            record.msg, record.args = "log record could not be redacted and was dropped", None
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname, "logger": record.name,
               "request_id": getattr(record, "request_id", "-"), "msg": record.getMessage()}
        out.update(getattr(record, "fields", {}))
        if record.exc_info:
            out["error"] = record.exc_info[0].__name__ if record.exc_info[0] else "error"
        return json.dumps(out, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = f"{self.formatTime(record, '%H:%M:%S')} {record.levelname:<7} {record.name} [{getattr(record, 'request_id', '-')}] {record.getMessage()}"
        fields = getattr(record, "fields", None)
        if fields:
            base += " " + " ".join(f"{k}={v}" for k, v in fields.items() if k != "event")  # the message already says event=...
        if record.exc_info:
            base += "\n" + redact(self.formatException(record.exc_info))
        return base


def event(logger: logging.Logger, name: str, level: int = logging.INFO, **fields) -> None:
    """One operational event: `event` plus small scalar fields (durations, codes, counts). Never message text or credentials."""
    logger.log(level, "event=%s", name, extra={"fields": {"event": name, **fields}})


def configure_logging(fmt: str = "text", level: str = "INFO") -> None:
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.StreamHandler()
    handler.addFilter(RedactingFilter())
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter())
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    for noisy in ("httpx", "httpcore", "mcp", "uvicorn.access", "pgserver", "asyncio", "alembic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)  # their lines carry full URLs and query strings (search text)


CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"), (b"cross-origin-opener-policy", b"same-origin"),
]
_DOCS = ("/docs", "/redoc", "/openapi.json")
_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
access_log = logging.getLogger("twiggy.access")


class ObservabilityMiddleware:
    """Pure ASGI (so streaming responses are never buffered): request id, security headers, duration and status."""

    def __init__(self, app: ASGIApp, security_headers: bool = True):
        self.app, self.security_headers = app, security_headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        rid = incoming if _ID.match(incoming) else secrets.token_hex(6)
        request_id_var.set(rid)
        started, status = time.perf_counter(), 0
        path = scope["path"]
        https = scope.get("scheme") == "https" or dict(scope["headers"]).get(b"x-forwarded-proto", b"").split(b",")[0].strip() == b"https"

        async def wrapped(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", rid.encode()))
                if self.security_headers:
                    have = {k.lower() for k, _ in headers}
                    headers += [(k, v) for k, v in SECURITY_HEADERS if k not in have]
                    if not path.startswith(_DOCS) and b"content-security-policy" not in have:
                        headers.append((b"content-security-policy", CSP.encode()))
                    if https and b"strict-transport-security" not in have:  # TLS ends at the platform edge (e.g. Render); browsers ignore this over http
                        headers.append((b"strict-transport-security", b"max-age=31536000"))
                    if path.startswith("/api") and b"cache-control" not in have:
                        headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, wrapped)
        finally:
            route = getattr(scope.get("route"), "path", None) or ("/mcp" if path.rstrip("/") == "/mcp" else "other")
            level = logging.WARNING if status >= 500 or status == 0 else logging.INFO
            event(access_log, "http_request", level, method=scope["method"], route=route, status=status,
                  ms=round((time.perf_counter() - started) * 1000, 1))
