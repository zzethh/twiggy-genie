# Hugging Face Spaces (Docker SDK) image: the same app as the root Dockerfile, on the port and user Spaces expect.
# The database is NOT in this container: DATABASE_URL (a Neon Postgres connection string) is a Space secret.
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
RUN useradd -m -u 1000 user && chown -R user /app
USER user
WORKDIR /app/backend
# Public demo defaults. Everything can be overridden with Space variables/secrets.
ENV APP_ENV=production LOG_FORMAT=json LLM_PROVIDER=rules \
    EVAL_TOKEN_ENABLED=true EVAL_TOKEN_TTL_SECONDS=604800 \
    EVAL_TOKEN_RATE_LIMIT_REQUESTS=600 AUTH_RATE_LIMIT_REQUESTS=120 AGENT_RATE_LIMIT_REQUESTS=60 \
    CORS_ALLOWED_ORIGINS=
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:7860/health/ready', timeout=4).status == 200 else 1)"
# One worker (rate limits are process-local). Migrations and the idempotent seed run against Neon before the server starts.
CMD ["sh", "-c", "python -m app.migrate upgrade && python -m app.seed --if-missing >/dev/null && exec uvicorn app.main:app --host 0.0.0.0 --port 7860 --workers 1 --no-proxy-headers --no-access-log"]
