"""Schema management with Alembic.

    python -m app.migrate upgrade     # bring the database to the latest schema (creates it on an empty database)
    python -m app.migrate status      # current and latest revision
    python -m app.migrate downgrade 0002   # step back (see docs/DEPLOYMENT.md before using this)

A database created by Phase 5 (tables but no `alembic_version`) is recognised and stamped as the baseline `0001` first, so it
upgrades in place without losing data.
"""
import sys
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.db import engine

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "0001"


def config(connection=None) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


@lru_cache(maxsize=1)
def head_revision() -> str:
    """The migrations on disk do not change while the process runs, so this is read once (readiness probes call it often)."""
    return ScriptDirectory.from_config(config()).get_current_head()


def current_revision(bind=None) -> str | None:
    with (bind or engine).connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def is_legacy_unversioned(bind=None) -> bool:
    tables = set(inspect(bind or engine).get_table_names())
    return "users" in tables and "alembic_version" not in tables


def upgrade(revision: str = "head", bind=None) -> None:
    legacy = is_legacy_unversioned(bind)
    with (bind or engine).connect() as conn:
        cfg = config(conn)
        if legacy:
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, revision)
        conn.commit()


def downgrade(revision: str, bind=None) -> None:
    with (bind or engine).connect() as conn:
        command.downgrade(config(conn), revision)
        conn.commit()


def assert_schema_current(bind=None) -> None:
    """Used at production start-up: refuse to run against a schema the code was not written for."""
    current, head = current_revision(bind), head_revision()
    if current != head:
        raise RuntimeError(f"database schema is at {current!r} but this release needs {head!r}; run `python -m app.migrate upgrade`")


def main(argv: list[str]) -> int:
    action = argv[0] if argv else "status"
    if action == "upgrade":
        upgrade(argv[1] if len(argv) > 1 else "head")
        print("schema at", current_revision())
    elif action == "downgrade":
        if len(argv) < 2:
            print("usage: python -m app.migrate downgrade <revision>")
            return 2
        downgrade(argv[1])
        print("schema at", current_revision())
    elif action == "status":
        print(f"current={current_revision()} head={head_revision()}" + ("  (unversioned phase-5 database: run upgrade)" if is_legacy_unversioned() else ""))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
