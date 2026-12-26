import logging
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

log = logging.getLogger("twiggy.db")
logging.getLogger("pgserver").setLevel(logging.WARNING)
_embedded_server = None


class Base(DeclarativeBase):
    pass


def _resolve_url() -> str:
    """DATABASE_URL if set, otherwise an embedded local Postgres kept in backend/.pgdata."""
    global _embedded_server
    if settings.database_url:
        url = settings.database_url
    else:
        import pgserver

        pgdata = Path(__file__).resolve().parents[1] / ".pgdata"
        _embedded_server = pgserver.get_server(pgdata)
        url = _embedded_server.get_uri()
        log.info("using embedded postgres at %s", pgdata)
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


def make_engine(url: str | None = None):
    resolved = url or _resolve_url()
    kwargs: dict = dict(pool_size=10, max_overflow=20, pool_pre_ping=True)
    if settings.database_url and not url:
        # A hosted Postgres (for example Neon's free tier) suspends its compute when idle and drops connections silently. Without
        # these, a pooled connection can hang until the OS gives up, and so can /health/ready. Bound how long we wait, notice dead
        # peers within about a minute, and retire pooled connections before the usual 5-minute idle suspend.
        kwargs["pool_recycle"] = 240
        kwargs["connect_args"] = {"connect_timeout": 15, "keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10, "keepalives_count": 3}
    return create_engine(resolved, **kwargs)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(bind=None) -> None:
    from app import models  # noqa: F401  (register tables)

    Base.metadata.create_all(bind or engine)


def get_session():
    with SessionLocal() as session:
        yield session
