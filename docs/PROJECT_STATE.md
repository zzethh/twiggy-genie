# Project State

## Current milestone
Phase 1 (commerce backend) complete and tested locally. Next: Phase 2 (guardrail hardening + MCP server at `/mcp`).

## Completed work
- Phase 0: scaffolding, dataset, tooling.
- Phase 1: models, idempotent seed (`python -m app.seed`), signup/login/profile/address, `/api/eval/token`, restaurant/dish search (cuisine, veg, price, rating, ETA, diet and allergen safety), menus, single-restaurant carts with versioning, pricing in integer paise, preview -> confirmation -> atomic placement, renewed confirmation above Rs 2,000 or over budget, idempotency keys, order simulator (lazy, time-based), tracking, cancellation, structured errors.
- Verified over real HTTP with uvicorn against embedded Postgres: signup token, search, cart, preview, over-budget second stage, allergen rejection.

## In-progress work
None.

## Remaining work
- Phase 2: MCP server (8 tools, typed schemas, same bearer token), MCP tests with a real client, review that tool outputs are bounded/structured.
- Phase 3: agent loop, SSE streaming, Genie UI.
- Phase 4: evals (>=25 intents), ARCHITECTURE.md, deployment, README results.

## Architecture decisions
- Modular monolith: one FastAPI app serves REST, `/mcp` (FastMCP streamable HTTP mounted in-app) and later the built frontend. Rejected: separate MCP service, extra deploy and auth surface with no benefit.
- Python/FastAPI + SQLAlchemy 2 on Postgres. Dev/tests use embedded Postgres (pgserver) so concurrency tests (double place_order) run on real Postgres semantics; prod uses hosted Postgres (Neon). Rejected SQLite: different locking. Rejected Alembic for now: `create_all` plus idempotent seed is enough at this scale.
- `mcp>=1.10,<2` (1.30 installed). 2.x renamed FastMCP and changed APIs; 1.x supports output schemas and Streamable HTTP.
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
- GitHub: no remote exists and `gh` is not logged in. The SSH key can push but cannot create repos. The brief says the repo must be public and created after the brief unlocks. Nothing is pushed; all commits are local.
- No LLM key yet (needed Phase 3). No hosting accounts yet (container host + hosted Postgres, Phase 4). Docker unusable here.
- Prices differ a lot by city (Chennai cheapest dish is Rs 184; Bengaluru/Pune max Rs 409), so some intents (e.g. "dessert under 150" in Chennai-like conditions) may be infeasible; agent must refuse or offer alternatives.
- Duplicate dish names (882 extra rows over 739 repeated names) make "add the paneer biryani" ambiguous; agent must pick by dish id.
- `/api/eval/token` has no rate limit (by contract it is open).
- Second-stage confirmation: the backend only enforces the two-call protocol. The agent/MCP layer must put a real user turn between the two calls.
- Dev DB has no migrations; a model change requires deleting `backend/.pgdata`.

## Test status
`cd backend && ../.venv/bin/python -m pytest -q` -> 111 passed, 0 failed, 0 skipped (about 45 s). Runs against a throwaway embedded Postgres, needs no network or API keys. Per file: seed 7, auth/profile 11, catalog/filters 17, safety matrix 20, cart 11, isolation 4, orders (confirmation, reconfirm, idempotency, atomicity, simulator) 34, concurrency 5, health 2. Mutation check: removing the row locks makes 3 of the 5 concurrency tests fail; the other 2 are still protected by the unique constraint on `orders.confirmation_id`.

## Last completed commit
See `git log --oneline -1`. All local, none pushed.

## Next exact steps
1. Phase 2: `backend/app/mcp/server.py` using FastMCP (`mcp>=1.10,<2`), `stateless_http=True`, mounted at `/mcp` in the same app; bearer auth reusing `security.auth` token lookup.
2. Tools `search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order` as thin wrappers over `services/*`, with pydantic input and output models and the second-stage `reconfirm_total_paise` argument on `place_order`.
3. Tests with the MCP Python client over Streamable HTTP (auth, isolation, confirmation flow, injected descriptions never returned).
