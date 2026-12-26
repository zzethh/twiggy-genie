# Deployment

Status: files are written and `docker compose config` validates. **Images have not been built or run in the authoring environment** (no access to a Docker daemon there). `deploy/smoke.py` was exercised only against a plain `uvicorn` process. Treat every container statement here as untested until you have run the checks below.

## Topology
```
internet --443--> Caddy (profile `https`, automatic TLS, SSE not buffered or compressed)
                    \--> app:8000  (FastAPI: /api, /mcp, built web UI, Genie agent; one worker)
                              \--> db:5432 (postgres:16, volume pgdata, no published port)
```
`/mcp` is served by the same app (it is the required remote MCP endpoint, bearer-token protected); the MCP code reaches the commerce API in-process. Without the `https` profile the app listens on `127.0.0.1:8000` only; set `APP_BIND=0.0.0.0` to expose it.

## Run
```bash
cp .env.example .env        # set POSTGRES_PASSWORD (letters and digits only: it is placed in a URL)
docker compose up --build -d
docker compose ps           # db and app should become healthy
python3 deploy/smoke.py http://localhost:8000
docker compose restart app && python3 deploy/smoke.py http://localhost:8000 --after-restart
docker compose down && docker compose up -d && python3 deploy/smoke.py http://localhost:8000 --after-restart   # data survives `down`
```
HTTPS: set `DOMAIN` (DNS pointing at the host, ports 80/443 open) and `docker compose --profile https up --build -d`; leave `APP_BIND` on 127.0.0.1.
Live model from a container: `LLM_PROVIDER=ollama`, `LLM_BASE_URL=http://host.docker.internal:11434`, `LLM_MODEL=...` (compose maps `host.docker.internal`).

## Behaviour to know
- **Schema:** `init_db()` runs `create_all` on start: it creates missing tables and never drops or alters. There are no migrations; a schema change needs a manual migration or a fresh database. Seeding is idempotent.
- **Single worker** (`--workers 1`): agent sessions (30 min TTL) and rate limits live in process memory. A restart forgets conversations (orders and carts are in Postgres) and resets the limits. Do not scale horizontally without moving both into a shared store.
- Rate limits: agent 30/min per user, signup/login 10/min per client address (the app ignores `X-Forwarded-For`; uvicorn runs with `--no-proxy-headers`, so behind Caddy all clients share Caddy's address for the auth limit. Tolerable for a demo, a limitation for production).
- `EVAL_TOKEN_ENABLED=true` lets anyone mint a throwaway user (`POST /api/eval/token`, needed by the hackathon harness and Quick demo). Set it to `false` for anything that is not a demo.
- CORS is same-origin only (`CORS_ALLOWED_ORIGINS` empty); no credentials, no wildcard.
- Images use floating tags (`node:22-alpine`, `python:3.10-slim`, `postgres:16-alpine`, `caddy:2-alpine`), not digests. Python dependencies are pinned in `backend/requirements.txt`. The app runs as uid 10001; no privileged containers, no secrets in the image (the password and keys come from the environment).

## Backup and reset
```bash
docker compose exec -T db pg_dump -U twiggy twiggy > backup.sql              # backup
docker compose exec -T db psql -U twiggy twiggy < backup.sql                 # restore into an empty database
docker compose down -v                                                       # DESTRUCTIVE demo reset: deletes the pgdata volume
```
Nothing resets data automatically on startup.

## What still needs a Docker-capable machine
Image build, `compose up`, container health, the smoke test inside containers, restart persistence, Caddy/HTTPS and any cloud deployment. CI (`.github/workflows/ci.yml`, job `deploy-config`) also builds the image, and has not yet run on GitHub.
