# Operations

## Runtime facts
| Thing | Where |
|---|---|
| Health | `GET /health/live` (process up, touches nothing), `GET /health/ready` (database reachable and, in production, schema at head; 503 `{"status":"not_ready"}` otherwise, no details) |
| Logs | stdout, JSON when `LOG_FORMAT=json` (compose default). One `event=...` line per operational event (below). Each request has an `X-Request-ID` (also in every log line as `request_id`) |
| Conversations | PostgreSQL `agent_sessions` (idle expiry `AGENT_SESSION_TTL_SECONDS`, deleted `AGENT_SESSION_RETENTION_SECONDS` after expiry, cleanup runs inside the app at most every 5 minutes) |
| Schema | Alembic; `python -m app.migrate status|upgrade|downgrade` |
| Workers | exactly one (`--workers 1`): the rate limiter is process-local. Extra app instances would share conversations safely (per-turn leases) but not rate limits |

## Operational events (grep `"event": "<name>"`)
`http_request` (method, route template, status, ms; WARNING for 5xx) - `llm_interpret` (provider, ok, attempts, ms, dropped/added by validation) - `llm_fallback` (the rules reader took over; the user is told) - `session_busy` / `session_lease_lost` - `not_ready` (reason class only) - plus the MCP tool lines (`tool=<name> ok|failed`) and order lines from the gateway. Order previews, confirmation failures, unknown placement outcomes and reconciliations are visible as the tool traces (`place_order`, `track_order`) in each reply's `tool_calls` and as MCP error codes; a dedicated counter endpoint was not built.

## Routine tasks
```bash
docker compose ps                                  # health of db and app
docker compose logs -f app | jq -c 'select(.level!="INFO")'     # warnings and errors (jq optional)
docker compose exec -T db pg_dump -U twiggy twiggy > backup.sql  # backup
docker compose exec app python -m app.migrate status             # schema revision
docker compose restart app                         # conversations survive; rate-limit counters reset
```

## Troubleshooting
| Symptom | Likely cause | What to do |
|---|---|---|
| App container unhealthy / restarting | database not ready, schema behind, bad config | `docker compose logs app`: "refusing to start in production: ..." names the config problem; "database schema is at X but this release needs Y" -> `docker compose exec app python -m app.migrate upgrade` (the image does this on start) |
| `/health/ready` 503 | PostgreSQL unreachable or schema mismatch | `docker compose ps db`; check `docker compose logs db`; `app.migrate status` |
| "Previous message is still being processed" (409 `SESSION_BUSY`) | a second message arrived while the first was running (or an instance died mid-turn) | wait; a crashed holder is overtaken after `AGENT_SESSION_LEASE_SECONDS` (180 s) |
| Replies mention "simpler matching" | the language model failed (timeout, invalid output) and rules took over | check Ollama/provider reachability (`curl $LLM_BASE_URL/api/tags`), `llm_fallback` log events, `LLM_TIMEOUT_SECONDS`; the app keeps working on rules |
| Many `invalid` model outputs | model does not follow JSON mode | try another model; counts in `llm_interpret ok=false error=invalid`; raw output is never logged |
| Browser shows "check your latest status" | SSE dropped or exceeded 90 s | the UI recovers through `GET /api/agent/sessions/{id}/latest` (read-only); it never resends a message that was accepted |
| "I couldn't confirm whether your order was placed" | `place_order` answer lost | the agent looked at the order list and did **not** retry. Ask "where is my order"; if absent, start again. Check `track_order` and the `orders` table |
| 401 on everything | token expired (7 days; demo 24 h) or demo endpoint off | log in again; `EVAL_TOKEN_ENABLED` for demos |
| 429 | rate limit (agent 30/min per user, auth 10/min per address) | wait the `retry_after_seconds`; behind a proxy make sure `TRUSTED_PROXIES` lists it, otherwise all users share one address |
| CORS error in the browser | UI served from a different origin | same-origin deployment needs no CORS; otherwise list the origin in `CORS_ALLOWED_ORIGINS` (never `*`) |
| MCP client gets 401/503 | token invalid or backend unreachable | `POST /mcp` with `Authorization: Bearer ...` and `Accept: application/json, text/event-stream`; `deploy/smoke.py` exercises it |
| Streaming looks batched behind a proxy | proxy buffering/compression | Caddyfile excludes `/api/agent/chat/stream` from `encode` and uses `flush_interval -1`; other proxies need the same |

## Demo reset (destructive, explicit)
`docker compose down -v` deletes the database volume. Nothing resets data automatically.
