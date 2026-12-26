import os
import tempfile
import uuid

import pgserver
import pytest
from sqlalchemy import create_engine, text

# Isolated embedded Postgres for the whole test session; never touches development data.
# Must be set before app modules are imported (they read settings at import time).
_server = pgserver.get_server(tempfile.mkdtemp(prefix="twiggy-test-pg-"))
os.environ["DATABASE_URL"] = _server.get_uri()
os.environ["ORDER_STEP_SECONDS"] = "30"
os.environ["EVAL_TOKEN_ENABLED"] = "true"  # off by default in the app; the suite needs throwaway users
os.environ["EVAL_TOKEN_RATE_LIMIT_REQUESTS"] = "100000"  # the endpoint has its own per-address limit (tested explicitly)
os.environ["AUTH_RATE_LIMIT_REQUESTS"] = "100000"  # rate-limit tests lower these explicitly
os.environ["AGENT_RATE_LIMIT_REQUESTS"] = "100000"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

USER_TABLES = "orders, order_items, confirmations, cart_items, carts, auth_tokens, users"


@pytest.fixture(scope="session", autouse=True)
def catalogue():
    init_db()
    with SessionLocal() as session:
        report = seed(session)
    assert report.dishes_loaded == 3000
    yield


@pytest.fixture(autouse=True)
def clean_user_data():
    yield
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {USER_TABLES} RESTART IDENTITY CASCADE"))


@pytest.fixture()
def restore_catalogue():
    """Use in tests that edit restaurants/dishes; reloads the dataset afterwards."""
    yield
    with engine.begin() as conn:  # seeding leaves availability alone (operational state), so reset it here
        conn.execute(text("UPDATE dishes SET is_available = true"))
    with SessionLocal() as session:
        seed(session)


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.fixture()
def scratch_engine():
    """Empty throwaway database for tests that load their own data."""
    name = f"scratch_{uuid.uuid4().hex[:8]}"
    admin = create_engine(_server.get_uri().replace("postgresql://", "postgresql+psycopg2://", 1), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = engine.url.set(database=name)
    scratch = create_engine(url)
    init_db(scratch)
    yield scratch
    scratch.dispose()
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture(scope="session")
def live_url():
    """The real app (REST + /mcp) served by uvicorn on a free port, for real MCP client tests."""
    import socket
    import threading
    import time

    import uvicorn

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started:
        assert time.time() < deadline, "server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)
