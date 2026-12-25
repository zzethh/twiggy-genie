import json
import logging

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp, Receive, Scope, Send

from app.mcp.client import BackendClient
from app.mcp.errors import ToolFailure
from app.mcp.tools import INSTRUCTIONS, register_tools

log = logging.getLogger("twiggy.mcp.server")
MCP_PATH = "/mcp"


class AuthGate:
    """Rejects /mcp requests without a valid bearer token at HTTP level (401) before any MCP processing.

    Validity is decided by the commerce API (the single identity authority). The token itself is
    not kept: tools read it again from the request they are serving.
    """

    def __init__(self, app: ASGIApp, backend: BackendClient):
        self.app, self.backend = app, backend

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].rstrip("/") != MCP_PATH:
            return await self.app(scope, receive, send)
        header = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return await self._reject(send, 401, "MISSING_CREDENTIALS", "Send 'Authorization: Bearer <token>'.")
        try:
            await self.backend.call("GET", "/api/me", token.strip())
        except ToolFailure as exc:
            if exc.code in ("INVALID_TOKEN", "MISSING_CREDENTIALS"):
                return await self._reject(send, 401, "INVALID_TOKEN", "The bearer token is not valid.")
            return await self._reject(send, 503, exc.code, exc.message)
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send: Send, status: int, code: str, message: str) -> None:
        body = json.dumps({"error": {"code": code, "message": message}}).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


def build_mcp(backend: BackendClient) -> FastMCP:
    """Stateless Streamable HTTP: every request stands alone, so no session can carry one user's identity into another's."""
    mcp = FastMCP(
        "Twiggy", instructions=INSTRUCTIONS, stateless_http=True, streamable_http_path=MCP_PATH,
        # Bearer tokens (not ambient browser credentials) authenticate callers, so Host/Origin pinning adds
        # nothing here and would block the deployed hostname.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    register_tools(mcp, backend)
    return mcp


def build_asgi_app(backend: BackendClient) -> tuple[FastMCP, ASGIApp]:
    mcp = build_mcp(backend)
    return mcp, AuthGate(mcp.streamable_http_app(), backend)
