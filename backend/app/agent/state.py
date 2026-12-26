import asyncio
import contextlib
import logging
import secrets
import time
import weakref
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update

from app.agent.schemas import AgentResponse, Constraints, Option, Pending

log = logging.getLogger("twiggy.agent.sessions")

MAX_TURNS = 12
MAX_SESSIONS = 5000


class SessionNotFound(Exception):
    """Unknown, expired, or owned by someone else. Deliberately indistinguishable."""


class SessionBusy(Exception):
    """Another message of the same conversation is still being processed."""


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
    version: int = 0
    touched: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def remember(self, role: str, text: str) -> None:
        self.turns.append((role, text[:500]))
        del self.turns[:-MAX_TURNS]

    def to_state(self) -> dict:
        """Everything the agent needs to continue the conversation. No token, no credentials."""
        return {"constraints": self.constraints.model_dump(), "options": [o.model_dump() for o in self.options],
                "selected_dish_id": self.selected_dish_id, "pending": self.pending.model_dump() if self.pending else None,
                "last_order_id": self.last_order_id, "turns": [list(t) for t in self.turns]}

    def load_state(self, state: dict) -> None:
        self.constraints = Constraints(**state.get("constraints", {}))
        self.options = [Option(**o) for o in state.get("options", [])]
        self.selected_dish_id = state.get("selected_dish_id")
        self.pending = Pending(**state["pending"]) if state.get("pending") else None
        self.last_order_id = state.get("last_order_id")
        self.turns = [(r, t) for r, t in state.get("turns", [])]


