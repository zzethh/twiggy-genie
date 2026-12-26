"""Server-sent events for one agent turn. Progress events are real: each one is emitted when a tool call actually starts."""
import asyncio
import json
import logging
import secrets
from typing import AsyncIterator

from app.agent.orchestrator import AgentService
from app.agent.schemas import AgentRequest
from app.agent.state import SessionBusy
from app.config import settings

log = logging.getLogger("twiggy.agent.stream")
EVENT_VERSION = 1
HEARTBEAT_SECONDS = 10.0

STATUS_TEXT = {  # one line per tool, only emitted when that tool is really being called
    "search_restaurants": "Checking restaurants...",
    "get_menu": "Reading menus...",
    "add_to_cart": "Updating your cart...",
    "view_cart": "Reviewing your cart...",
    "preview_order": "Preparing your order preview...",
    "place_order": "Placing your order...",
    "track_order": "Checking order status...",
    "cancel_order": "Cancelling the order...",
}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def stream_turn(service: AgentService, owner: str, token: str, request: AgentRequest, opened) -> AsyncIterator[str]:
    """Yields SSE frames: accepted, status*, result, done (or error).

    The turn runs as its own task. If the browser disconnects, the task is NOT cancelled: a placement that has begun
    must finish and be recorded, and the client recovers the outcome from GET /api/agent/sessions/{id}/latest.
    """
    request_id = secrets.token_hex(6)
    session = opened[0]
    queue: asyncio.Queue = asyncio.Queue()
    seen_status: set[str] = set()

    async def progress(tool: str) -> None:
        text = STATUS_TEXT.get(tool)
        if text and text not in seen_status:  # "Reading menus..." once, not once per restaurant
            seen_status.add(text)
            await queue.put(("status", {"request_id": request_id, "tool": tool, "message": text}))

    async def run() -> None:
        try:
            response = await service.handle(owner, token, request, progress=progress, opened=opened, request_id=request_id)
            await queue.put(("result", {"request_id": request_id, "response": response.model_dump(mode="json")}))
        except SessionBusy:
            await queue.put(("error", {"request_id": request_id, "code": "SESSION_BUSY",
                                       "message": "Your previous message is still being processed. Wait a moment and try again."}))
        except Exception:  # handle() already converts expected failures; this is the last-resort guard
            log.exception("stream turn crashed request=%s", request_id)
            await queue.put(("error", {"request_id": request_id, "code": "INTERNAL_ERROR",
                                       "message": "Something went wrong. Nothing was ordered."}))
        await queue.put(None)

    task = asyncio.create_task(run())
    service.background.add(task)
    task.add_done_callback(service.background.discard)
    yield sse("accepted", {"v": EVENT_VERSION, "request_id": request_id, "session_id": session.id})
    deadline = asyncio.get_running_loop().time() + settings.agent_turn_timeout_seconds
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            yield sse("error", {"request_id": request_id, "code": "STREAM_TIMEOUT",
                                "message": "This is taking longer than expected. Check your latest status before trying again."})
            return
        try:
            item = await asyncio.wait_for(queue.get(), min(HEARTBEAT_SECONDS, remaining))
        except asyncio.TimeoutError:
            yield ": heartbeat\n\n"
            continue
        if item is None:
            yield sse("done", {"request_id": request_id})
            return
        event, data = item
        yield sse(event, data)
