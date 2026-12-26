from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.agent.schemas import AgentRequest, AgentResponse
from app.agent.state import SessionBusy, SessionNotFound
from app.agent.stream import stream_turn
from app.errors import AppError
from app.models import User
from app.ratelimit import limit_agent
from app.security.auth import current_user

router = APIRouter(prefix="/api/agent", tags=["agent"])


def _token(request: Request) -> str:
    return request.headers["authorization"].split(" ", 1)[1].strip()


@router.post("/chat", response_model=AgentResponse)
async def chat(body: AgentRequest, request: Request, user: User = Depends(limit_agent)):
    """One conversation turn. Identity and token come from the Authorization header, never from the message."""
    try:
        return await request.app.state.agent.handle(str(user.id), _token(request), body)
    except SessionNotFound:
        raise AppError("SESSION_NOT_FOUND", "No such conversation.", 404)
    except SessionBusy:
        raise AppError("SESSION_BUSY", "Your previous message is still being processed. Wait a moment and try again.", 409)


@router.post("/chat/stream")
async def chat_stream(body: AgentRequest, request: Request, user: User = Depends(limit_agent)):
    """Same turn as /chat, as server-sent events: accepted, status*, result, done (or error)."""
    service = request.app.state.agent
    try:
        opened = service.store.open(body.session_id, str(user.id))
    except SessionNotFound:
        raise AppError("SESSION_NOT_FOUND", "No such conversation.", 404)
    frames = stream_turn(service, str(user.id), _token(request), body, opened)
    return StreamingResponse(frames, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})


@router.get("/sessions/{session_id}/latest", response_model=AgentResponse | None)
async def latest(session_id: str, request: Request, user: User = Depends(current_user)):
    """The newest reply of a conversation, for recovering after a dropped stream. Read-only."""
    try:
        session = request.app.state.agent.store.peek(session_id, str(user.id))
    except SessionNotFound:
        raise AppError("SESSION_NOT_FOUND", "No such conversation.", 404)
    return session.last_response
