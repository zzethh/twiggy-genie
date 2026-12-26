"""Alembic migrations on real PostgreSQL: fresh install, upgrade of a Phase 5 database, history, downgrade and start-up checks."""
import uuid

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app import migrate
from app.db import Base, engine
from app import models  # noqa: F401


@pytest.fixture()
def blank_db():
    """A brand-new empty database on the test server."""
    name = "mig_" + uuid.uuid4().hex[:10]
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    url = engine.url.set(database=name)
    eng = create_engine(url)
    yield eng
    eng.dispose()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


def tables(eng):
    return set(inspect(eng).get_table_names()) - {"alembic_version"}


def test_history_is_one_linear_chain_ending_at_the_models():
    script = ScriptDirectory.from_config(migrate.config())
    revs = [r.revision for r in script.walk_revisions()]
    assert revs == ["0003", "0002", "0001"] and script.get_heads() == ["0003"]


def test_fresh_database_reaches_head_and_matches_the_models_exactly(blank_db):
    assert migrate.current_revision(blank_db) is None
    migrate.upgrade(bind=blank_db)
    assert migrate.current_revision(blank_db) == migrate.head_revision() == "0003"
    assert tables(blank_db) == set(Base.metadata.tables)
    with blank_db.connect() as conn:  # autogenerate would find nothing left to change: no drift between code and migrations
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == []


def test_phase5_database_upgrades_in_place_without_losing_data(blank_db):
    migrate.upgrade("0001", bind=blank_db)  # the baseline is exactly the Phase 5 schema (checked against the Phase 5 models)
    with blank_db.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))  # Phase 5 databases never had one
        c.execute(text("INSERT INTO users (email, password_hash, name, diet, allergens, unverified_allergens, city, address_text, lat, lng, created_at)"
                       " VALUES ('a@b.c', 'x', 'A', 'veg', '[\"dairy\"]', '[]', 'Pune', '', 1, 2, now() - interval '1 day')"))
        c.execute(text("INSERT INTO auth_tokens (user_id, token_hash, created_at) VALUES (1, :h, now() - interval '2 days')"), {"h": "h" * 64})
        c.execute(text("INSERT INTO auth_tokens (user_id, token_hash, created_at) VALUES (1, :h, now() - interval '30 days')"), {"h": "g" * 64})
    assert migrate.is_legacy_unversioned(blank_db) and "agent_sessions" not in tables(blank_db)
    migrate.upgrade(bind=blank_db)
    assert migrate.current_revision(blank_db) == "0003" and "agent_sessions" in tables(blank_db)
    with blank_db.connect() as c:
        assert c.scalar(text("SELECT email FROM users")) == "a@b.c" and c.scalar(text("SELECT allergens::text FROM users")).strip() == '["dairy"]'
        live, dead = c.execute(text("SELECT (expires_at > now()) FROM auth_tokens ORDER BY id")).scalars().all()
        assert live is True and dead is False  # a 2-day-old token keeps working, a 30-day-old one is already expired
    migrate.upgrade(bind=blank_db)  # idempotent
    assert migrate.current_revision(blank_db) == "0003"


def test_downgrade_and_reupgrade_preserve_business_data(blank_db):
    migrate.upgrade(bind=blank_db)
    with blank_db.begin() as c:
        c.execute(text("INSERT INTO users (email, password_hash, name, diet, allergens, unverified_allergens, city, address_text, lat, lng, created_at)"
                       " VALUES ('a@b.c', 'x', 'A', 'veg', '[]', '[]', 'Pune', '', 1, 2, now())"))
        c.execute(text("INSERT INTO agent_sessions (id, user_id, state, version, created_at, updated_at, expires_at)"
                       " VALUES ('s1', 1, '{}', 0, now(), now(), now() + interval '1 hour')"))
    migrate.downgrade("0001", bind=blank_db)
    assert "agent_sessions" not in tables(blank_db) and "expires_at" not in {c["name"] for c in inspect(blank_db).get_columns("auth_tokens")}
    with blank_db.connect() as c:
        assert c.scalar(text("SELECT count(*) FROM users")) == 1  # business data survives; only the session rows are dropped
    migrate.upgrade(bind=blank_db)
    assert migrate.current_revision(blank_db) == "0003"
    with blank_db.connect() as c:
        assert c.scalar(text("SELECT count(*) FROM users")) == 1 and c.scalar(text("SELECT count(*) FROM agent_sessions")) == 0


def test_production_startup_refuses_an_unmigrated_or_outdated_schema(blank_db):
    with pytest.raises(RuntimeError, match="upgrade"):
        migrate.assert_schema_current(blank_db)  # empty database
    migrate.upgrade("0002", bind=blank_db)
    with pytest.raises(RuntimeError, match="0003"):
        migrate.assert_schema_current(blank_db)  # one revision behind
    migrate.upgrade(bind=blank_db)
    migrate.assert_schema_current(blank_db)


def test_the_app_starts_in_production_mode_on_a_migrated_database(blank_db, monkeypatch):
    """The real lifespan runs its production branch against a migrated database and refuses an unmigrated one."""
    import asyncio

    import contextlib

    from app import main
    monkeypatch.setattr(main.settings, "app_env", "production")
    monkeypatch.setattr(migrate, "engine", blank_db)

    class FakeMcp:  # the MCP session manager can only be started once per process; it is not what is under test here
        class session_manager:
            @staticmethod
            @contextlib.asynccontextmanager
            async def run():
                yield

    class FakeBackend:  # the lifespan closes the shared MCP backend client on exit; the real one must stay open for other tests
        @staticmethod
        async def aclose():
            pass

    monkeypatch.setattr(main, "mcp", FakeMcp)
    monkeypatch.setattr(main, "mcp_backend", FakeBackend)

    async def start():
        async with main.lifespan(main.app):
            pass

    with pytest.raises(RuntimeError):
        asyncio.run(start())
    migrate.upgrade(bind=blank_db)
    asyncio.run(start())
