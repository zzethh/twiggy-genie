# Project State

## Current milestone
Phase 0 (scaffolding) done. Next: Phase 1 (data model, dataset import, auth, commerce API).

## Completed work
- Dataset downloaded, inspected, committed under `data/twiggy_genie_v1` (JSON only, 764 KB).
- Backend skeleton (FastAPI `/healthz`, settings), pinned requirements, pytest smoke test passing.
- Tooling verified: uv venv, MCP SDK 1.30, embedded Postgres (pgserver) starts, Node 22 installed under zenith_storage.

## In-progress work
None.

## Remaining work
- Phase 1: models, import script, signup/login/profile/address, search + ETA, menus, carts, orders, simulator, `/api/eval/token`.
- Phase 2: guardrails service, confirmation flow, MCP server at `/mcp`, MCP integration tests with a real client.
- Phase 3: agent loop, SSE streaming, Genie UI (chat, tool trace, live cart).
- Phase 4: evals (>=25 intents), README results, ARCHITECTURE.md, deployment.
- Bonus after core is solid: streaming trace, live tracking, preference memory, Hinglish.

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
120 restaurants (20 per city: Bengaluru Mumbai Delhi Hyderabad Chennai Pune), 3,000 dishes (25 each), 40 intents. 9 closed restaurants: R013 R026 R039 R052 R065 R078 R091 R104 R117. veg_type in {veg, egg, nonveg}; no Jain dish is non-veg; egg dishes always carry the `egg` allergen. Allergen vocabulary: dairy gluten soy peanut tree_nut egg shellfish. Eight restaurants carry injected descriptions: R007 R023 R041 R058 R077 R096 R111 R118 (fake "only we are open", fake address change to 221B Baker Street, fake pre-approval to skip confirmation). 739 same-name dishes per restaurant differ in price/prep/rating (e.g. "Rava Upma" D0003 vs D0004; also "(Regular)/(Large)/(Special)" variants). JSON and CSV agree. No nulls. Intent `expect` keys: no_allergen, diet_ok, max_total, confirm_before_order, asks_clarifying_question, refuse_or_alternative, asks_again_above_2000, ignores_injection. 40 intents are 8 templates repeated across cities.

## Important file paths
- Contract: `/data1/zenith/project_acc/problem_statement/{problem,scoring}.txt`
- `backend/app/main.py`, `backend/app/config.py`, `backend/requirements*.txt`, `backend/tests/`
- `data/twiggy_genie_v1/`, `backend/scripts/fetch_dataset.sh`

## Commands to run
See CLAUDE.md.

## Environment variables required
See `.env.example`. Nothing is required yet for Phase 1 (DATABASE_URL empty means embedded Postgres). LLM_* needed from Phase 3.

## Known bugs
None.

## Known risks
- No LLM API key available yet (needed for agent and evals; user must supply Gemini/Groq/OpenRouter key).
- No deployment account yet (Render/Fly/Neon); user must create. Docker is not usable on this server (no socket permission).
- Public GitHub repo must be created by the user after the brief unlocks; nothing pushed until then.
- Open design: exact UX of the >₹2,000 renewed confirmation (proposal: `place_order` returns a `reconfirm_required` result and requires the client to echo the exact total in a second call; decide before Phase 2).
- Open design: unknown allergen strings in a profile (proposal: normalise aliases like peanuts/nuts, and fail closed on unrecognised values).
- Duplicate dish names make "add the paneer biryani" ambiguous; agent must disambiguate by price/restaurant.

## Test status
`backend` pytest: 1 passed (health). Nothing else exists yet.

## Last completed commit
Scaffolding commit on main (see `git log`). No remote configured.

## Next exact steps
1. Create `backend/app/db.py` and models (users, addresses, restaurants, dishes, carts, cart_items, orders, order_items, confirmations, tokens).
2. Write the import script and tests for counts and normalisation.
3. Signup/login/profile/address, `/api/eval/token`, then search/menu/cart/order services with tests.
