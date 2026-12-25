# Project State

## Current milestone
Phase 3 (agent API) complete and tested offline. Next: Phase 4 (Genie UI with streaming, 25-intent eval run, ARCHITECTURE.md, deployment).

## Completed work
- Phase 0-2: scaffold, commerce backend, MCP server (see earlier commits; 166 tests).
- Phase 3: `backend/app/agent/` + `POST /api/agent/chat`. Interpreter (rules reader by default; OpenAI-compatible / Ollama provider optional; invalid model output falls back to rules), deterministic ranking and filtering, consent gate in code, allowlisted MCP gateway (own worker task per turn), session store with ownership, multi-turn constraint memory, option references ("the second one"), quantity edits, remove, swap for something less spicy, view/clear cart, order status and cancel, two-stage confirmation above Rs 2,000 or over budget, indeterminate-placement recovery without retry, labelled alternatives when nothing fits.

## In-progress work
None.

## Remaining work
- Phase 4: Vite + React UI (chat, tool-call trace, live cart, order tracking), SSE streaming, run the >=25 intents end to end and publish honest numbers (success, violations, tool calls, latency, cost), ARCHITECTURE.md, deployment.
- Needs from the user: an LLM key (or Ollama) to evaluate the model path; hosting accounts.

## Architecture decisions
- Modular monolith: one FastAPI app serves REST, `/mcp` (FastMCP streamable HTTP mounted in-app) and later the built frontend. Rejected: separate MCP service, extra deploy and auth surface with no benefit.
- Python/FastAPI + SQLAlchemy 2 on Postgres. Dev/tests use embedded Postgres (pgserver) so concurrency tests (double place_order) run on real Postgres semantics; prod uses hosted Postgres (Neon). Rejected SQLite: different locking. Rejected Alembic for now: `create_all` plus idempotent seed is enough at this scale.
- `mcp>=1.10,<2` (1.30 installed). 2.x renamed FastMCP and changed APIs; 1.x supports output schemas and Streamable HTTP.
- MCP package lives in `backend/app/mcp/` (not a top-level `mcp_server/`). It imports no services/models/db; main.py wires it to the REST API through an in-process `httpx.ASGITransport` (or `COMMERCE_API_BASE_URL`). Stateless Streamable HTTP so no session can hold an identity. Rejected: separate MCP process/port (second deployable, no gain), direct service imports (would bypass the API boundary).
- Tool design: money in rupees; `add_to_cart` has `mode` add/set/clear because only eight tools are allowed and "make it two" and switching restaurants need cart edits; errors are `isError` results with JSON text (the SDK validates `Annotated[CallToolResult, Model]` errors against the success schema, so structured error content was not possible). No auto `Idempotency-Key` on place_order: a reused confirmation must be rejected, recovery is `track_order`.
- Agent (Phase 3): the LLM only interprets the user's message into a validated schema and never sees shop data, so restaurant text cannot instruct it; all consequential wording is templated; consent (`consent.py`) is decided from the user's own words and is a precondition the MCP gateway enforces for `place_order`. Default interpreter is a rules reader so the product and tests work offline; a model is optional. Rejected: tool-calling LLM loop (the model would see untrusted tool output and choose side-effecting tools) and LangChain/LangGraph (no need). The agent imports only the pure `services.safety.normalize_allergens` to avoid a second allergen vocabulary; it reaches shop data solely through MCP.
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
- No real LLM has ever been called. The model path is tested only with a test double and mocked HTTP; model quality, latency and cost are unmeasured. The rules reader understands the dataset vocabulary and common phrasings, not arbitrary language.
- The Phase 3 prompt was truncated mid-sentence (Step 8, recommendation explanations); later steps (evals, docs, git instructions beyond what was visible) were not seen. Delivered everything visible; explanations are templated from real fields.
- Dataset quirks that limit what any agent can do: chicken/paneer biryani exist only in Hyderabad, Chennai, Mumbai; there is no soy-free Chinese dish in any city; the cheapest paneer biryani is Rs 184 so 10 of them is Rs 1,840 (under the Rs 2,000 rule; the Rs 400 budget still forces the second confirmation).
- Sessions are in memory: single worker only; no rate limit on /api/agent/chat.
- The agent assumes an "order ..." request means "pick the top match, add it and preview"; it still needs a yes to place. Users who want to browse first should not say "order".

## Test status
`cd backend && ../.venv/bin/python -m pytest -q tests` -> 331 passed, 0 failed, 0 skipped (about 130 s). 166 earlier (Phase 1: 111, MCP: 55) plus 165 agent tests: consent 53, flows 20, model/providers 29, security/failure 22, ranking and rules reader 41. All run offline against the real MCP server, backend and embedded Postgres; the model path uses a scripted test double.
Mutation checks (each broke at least one test): consent accepts any message; allergen filter removed; session ownership unchecked; pending preview not cleared after a placement attempt; gateway allows place_order without consent.
Bugs found by the tests and fixed: CancelledError escaping when the MCP server is unreachable (connection now owned by a worker task); shop outage reported as "no results"; "make it cheaper" parsed as a quantity; "no tree nuts" also matching "nuts"; plural dish names missing the shop's substring match.

## Last completed commit
See `git log --oneline -1`. Pushed to origin/main.

## Next exact steps
1. Frontend (`frontend/`, Vite + React + TS): chat, tool-call trace from `tool_calls`, live cart from `cart`/`order_preview`, order tracking; add an SSE variant of `/api/agent/chat`.
2. `evals/run_intents.py`: run >=25 of `data/twiggy_genie_v1/intents.json` through `/api/agent/chat`, score against each `expect`, record raw results, publish honest numbers. Decide how to treat intents whose dish does not exist in the user's city.
3. ARCHITECTURE.md, deployment (container host + hosted Postgres), then bonus features.
