"""The agent's only door to the shop: the Twiggy MCP server, over the real protocol."""
import asyncio
import json
import logging
import time
from enum import Enum

import httpx
import jsonschema
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from app.agent.consent import Consent
from app.agent.schemas import ToolTrace

log = logging.getLogger("twiggy.agent.mcp")


class Effect(Enum):
    READ = "read"          # safe to call whenever useful
    MUTATE = "mutate"      # changes the cart or an order: only on user intent
    PREVIEW = "preview"    # issues a confirmation id: only on user intent
    TRANSACT = "transact"  # places an order: only with Consent


ALLOWED = {  # allowlist: the model can never name a tool, and nothing outside this table can be called
    "search_restaurants": Effect.READ, "get_menu": Effect.READ, "view_cart": Effect.READ, "track_order": Effect.READ,
    "add_to_cart": Effect.MUTATE, "cancel_order": Effect.MUTATE, "preview_order": Effect.PREVIEW,
    "place_order": Effect.TRANSACT,
}
CALL_TIMEOUT = 25.0
_schemas: dict[str, dict] = {}  # tool input schemas are identical for every user


class ToolResult:
    def __init__(self, ok: bool, data: dict | None = None, code: str | None = None, message: str = "",
                 details: dict | None = None, retryable: bool = False):
        self.ok, self.data, self.code, self.message = ok, data or {}, code, message
        self.details, self.retryable = details or {}, retryable


def _error_from_text(text: str) -> ToolResult:
    start = text.find("{")
    if start >= 0:
        try:
            err = json.loads(text[start:])["error"]
            return ToolResult(False, code=str(err["code"]), message=str(err.get("message", "")),
                              details=err.get("details") or {}, retryable=bool(err.get("retryable")))
        except (ValueError, KeyError, TypeError):
            pass
    return ToolResult(False, code="TOOL_ARGUMENTS_INVALID" if "validation error" in text else "TOOL_ERROR",
                      message="The shop rejected that request.")