class SessionStore:
    """In-memory sessions with expiry. One process only: restarting loses conversations, never orders."""

    def __init__(self, ttl_seconds: int = 1800):
        self.ttl, self._sessions = ttl_seconds, {}

    @contextlib.asynccontextmanager
    async def turn(self, session: Session):
        """One turn at a time per conversation."""
        async with session.lock:
            yield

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


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PgSessionStore:
    """Conversations in PostgreSQL: they survive restarts and are shared by every app instance.

    * Ownership is the `user_id` column; a stranger's id is indistinguishable from an unknown one.
    * A turn takes a lease (`lease_id`/`lease_until`) with one atomic UPDATE, so two instances (or two quick messages) never
      run the same conversation at once; the loser waits, then gets SessionBusy. A crashed holder is overtaken after the lease.
    * State is re-read under the lease and written back with the lease id in the WHERE clause, so a stale writer cannot clobber
      a newer state.
    * Expiry slides with use. Expired rows are ignored at once and deleted `retention_seconds` later.
    * Nothing here can place an order: it only stores what the agent already knows (including the id of a waiting preview).
    """

    def __init__(self, ttl_seconds: int = 1800, retention_seconds: int = 86400, lease_seconds: int = 180, wait_seconds: float = 25.0,
                 session_factory=None):
        from app.db import SessionLocal
        self.ttl, self.retention, self.lease, self.wait = ttl_seconds, retention_seconds, lease_seconds, wait_seconds
        self._db = session_factory or SessionLocal
        self._locks: "weakref.WeakValueDictionary[str, asyncio.Lock]" = weakref.WeakValueDictionary()
        self._last_cleanup = 0.0

    # ---- helpers
    def _expiry(self) -> datetime:
        return _now() + timedelta(seconds=self.ttl)

    @staticmethod
    def _uid(owner: str) -> int | None:
        return int(owner) if str(owner).isdigit() else None

    def _hydrate(self, row) -> Session:
        session = Session(id=row.id, owner=str(row.user_id), version=row.version)
        session.load_state(row.state or {})
        if row.last_response:
            try:
                session.last_response = AgentResponse.model_validate(row.last_response)
            except Exception:  # an older reply shape must never break the conversation
                log.warning("session %s: stored reply no longer matches the schema", row.id[:6])
        return session

    def _visible(self, db, session_id: str, owner: str):
        from app.models import AgentSession
        uid = self._uid(owner)
        row = db.get(AgentSession, session_id) if session_id and uid is not None else None
        if row is None or row.user_id != uid or row.expires_at <= _now():
            return None
        return row

    def cleanup(self) -> int:
        """Delete conversations that expired more than `retention` seconds ago. Safe to call at any time."""
        from app.models import AgentSession
        with self._db() as db:
            res = db.execute(delete(AgentSession).where(AgentSession.expires_at < _now() - timedelta(seconds=self.retention)))
            db.commit()
            return res.rowcount or 0

    def _maybe_cleanup(self) -> None:
        if time.monotonic() - self._last_cleanup > 300:
            self._last_cleanup = time.monotonic()
            try:
                self.cleanup()
            except Exception:
                log.warning("session cleanup failed", exc_info=True)

    # ---- the store interface
    def peek(self, session_id: str, owner: str) -> Session:
        with self._db() as db:
            row = self._visible(db, session_id, owner)
            if row is None:
                raise SessionNotFound
            return self._hydrate(row)

    def open(self, session_id: str | None, owner: str) -> tuple[Session, bool]:
        from app.models import AgentSession
        self._maybe_cleanup()
        uid = self._uid(owner)
        if uid is None:
            raise SessionNotFound
        with self._db() as db:
            if session_id:
                row = db.get(AgentSession, session_id)
                if row is not None and row.expires_at > _now():
                    if row.user_id != uid:
                        raise SessionNotFound
                    row.expires_at = self._expiry()
                    db.commit()
                    return self._hydrate(row), False
            now = _now()
            row = AgentSession(id=secrets.token_urlsafe(16), user_id=uid, state=Session(id="", owner=owner).to_state(),
                               version=0, created_at=now, updated_at=now, expires_at=self._expiry())
            db.add(row)
            db.commit()
            return self._hydrate(row), True

    def _acquire(self, session_id: str, lease_id: str) -> bool:
        from app.models import AgentSession
        now = _now()
        with self._db() as db:
            res = db.execute(update(AgentSession).where(
                AgentSession.id == session_id, (AgentSession.lease_until.is_(None)) | (AgentSession.lease_until < now))
                .values(lease_id=lease_id, lease_until=now + timedelta(seconds=self.lease)))
            db.commit()
            return res.rowcount == 1

    def _reload(self, session: Session) -> None:
        from app.models import AgentSession
        with self._db() as db:
            row = db.get(AgentSession, session.id)
            if row is None:
                raise SessionNotFound
            session.load_state(row.state or {})
            session.version = row.version

    def _save_and_release(self, session: Session, lease_id: str) -> bool:
        from app.models import AgentSession
        response = session.last_response
        payload = response.model_dump(mode="json") if hasattr(response, "model_dump") else None
        with self._db() as db:
            res = db.execute(update(AgentSession).where(AgentSession.id == session.id, AgentSession.lease_id == lease_id).values(
                state=session.to_state(), last_response=payload, version=AgentSession.version + 1, updated_at=_now(),
                expires_at=self._expiry(), lease_id=None, lease_until=None))
            db.commit()
            return res.rowcount == 1

    @contextlib.asynccontextmanager
    async def turn(self, session: Session):
        lock = self._locks.get(session.id)
        if lock is None:
            lock = self._locks[session.id] = asyncio.Lock()
        async with lock:  # cheap queueing inside this process; the lease covers other processes
            lease_id = secrets.token_hex(8)
            deadline = time.monotonic() + self.wait
            while not self._acquire(session.id, lease_id):
                if time.monotonic() > deadline:
                    log.warning("event=session_busy session=%s", session.id[:6])
                    raise SessionBusy
                await asyncio.sleep(0.2)
            try:
                self._reload(session)  # another instance may have changed it since open()
                yield
            finally:
                if not self._save_and_release(session, lease_id):
                    log.error("event=session_lease_lost session=%s: state not saved", session.id[:6])
