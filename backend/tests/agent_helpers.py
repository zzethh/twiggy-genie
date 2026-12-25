import asyncio

from app.agent.interpret import Interpreter
from app.agent.orchestrator import AgentService
from app.agent.schemas import AgentRequest


class Chat:
    """A user talking to the agent. Uses the real MCP server over HTTP and the real backend."""

    def __init__(self, live_url: str, token: str, interpreter: Interpreter | None = None, owner: str = "u1",
                 service: AgentService | None = None):
        self.service = service or AgentService(f"{live_url}/mcp", interpreter or Interpreter())
        self.token, self.owner, self.session_id = token, owner, None
        self.last = None
        self.history = []

    def say(self, message: str):
        self.last = asyncio.run(self.service.handle(self.owner, self.token, AgentRequest(session_id=self.session_id, message=message)))
        self.session_id = self.last.session_id
        self.history.append(self.last)
        return self.last

    def tools_used(self, response=None) -> list[str]:
        return [c.tool for c in (response or self.last).tool_calls]

    def all_tools(self) -> list[str]:
        return [c.tool for r in self.history for c in r.tool_calls]