class McpGateway:
    """One MCP connection for one turn of one user. The token lives only here and dies with the turn.

    The connection is owned by its own worker task, so the MCP client's cancel scopes enter and exit in one
    place and a failed connection can never cancel the agent's request task.
    """

    def __init__(self, target: str | httpx.AsyncBaseTransport, token: str):
        self._target, self._token = target, token
        self._worker: asyncio.Task | None = None
        self._queue: asyncio.Queue | None = None
        self._ready: asyncio.Future | None = None
        self.trace: list[ToolTrace] = []
        self.on_call = None  # optional async callback(tool_name), used to stream honest progress

    def _factory(self):
        transport = self._target

        def make(headers=None, timeout=None, auth=None):  # in-process: real MCP protocol, no socket
            return httpx.AsyncClient(transport=transport, headers=headers, timeout=timeout, auth=auth, follow_redirects=True)
        return make

    async def _run(self) -> None:
        """Worker: connect, serve call requests until told to stop, disconnect. Never raises."""
        pending: set[asyncio.Task] = set()
        try:
            url = self._target if isinstance(self._target, str) else "http://twiggy.local/mcp"
            kwargs = {} if isinstance(self._target, str) else {"httpx_client_factory": self._factory()}
            async with streamablehttp_client(url, headers={"Authorization": f"Bearer {self._token}"}, **kwargs) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    if not _schemas:
                        for tool in (await session.list_tools()).tools:
                            _schemas[tool.name] = tool.inputSchema
                    self._ready.set_result(None)
                    while (item := await self._queue.get()) is not None:
                        name, args, future = item
                        task = asyncio.create_task(self._invoke(session, name, args, future))
                        pending.add(task)
                        task.add_done_callback(pending.discard)
        except BaseException as exc:  # anyio reports a failed connection as cancellation or an exception group
            log.warning("mcp connection ended: %s", type(exc).__name__)
            if not self._ready.done():
                self._ready.set_exception(ConnectionError("mcp connect failed"))
        finally:
            for task in pending:
                task.cancel()

    @staticmethod
    async def _invoke(session: ClientSession, name: str, args: dict, future: asyncio.Future) -> None:
        try:
            result = await session.call_tool(name, args)
        except BaseException as exc:
            if not future.done():
                future.set_exception(exc if isinstance(exc, Exception) else ConnectionError("cancelled"))
            return
        if not future.done():
            future.set_result(result)

    async def aclose(self) -> None:
        if self._worker is not None:
            self._queue.put_nowait(None)
            try:
                await asyncio.wait_for(asyncio.shield(self._worker), 5)
            except BaseException:  # closing a finished stateless session must never fail a turn
                self._worker.cancel()
            self._worker = None

    async def call(self, name: str, *, consent: Consent | None = None, **args) -> ToolResult:
        effect = ALLOWED.get(name)
        if effect is None:
            raise PermissionError(f"tool {name!r} is not on the agent allowlist")
        if effect is Effect.TRANSACT:
            if consent is None or args.get("confirmation_id") != consent.confirmation_id:
                raise PermissionError("place_order requires user consent for this exact confirmation")
        args = {k: v for k, v in args.items() if v is not None}
        if self.on_call is not None:
            await self.on_call(name)
        started = time.monotonic()
        result = await self._call(name, effect, args)
        self.trace.append(ToolTrace(tool=name, ok=result.ok, error_code=result.code,
                                    ms=int((time.monotonic() - started) * 1000)))
        return result

    async def _connect(self) -> None:
        if self._worker is None:
            loop = asyncio.get_running_loop()
            self._queue, self._ready = asyncio.Queue(), loop.create_future()
            self._worker = asyncio.create_task(self._run())
        await asyncio.wait_for(asyncio.shield(self._ready), CALL_TIMEOUT)

    async def _call(self, name: str, effect: Effect, args: dict) -> ToolResult:
        try:
            await self._connect()
        except (Exception, asyncio.CancelledError) as exc:
            if isinstance(exc, asyncio.CancelledError) and asyncio.current_task().cancelled():
                raise
            # Nothing was sent, so even for place_order the honest answer is "not placed".
            log.warning("mcp unreachable for %s: %s", name, type(exc).__name__)
            return ToolResult(False, code="MCP_UNAVAILABLE", message="The shop is not reachable right now.", retryable=True)
        if name in _schemas:
            try:
                jsonschema.validate(args, _schemas[name])
            except jsonschema.ValidationError:
                return ToolResult(False, code="TOOL_ARGUMENTS_INVALID", message="Invalid arguments for the tool.")
        future = asyncio.get_running_loop().create_future()
        self._queue.put_nowait((name, args, future))
        try:
            res = await asyncio.wait_for(future, CALL_TIMEOUT)
        except asyncio.TimeoutError:
            log.warning("mcp tool %s timed out", name)
            if effect is Effect.TRANSACT:  # it may have been delivered: unknown, never "failed"
                return ToolResult(False, code="ORDER_STATUS_INDETERMINATE", message="The result could not be confirmed.")
            return ToolResult(False, code="AGENT_TOOL_TIMEOUT", message="The shop took too long to answer.", retryable=True)
        except Exception as exc:  # disconnect while the call was in flight
            log.warning("mcp tool %s failed: %s", name, type(exc).__name__)
            if effect is Effect.TRANSACT:
                return ToolResult(False, code="ORDER_STATUS_INDETERMINATE", message="The result could not be confirmed.")
            return ToolResult(False, code="MCP_UNAVAILABLE", message="The shop is not reachable right now.", retryable=True)
        if res.isError:
            return _error_from_text(res.content[0].text if res.content else "")
        if not isinstance(res.structuredContent, dict):
            return ToolResult(False, code="MALFORMED_TOOL_RESULT", message="The shop sent an unreadable answer.")
        return ToolResult(True, data=res.structuredContent)
