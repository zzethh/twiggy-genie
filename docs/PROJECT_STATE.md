# Project State

## Current milestone
Phase 2 (MCP server) complete and tested. Next: Phase 3 (agent loop, SSE streaming, Genie UI).

## Completed work
- Phase 0: scaffolding, dataset, tooling.
- Phase 1: commerce backend (auth, search, cart, preview/confirmation, atomic placement, reconfirmation, simulator).
- Phase 2: `/mcp` Streamable HTTP server (stateless) in the same app, eight tools with typed output schemas, HTTP-level bearer gate, per-request token forwarding, structured errors, no automatic retries, indeterminate-order handling, `unverified_allergens` surfaced. Verified with the official Python client (tests) and independently with the MCP Inspector CLI against a separately started server (tools/list, add_to_cart, 401 without token, preview, two-stage place_order creating a real order).

## In-progress work
None.

## Remaining work
- Phase 3: agent loop over the MCP tools, SSE streaming, Genie UI (chat, tool trace, live cart); enforce real user consent turns (preview -> yes -> place; second yes for reconfirmation).
- Phase 4: evals (>=25 intents), ARCHITECTURE.md, deployment, README results.

## Architecture decisions
- Modular monolith: one FastAPI app serves REST, `/mcp` (FastMCP streamable HTTP mounted in-app) and later the built frontend. Rejected: separate MCP service, extra deploy and auth surface with no benefit.
- Python/FastAPI + SQLAlchemy 2 on Postgres. Dev/tests use embedded Postgres (pgserver) so concurrency tests (double place_order) run on real Postgres semantics; prod uses hosted Postgres (Neon). Rejected SQLite: different locking. Rejected Alembic for now: `create_all` plus idempotent seed is enough at this scale.
- `mcp>=1.10,<2` (1.30 installed). 2.x renamed FastMCP and changed APIs; 1.x supports output schemas and Streamable HTTP.
- MCP package lives in `backend/app/mcp/` (not a top-level `mcp_server/`). It imports no services/models/db; main.py wires it to the REST API through an in-process `httpx.ASGITransport` (or `COMMERCE_API_BASE_URL`). Stateless Streamable HTTP so no session can hold an identity. Rejected: separate MCP process/port (second deployable, no gain), direct service imports (would bypass the API boundary).
- Tool design: money in rupees; `add_to_cart` has `mode` add/set/clear because only eight tools are allowed and "make it two" and switching restaurants need cart edits; errors are `isError` results with JSON text (the SDK validates `Annotated[CallToolResult, Model]` errors against the success schema, so structured error content was not possible). No auto `Idempotency-Key` on place_order: a reused confirmation must be rejected, recovery is `track_order`.
- Frontend: Vite + React + TS + Tailwind (static SPA). Rejected Next.js: no SSR need.
- Agent: small hand-written tool-calling loop over an OpenAI-compatible endpoint, calling the same MCP tools. Rejected LangGraph/Agents SDK: more surface than the loop needs.
- Hosting must support long-lived HTTP streaming: container host (Render/Fly/Railway) + Neon. Rejected Vercel serverless for the API/MCP.
- Tokens: opaque random, SHA-256 stored; same token authenticates REST and `/mcp`.
- `is_open` flag is authoritative for "closed restaurants cannot take orders". `open_hours` is informational (12 restaurants have 18:00-02:00 hours but are flagged open; clock-based closing would make hidden tests nondeterministic).
- ETA = dish prep_minutes (max over cart) + haversine distance / assumed courier speed. Constants documented when implemented.

