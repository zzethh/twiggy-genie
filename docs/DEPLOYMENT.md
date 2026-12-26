# Deployment

Evidence status is stated per item at the bottom (section "What has actually been run"). Short version: the full compose stack is built and run, smoke-tested, restarted and put behind Caddy **by GitHub Actions** (job `docker`); it has not been run on the authoring machine (no access to a Docker daemon there).

## Topology
```
internet --443--> Caddy (profile `https`: TLS, HSTS, SSE not buffered or compressed)
                    \--> app:8000  (FastAPI: /api, /mcp, built UI, Genie agent; ONE worker)
                              \--> db:5432 (postgres:16, volume pgdata, never published)
```
Everything is on a private compose network `172.28.0.0/24`; Caddy has the fixed address `172.28.0.10`, which is the only proxy the app trusts for `X-Forwarded-For` (`TRUSTED_PROXIES`). Without the `https` profile the app listens on `127.0.0.1:8000` only; `APP_BIND=0.0.0.0` exposes it (then no proxy is trusted, which is correct for direct access).

## Local development (no Docker)
Requirements: Python 3.10, Node 22 (for the UI), nothing else; PostgreSQL is embedded (`pgserver`) unless `DATABASE_URL` is set.
```bash
uv venv .venv && uv pip install --python .venv/bin/python -r backend/requirements-dev.txt   # or python -m venv + pip
cd frontend && npm ci && npm run build && cd ..              # UI is served by the backend
cd backend && EVAL_TOKEN_ENABLED=true ../.venv/bin/python -m uvicorn app.main:app --port 8000 --no-proxy-headers
# open http://localhost:8000 and use "Quick demo" (needs EVAL_TOKEN_ENABLED=true); MCP at http://localhost:8000/mcp
```
Development mode creates tables itself (`create_all`) and seeds with `python -m app.seed`. Language model (optional): `LLM_PROVIDER=ollama LLM_BASE_URL=http://localhost:11434 LLM_MODEL=gemma3:27b`; the rules provider needs nothing. Tests: `cd backend && ../.venv/bin/python -m pytest -q`.

## Docker (production-style)
```bash
cp .env.example .env     # set POSTGRES_PASSWORD (letters and digits only: it is placed in a URL); keep APP_ENV unset (compose sets production)
# hackathon harness or a demo: also set EVAL_TOKEN_ENABLED=true in .env (default false)
docker compose up -d --build --wait         # builds, runs migrations, seeds, waits for health
docker compose ps && python3 deploy/smoke.py http://localhost:8000
docker compose restart app && python3 deploy/smoke.py http://localhost:8000 --after-restart
docker compose logs -f app
```
HTTPS: DNS `A/AAAA` for `$DOMAIN` pointing at the host, ports 80 and 443 open, `DOMAIN=example.org docker compose --profile https up -d --build --wait`. Caddy obtains and renews certificates itself (volume `caddy_data`); keep `APP_BIND` at `127.0.0.1` so the only public entry is Caddy. With `DOMAIN=localhost` Caddy uses its internal CA (browsers warn; `deploy/smoke.py --insecure` accepts it). Secrets: generate the password with `openssl rand -hex 16`; never commit `.env`.

### Production mode (`APP_ENV=production`, set by compose)
Start-up **refuses** (container exits, health never turns green) when: `DATABASE_URL` is empty, `CORS_ALLOWED_ORIGINS` contains `*`, `TRUSTED_PROXIES` is malformed, token TTLs are not positive, sessions are not in PostgreSQL, or the schema is not at the latest Alembic revision. The image runs `python -m app.migrate upgrade` before the app, so a normal start migrates itself.

## Database migrations (Alembic)
| Command (inside the app container or backend dir) | What it does |
|---|---|
| `python -m app.migrate status` | prints `current=... head=...` |
| `python -m app.migrate upgrade` | empty database -> latest; **a Phase 5 database (tables but no `alembic_version`) is stamped as the baseline `0001` and upgraded in place, keeping its data** |
| `python -m app.migrate downgrade 0002` | one step back. `0003` -> `0002` removes the token `expires_at` column; `0002` -> `0001` **drops the conversations table** (orders, carts and users are untouched) |

Revisions: `0001` baseline = the Phase 5 schema; `0002` `agent_sessions`; `0003` `auth_tokens.expires_at` (existing tokens get 7 days from creation; older ones expire at once). Tests (`backend/tests/test_migrations.py`, real PostgreSQL): fresh database to head with no drift between models and migrations, Phase 5 database upgraded with data kept, downgrade and re-upgrade, refusal to start on an old schema. **Take a backup before any downgrade.** Recovery from a failed upgrade: restore the backup (below) and re-run; Alembic runs each revision in a transaction (PostgreSQL), so a failed revision leaves the previous schema.

## Backup, restore, reset
```bash
docker compose exec -T db pg_dump -U twiggy twiggy > backup.sql        # backup (users, carts, orders, conversations)
docker compose exec -T db psql -U twiggy twiggy < backup.sql           # restore into an empty database
docker compose down                                                    # stop, keep data
docker compose down -v                                                 # DESTRUCTIVE: deletes the database volume (demo reset)
```
The dataset is re-seeded on every start (idempotent).

## Behaviour to know
- **One worker.** Conversations are in PostgreSQL (restart-safe, shareable by several instances: a per-turn lease serialises a conversation; a second message waits up to 25 s, then gets 409 `SESSION_BUSY`). Rate-limit counters are still per process, so more than one instance weakens limits.
- Rate limits: agent 30/min per user, sign-up/login 10/min per client address, demo token 30/min per client address. Behind Caddy the client address comes from the trusted `X-Forwarded-For`.
- `EVAL_TOKEN_ENABLED` is **false** unless you set it. Demo tokens expire after 24 h.
- CORS is same-origin only in compose (`CORS_ALLOWED_ORIGINS` empty).
- Images use floating tags (`node:22-alpine`, `python:3.10-slim`, `postgres:16-alpine`, `caddy:2-alpine`); the app runs as uid 10001, `restart: unless-stopped` on every service.

## What has actually been run
| Item | Status | Where |
|---|---|---|
| `docker compose config` (default and `https` profile) | PASS | CI job `docker` |
| Image build | see EVALUATION/RELEASE_CHECKLIST for the run id | CI job `docker` (and `deploy-config` in the Phase 5 run: PASS) |
| compose up with health checks, smoke test, app restart, down/up with persistent volume, HTTPS via Caddy internal CA, trusted-proxy spoof test | see RELEASE_CHECKLIST for the run id and result | CI job `docker` on a GitHub-hosted runner |
| Production-mode server against a separate PostgreSQL service, migrations up/down/up, smoke, restart persistence | see RELEASE_CHECKLIST | CI job `postgres-service` |
| Local Docker daemon | **BLOCKED**: socket is `root:docker`, user not in group, no sudo; rootless Docker fails (`newuidmap` missing) | authoring machine |
| Public domain, real Let's Encrypt certificate, cloud host | **NOT RUN** (no domain or hosting account) | - |
