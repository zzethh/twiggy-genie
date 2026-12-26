import httpx

from app.agent.interpret import Interpreter
from app.agent.orchestrator import AgentService
from app.agent.providers import build_provider
from app.agent.state import PgSessionStore, SessionStore


def build_agent(app, settings) -> AgentService:
    """Wire the agent: model (or rules), the MCP door, and the session store."""
    target = settings.agent_mcp_url or httpx.ASGITransport(app=app)  # default: this app's own /mcp, in-process
    if settings.agent_session_store == "memory":
        store = SessionStore(settings.agent_session_ttl_seconds)
    elif settings.agent_session_store == "postgres":
        store = PgSessionStore(settings.agent_session_ttl_seconds, settings.agent_session_retention_seconds,
                               settings.agent_session_lease_seconds, settings.agent_session_wait_seconds)
    else:
        raise ValueError("AGENT_SESSION_STORE must be postgres or memory")
    return AgentService(target, Interpreter(build_provider(settings)), store)
