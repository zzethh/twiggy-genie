import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import AppError
from app.models import AuthToken, User

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


# Verified against when the email is unknown, so a miss costs the same time as a wrong password.
DUMMY_HASH = hash_password("timing-equaliser")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(session: Session, user: User, ttl_seconds: int | None = None) -> str:
    """Create a bearer token for the user. Only its hash is stored, and it expires."""
    from app.config import settings
    token = "tg_" + secrets.token_urlsafe(32)
    ttl = settings.token_ttl_seconds if ttl_seconds is None else ttl_seconds
    session.add(AuthToken(user_id=user.id, token_hash=hash_token(token), expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl)))
    session.flush()
    return token


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> User:
    if creds is None or not creds.credentials:
        raise AppError("MISSING_CREDENTIALS", "Send 'Authorization: Bearer <token>'.", 401)
    now = datetime.now(timezone.utc)
    user = session.scalar(
        select(User).join(AuthToken, AuthToken.user_id == User.id).where(
            AuthToken.token_hash == hash_token(creds.credentials), (AuthToken.expires_at.is_(None)) | (AuthToken.expires_at > now))
    )
    if user is None:
        raise AppError("INVALID_TOKEN", "The bearer token is not valid.", 401)
    return user
