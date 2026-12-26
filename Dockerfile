# Twiggy Genie: one image serving the API, the MCP server, the agent and the built web UI.
# Not built or run in the authoring environment (no container runtime access there); see docs/PROJECT_STATE.md.
FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.10-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend/ backend/
COPY data/ data/
COPY --from=ui /ui/dist frontend/dist
RUN useradd --create-home --uid 10001 twiggy && chown -R twiggy /app
USER twiggy
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=4).status == 200 else 1)"
# Migrations first (a Phase 5 database without alembic_version is stamped and upgraded), then the idempotent seed.
# --no-proxy-headers: the app decides itself which forwarded headers to believe (TRUSTED_PROXIES). --no-access-log: the app logs
# requests in its own redacted format. Rate limits are process-local, so one worker; conversations live in PostgreSQL.
CMD ["sh", "-c", "python -m app.migrate upgrade && python -m app.seed --if-missing >/dev/null && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-proxy-headers --no-access-log"]
