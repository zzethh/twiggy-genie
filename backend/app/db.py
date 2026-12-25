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
    return create_engine(url or _resolve_url(), pool_size=10, max_overflow=20, pool_pre_ping=True)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(bind=None) -> None:
    from app import models  # noqa: F401  (register tables)

    Base.metadata.create_all(bind or engine)


def get_session():
    with SessionLocal() as session:
        yield session
