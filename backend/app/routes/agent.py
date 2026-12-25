from fastapi import APIRouter, Depends, Request

from app.agent.schemas import AgentRequest, AgentResponse
from app.agent.state import SessionNotFound
from app.errors import AppError
from app.models import User
from app.security.auth import current_user

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/chat", response_model=AgentResponse)
async def chat(body: AgentRequest, request: Request, user: User = Depends(current_user)):
    """One conversation turn. Identity and token come from the Authorization header, never from the message."""
    token = request.headers["authorization"].split(" ", 1)[1].strip()
    try:
        return await request.app.state.agent.handle(str(user.id), token, body)
    except SessionNotFound:
        raise AppError("SESSION_NOT_FOUND", "No such conversation.", 404)
