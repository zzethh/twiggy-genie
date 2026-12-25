import httpx

from app.agent.interpret import Interpreter
from app.agent.orchestrator import AgentService
from app.agent.providers import build_provider
from app.agent.state import SessionStore


def build_agent(app, settings) -> AgentService:
    """Wire the agent: model (or rules), the MCP door, and the session store."""
    target = settings.agent_mcp_url or httpx.ASGITransport(app=app)  # default: this app's own /mcp, in-process
    return AgentService(target, Interpreter(build_provider(settings)), SessionStore(settings.agent_session_ttl_seconds))
