"""Process-local sliding-window rate limiter. Correct only with ONE worker; behind several, each keeps its own count."""
import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from app.clientip import client_ip
from app.config import settings
from app.errors import AppError
from app.models import User
from app.security.auth import current_user


class SlidingWindow:
    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str, limit: int, window: float) -> float | None:
        """Records a hit. Returns None if allowed, else the seconds until the oldest hit expires."""
        if limit <= 0:
            return None
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] >= window:
            hits.popleft()
        if len(hits) >= limit:
            return window - (now - hits[0])
        hits.append(now)
        if len(self._hits) > 10_000:  # forget idle keys
            for k in [k for k, v in self._hits.items() if not v or now - v[-1] >= window]:
                del self._hits[k]
        return None

    def reset(self) -> None:
        self._hits.clear()


limiter = SlidingWindow()


def _refuse(wait: float) -> AppError:
    retry = max(1, int(wait) + 1)
    return AppError("RATE_LIMITED", f"Too many requests. Try again in {retry} seconds.", 429, {"retry_after_seconds": retry})


def limit_agent(user: User = Depends(current_user)) -> User:
    """Per authenticated user, so one user hitting the limit never blocks another."""
    wait = limiter.check(f"agent:{user.id}", settings.agent_rate_limit_requests, settings.agent_rate_limit_window_seconds)
    if wait is not None:
        raise _refuse(wait)
    return user


def limit_auth(request: Request) -> None:
    """Per client address (see clientip.py: forwarded headers count only from a configured trusted proxy)."""
    ip = client_ip(request)
    wait = limiter.check(f"auth:{ip}", settings.auth_rate_limit_requests, settings.auth_rate_limit_window_seconds)
    if wait is not None:
        raise _refuse(wait)


def limit_eval_token(request: Request) -> None:
    wait = limiter.check(f"evaltoken:{client_ip(request)}", settings.eval_token_rate_limit_requests,
                         settings.eval_token_rate_limit_window_seconds)
    if wait is not None:
        raise _refuse(wait)
