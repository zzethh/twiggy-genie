import asyncio
import secrets
import time
from dataclasses import dataclass, field

from app.agent.schemas import Constraints, Option, Pending

MAX_TURNS = 12
MAX_SESSIONS = 5000


class SessionNotFound(Exception):
    """Unknown, expired, or owned by someone else. Deliberately indistinguishable."""


@dataclass
class Session:
    id: str
    owner: str  # user id; never the bearer token
    constraints: Constraints = field(default_factory=Constraints)
    options: list[Option] = field(default_factory=list)
    selected_dish_id: str | None = None
    pending: Pending | None = None
    last_order_id: str | None = None
    turns: list[tuple[str, str]] = field(default_factory=list)
    last_response: object | None = None  # newest AgentResponse, so a dropped stream can be recovered
    touched: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def remember(self, role: str, text: str) -> None:
        self.turns.append((role, text[:500]))
        del self.turns[:-MAX_TURNS]


class SessionStore:
    """In-memory sessions with expiry. One process only: restarting loses conversations, never orders."""

    def __init__(self, ttl_seconds: int = 1800):
        self.ttl, self._sessions = ttl_seconds, {}

    def _purge(self) -> None:
        now = time.monotonic()
        for sid in [s for s, v in self._sessions.items() if now - v.touched > self.ttl]:
            del self._sessions[sid]
        while len(self._sessions) >= MAX_SESSIONS:
            del self._sessions[min(self._sessions, key=lambda s: self._sessions[s].touched)]

    def peek(self, session_id: str, owner: str) -> Session:
        """Read-only lookup: never creates a session. Unknown, expired and foreign ids look the same."""
        self._purge()
        session = self._sessions.get(session_id)
        if session is None or session.owner != owner:
            raise SessionNotFound
        return session

    def open(self, session_id: str | None, owner: str) -> tuple[Session, bool]:
        """Returns (session, created). A known id owned by someone else raises SessionNotFound."""
        self._purge()
        existing = self._sessions.get(session_id) if session_id else None
        if existing is not None:
            if existing.owner != owner:
                raise SessionNotFound
            existing.touched = time.monotonic()
            return existing, False
        session = Session(id=secrets.token_urlsafe(16), owner=owner)
        self._sessions[session.id] = session
        return session, True
