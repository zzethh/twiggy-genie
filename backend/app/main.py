import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from starlette.routing import Route

from app.config import settings
from app.db import engine, init_db
from app.errors import install_error_handlers
from app.mcp.client import BackendClient
from app.observability import ObservabilityMiddleware, configure_logging, event
from app.mcp.server import MCP_PATH, build_asgi_app
from app.agent.service import build_agent
from app.spa import mount_spa
from app.routes import agent as agent_routes, auth, cart, catalog, orders

configure_logging(settings.log_format, settings.log_level)
log = logging.getLogger("twiggy.app")


def _make_backend() -> BackendClient:
    if settings.commerce_api_base_url:
        return BackendClient(base_url=settings.commerce_api_base_url)
    # Same process, but still through the public HTTP interface (no service or database imports in app.mcp).
    return BackendClient(transport=httpx.ASGITransport(app=app))


mcp_backend: BackendClient


def validate_production(cfg) -> None:
    """Fail closed: a production start with missing or unsafe configuration is refused, not patched up with defaults."""
    from app.clientip import validate_trusted_proxies
    problems = []
    if not cfg.database_url:
        problems.append("DATABASE_URL is not set (production never falls back to an embedded database)")
    if "*" in cfg.cors_allowed_origins:
        problems.append("CORS_ALLOWED_ORIGINS must list explicit origins, not *")
    if cfg.token_ttl_seconds <= 0 or cfg.eval_token_ttl_seconds <= 0:
        problems.append("token TTLs must be positive")
    if cfg.agent_session_store != "postgres":
        problems.append("AGENT_SESSION_STORE must be postgres in production")
    try:
        validate_trusted_proxies(cfg.trusted_proxies)
    except ValueError as exc:
        problems.append(f"TRUSTED_PROXIES is invalid: {exc}")
    if problems:
        raise RuntimeError("refusing to start in production: " + "; ".join(problems))
    if cfg.eval_token_enabled:
        log.warning("EVAL_TOKEN_ENABLED is true: anyone can create a throwaway user. Intended for demos and the hackathon harness only.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.app_env == "production":
        validate_production(settings)
        from app.migrate import assert_schema_current
        assert_schema_current()  # fail closed: never run on an unmigrated schema or create tables behind the migrations' back
    else:
        init_db()
    async with mcp.session_manager.run():
        yield
    await mcp_backend.aclose()


app = FastAPI(title="Twiggy Commerce API + MCP", lifespan=lifespan)
install_error_handlers(app)
for module in (auth, catalog, cart, orders, agent_routes):
    app.include_router(module.router)

mcp_backend = _make_backend()
mcp, mcp_asgi = build_asgi_app(mcp_backend)
app.router.routes.append(Route(MCP_PATH, mcp_asgi))  # exactly /mcp, Streamable HTTP
app.state.agent = build_agent(app, settings)


origins = [o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()]
if origins:  # explicit origins only, and no cookies are used, so credentials stay off
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key"])


app.add_middleware(ObservabilityMiddleware, security_headers=settings.security_headers)  # outermost: also covers CORS replies


@app.get("/health")
@app.get("/healthz", include_in_schema=False)
@app.get("/health/live")
def health() -> dict:
    """Liveness: the process answers. Touches nothing else, so a database outage never restarts a healthy app."""
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    """Readiness: the database answers and (in production) the schema is the one this release needs. No details are exposed."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        if settings.app_env == "production":
            from app.migrate import assert_schema_current
            assert_schema_current()
    except Exception as exc:
        event(log, "not_ready", logging.ERROR, reason=type(exc).__name__)
        return JSONResponse({"status": "not_ready"}, status_code=503)
    return {"status": "ready"}


# Serve the built SPA from the same origin (no CORS, and SSE needs no proxy). Registered last so API and MCP routes win.
_dist = Path(settings.frontend_dist) if settings.frontend_dist else Path(__file__).resolve().parents[2] / "frontend" / "dist"
mount_spa(app, _dist)