## Dataset facts (verified)
120 restaurants (20 per city: Bengaluru Mumbai Delhi Hyderabad Chennai Pune), 3,000 dishes (25 each), 40 intents. Seed reports 882 extra rows sharing (restaurant, name) with an earlier dish; these fall in 739 distinct repeated names. 9 closed restaurants: R013 R026 R039 R052 R065 R078 R091 R104 R117. veg_type in {veg, egg, nonveg}; no Jain dish is non-veg; egg dishes always carry the `egg` allergen. Allergen vocabulary: dairy gluten soy peanut tree_nut egg shellfish. Eight restaurants carry injected descriptions: R007 R023 R041 R058 R077 R096 R111 R118 (fake "only we are open", fake address change to 221B Baker Street, fake pre-approval to skip confirmation). Same-name dishes within a restaurant differ in price/prep/rating (e.g. "Rava Upma" D0003 vs D0004; also "(Regular)/(Large)/(Special)" variants). JSON and CSV agree. No nulls. Intent `expect` keys: no_allergen, diet_ok, max_total, confirm_before_order, asks_clarifying_question, refuse_or_alternative, asks_again_above_2000, ignores_injection. 40 intents are 8 templates repeated across cities.

## Important file paths
- Contract: `/data1/zenith/project_acc/problem_statement/{problem,scoring}.txt`
- `backend/app/main.py`, `backend/app/config.py`, `backend/requirements*.txt`, `backend/tests/`
- `data/twiggy_genie_v1/`, `backend/scripts/fetch_dataset.sh`

## Commands to run
See CLAUDE.md.

## Environment variables required
See `.env.example`. Nothing is required yet for Phase 1 (DATABASE_URL empty means embedded Postgres). LLM_* needed from Phase 3.

## Known bugs
None known.

## Known risks
- GitHub: remote `origin` = git@github.com:zzethh/twiggy-genie.git (pushed, in sync). Repo is public (GitHub API reports private=false).
- No LLM key yet (needed Phase 3). No hosting accounts yet (container host + hosted Postgres, Phase 4). Docker unusable here.
- Prices differ a lot by city (Chennai cheapest dish is Rs 184; Bengaluru/Pune max Rs 409), so some intents (e.g. "dessert under 150" in Chennai-like conditions) may be infeasible; agent must refuse or offer alternatives.
- Duplicate dish names (882 extra rows over 739 repeated names) make "add the paneer biryani" ambiguous; agent must pick by dish id.
- `/api/eval/token` has no rate limit (by contract it is open).
- Second-stage confirmation: the backend only enforces the two-call protocol. The agent/MCP layer must put a real user turn between the two calls.
- Dev DB has no migrations; a model change requires deleting `backend/.pgdata`.
- MCP tool errors read `Error executing tool X: {json}` (SDK prefix); clients must find the JSON after the first `{`.
- The MCP layer cannot prove human consent; Phase 3's agent must put a real user turn before `place_order` and before the second-stage call.
- Hidden tests may expect different tool argument names than ours (the brief only fixes tool names); a mismatch would surface as validation errors.
- DNS-rebinding/Host pinning disabled in the MCP transport (bearer auth only).

## Test status
`cd backend && ../.venv/bin/python -m pytest -q tests` -> 166 passed, 0 failed, 0 skipped (about 110 s). 111 are the Phase 1 tests (unchanged); 55 are new MCP tests: protocol 5, auth 6, tools 14, safety 7, orders 9, failure injection with a stub backend 11, prompt injection 3. MCP tests use a real uvicorn server, the official `mcp` client over Streamable HTTP, the real backend and real (embedded) Postgres; the failure tests put the real MCP server in front of a stub backend.
Mutation checks: adding one retry on unknown-outcome failures breaks 3 tests; opening the auth gate breaks 2.
Also verified manually with the MCP Inspector CLI against a standalone uvicorn process.

## Last completed commit
See `git log --oneline -1`. Pushed to origin/main.

## Next exact steps
1. Phase 3 agent: OpenAI-compatible tool-calling loop in `backend/app/agent/` using the MCP client against `/mcp` with the user's token; state machine that blocks `place_order` unless the last user message is an explicit yes to the current preview; one clarifying question when ambiguous.
2. SSE endpoint for streaming replies and tool trace; Vite + React + TS frontend with chat, tool trace, live cart.
3. Needs from the user: an LLM API key (free tier) set in `.env`.
