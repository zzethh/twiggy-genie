import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from sqlalchemy import text
from starlette.routing import Route

from app.config import settings
from app.db import engine, init_db
from app.errors import install_error_handlers
from app.mcp.client import BackendClient
from app.mcp.server import MCP_PATH, build_asgi_app
from app.agent.service import build_agent
from app.routes import agent as agent_routes, auth, cart, catalog, orders

logging.basicConfig(level=logging.INFO)


def _make_backend() -> BackendClient:
    if settings.commerce_api_base_url:
        return BackendClient(base_url=settings.commerce_api_base_url)
    # Same process, but still through the public HTTP interface (no service or database imports in app.mcp).
    return BackendClient(transport=httpx.ASGITransport(app=app))


mcp_backend: BackendClient


@asynccontextmanager
async def lifespan(_: FastAPI):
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


@app.get("/health")
@app.get("/healthz", include_in_schema=False)
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ready"}
