import json


class ToolFailure(Exception):
    """A tool call failed. str(exc) is a compact JSON object so a model (or test) can read the code.

    The MCP SDK reports it as `isError: true` with text `Error executing tool <name>: <json>`.
    """

    def __init__(self, code: str, message: str, *, retryable: bool = False, details: dict | None = None):
        self.code, self.message, self.retryable, self.details = code, message, retryable, details or {}
        super().__init__(json.dumps({
            "success": False,
            "error": {"code": code, "message": message, "retryable": retryable, "details": self.details},
        }))
