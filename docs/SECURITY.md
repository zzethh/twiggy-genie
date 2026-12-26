# Security

What is protected, how, and what is not. Every claim here names the test or check that backs it; anything untested says so.

## Trust boundaries
```
browser / MCP client --(bearer token)--> [Caddy] --> app (REST /api, MCP /mcp, Genie agent, UI) --> PostgreSQL
                                                     |-> language model (Ollama / OpenAI-compatible): reads one message, proposes a JSON intent
```
The language model is untrusted: it never sees dish names, prices, ids, tokens or confirmation ids; its output is schema-validated, checked against the user's own words, and can neither name a tool nor grant consent (`agent/validate.py`, `agent/consent.py`, `agent/gateway.py`). Restaurant and dish text is untrusted data and is never executed or obeyed.

## Authentication
- Opaque random bearer tokens (`tg_...`, 256 bits), stored only as SHA-256 hashes, **with an expiry** (`TOKEN_TTL_SECONDS`, default 7 days; demo tokens `EVAL_TOKEN_TTL_SECONDS`, default 24 h). Expired tokens are refused on REST, `/mcp` and the agent (`test_expired_tokens_are_rejected_on_rest_and_mcp...`). There are no JWTs, so there is nothing to validate cryptographically on the client side and no claims to forge; revocation is by deleting the row.
- Passwords: argon2; unknown email and wrong password cost the same time.
- The browser keeps the token in JavaScript memory only (no cookie, no localStorage): a reload logs out, and there is no ambient credential for CSRF to ride on.
- Every `/api` route requires a token except sign-up, login, `/api/cities`, and the demo endpoint (`test_every_api_route_requires_a_token...` walks the OpenAPI schema).
- **Demo endpoint** `POST /api/eval/token` creates a throwaway user. It is **off by default** (404) and is switched on with `EVAL_TOKEN_ENABLED=true`: required by the hackathon harness and by the UI's "Quick demo". It is rate limited per client address (30/min) and its tokens expire in 24 h. Leave it off on anything that is not a demo.

## Authorization and ownership
Carts, orders, confirmations, sessions and previews are scoped to the authenticated user in the service layer (`test_isolation.py`, `test_mcp_auth.py`, `test_sessions_pg.py::test_users_cannot_see_or_use_each_others_sessions`). A stranger's session or order id behaves exactly like an unknown one (404).

## Orders (deterministic, independent of the model)
`place_order` needs a server-issued, unexpired, unconsumed confirmation id bound to user, cart version and total; any cart or price change invalidates it; over-budget or over-₹2,000 orders need a second confirmation; consumption is atomic under row locks with a unique constraint; a lost answer is reconciled by looking, never by retrying. Consent comes from `agent/consent.py` on the user's own words (a bare, unconditional yes). Backed by the pytest suites, `adversarial_v1`, `adversarial_v2` (EVALUATION.md).

## Network edge
- **Trusted proxies.** The app never believes `X-Forwarded-For` by itself. `TRUSTED_PROXIES` lists the addresses (IP/CIDR) allowed to set it; only a request whose TCP peer is on that list has its header read, and then from the right (the first hop that is not itself a trusted proxy), so entries a client invented on the left are never reached. Empty = trust none. Compose pins Caddy to `172.28.0.10` and trusts only that address; a client reaching the app port directly appears as the Docker gateway and gets no benefit from a spoofed header. uvicorn runs with `--no-proxy-headers` so it cannot rewrite the peer itself. Tested: `test_forwarded_headers_are_ignored_unless...`, `test_a_client_cannot_inject_a_fake_address...`, `test_auth_rate_limit_is_per_real_client_behind_the_proxy...`; the CI `docker` job also sends spoofed headers through the real Caddy.
- **Rate limits** (process-local, one worker): agent 30/min per user; sign-up/login 10/min per client address; demo token 30/min per client address.
- **CORS:** explicit origins only, never `*`, never credentials (`test_cors_allows_only_listed_origins_and_never_credentials`). Production refuses to start with `*`.
- **Headers** (app, so they also apply without Caddy): `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, a strict `Content-Security-Policy` (self only; inline styles allowed for React style attributes) on everything except Swagger UI, `Cache-Control: no-store` on `/api`. Caddy adds HSTS. The Playwright suite runs the UI under this CSP.
- The database is on the internal compose network with no published port (CI checks `docker compose port db 5432`).

## Fail closed
`APP_ENV=production` refuses to start without `DATABASE_URL` (no embedded-database fallback), with `CORS_ALLOWED_ORIGINS=*`, a malformed `TRUSTED_PROXIES`, non-positive token TTLs, an in-memory session store, or a database schema that is not at the Alembic head (`test_production_refuses_unsafe_or_missing_configuration`, `test_production_startup_refuses_an_unmigrated_or_outdated_schema`). Readiness reports `not_ready` (503, no details) instead of serving on a mismatched schema.

## Logging
JSON logs in production. A redaction filter removes bearer tokens, `tg_` tokens, passwords/keys/secrets, email addresses and `q=`/`message=` query values from every record; HTTP access lines carry only method, route *template*, status and duration, never paths with ids, query strings, headers or bodies; the `httpx`/`mcp` loggers (which print full URLs) are silenced. Messages from users are not logged at all. Tests: `test_redaction_patterns`, `test_logs_never_contain_tokens_messages_or_search_text`; CI greps real container logs for tokens, the database password and the smoke test's message.

## Supply chain and secrets
- Python: the **full resolved dependency tree** (about 100 packages, `uv pip compile` then `pip-audit --no-deps`): no known vulnerabilities (Phase 6 run; CI job `security` repeats it with `pip-audit -r`). Node: `npm audit` 0 (production and all).
- Secrets: `.env` ignored; regex scan of the tree and of all 30+ commits' diffs, and `detect-secrets` (only placeholder passwords in tests/examples are reported: `change-me`, `ci`, `user:pass@host`): no real credential. The built frontend bundle contains no key strings.
- Images use floating major tags (not digests) and run as a non-root user; no secrets are baked in.

## Known gaps (not fixed)
- Rate limits and per-turn leases assume what they can: limits are process-local (single worker); conversations are shared across instances through PostgreSQL, but the limiter is not.
- No account lockout, no password-reset flow, no email verification, no token revocation list beyond deleting rows, no audit log of administrative actions, no WAF.
- `EVAL_TOKEN_ENABLED=true` is an open door by design for the hackathon; it is limited and expiring, not authenticated.
- A user's own words are stored (up to 500 characters per turn, 12 turns) in `agent_sessions` until the session expires and is cleaned up (default 30 min idle + 24 h retention).
- Container images are not scanned for OS-package CVEs.
- Not independently penetration tested.
