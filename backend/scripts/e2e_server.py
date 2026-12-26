"""Throwaway full stack for browser tests: embedded Postgres in a temp dir, seeded dataset, the app (API + MCP + built UI).

    python backend/scripts/e2e_server.py [port]
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pgserver  # noqa: E402

server = pgserver.get_server(tempfile.mkdtemp(prefix="twiggy-e2e-pg-"))
os.environ["DATABASE_URL"] = server.get_uri()
os.environ.setdefault("AGENT_RATE_LIMIT_REQUESTS", "1000")
os.environ.setdefault("EVAL_TOKEN_ENABLED", "true")
os.environ.setdefault("EVAL_TOKEN_RATE_LIMIT_REQUESTS", "0")

import logging  # noqa: E402

import uvicorn  # noqa: E402

from app.db import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

logging.getLogger().setLevel(logging.WARNING)  # the app configures INFO logging at import; keep test output readable
for noisy in ("httpx", "mcp", "twiggy"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
init_db()
with SessionLocal() as session:
    seed(session)
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8780, log_level="warning", proxy_headers=False)
