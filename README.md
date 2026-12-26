# Twiggy Genie

Order food from any AI assistant, over MCP. A commerce API, a remote MCP server and the Genie web agent.

**Status: commerce API, MCP server, Genie agent (REST and streaming, rules provider on the public demo), web UI with a live cart panel, PostgreSQL sessions and migrations, evaluation suite and deployment files are built. The public demo is deployed and was verified over HTTPS on 2026-12-26 (see `docs/PUBLIC_DEMO_VERIFICATION.md`). Not implemented: preference memory (G2), pushed live order tracking in chat (G3) and the bonus features. See `docs/SUBMISSION_CHECKLIST.md` for the full compliance matrix.**

## Live demo

- App: https://twiggy-genie-wdco.onrender.com (free Render web service, database on Neon free Postgres; the first request after idle can take about a minute to wake it).
- MCP endpoint: `https://twiggy-genie-wdco.onrender.com/mcp` (Streamable HTTP, `Authorization: Bearer <token>`).
- Test token: `curl -X POST https://twiggy-genie-wdco.onrender.com/api/eval/token -H 'content-type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'`
- The language model on the public demo is the deterministic rules provider (no LLM); Gemma/Qwen via Ollama are supported locally and evaluated in `EVALUATION.md`.
- Orders are simulated; no payment is taken.

## Try it in two minutes (no install)

1. Open https://twiggy-genie-wdco.onrender.com. If it has been idle, the first load can take up to about a minute; the page says so while it connects.
2. Choose **Quick demo**, pick a diet, city and allergies (for example vegetarian, Bengaluru, peanut), then **Start demo**. This creates a throwaway profile; there are no shared passwords. (Or **Create account** with any email and an 8+ character password.)
3. In the Genie chat on the right, send these in order (each was run against the live deployment on 2026-12-26):
   - `Find vegetarian meals under ₹300` : ranked options that respect your diet and allergies.
   - `spicy vegetarian dinner under ₹300 that arrives in 30 minutes` : the brief's style of request.
   - `add option 1`, then `make it two` : the cart and the order preview update; **nothing is ordered yet**.
   - `checkout` : the review card with the exact total.
   - `yes` (or the "Yes, place this order" button) : the simulated order is placed once.
   - `where is my order` : the status comes from the backend (the Orders page shows live progress).
4. For the MCP side, get a token with the `curl` above and point any MCP client (Claude Desktop, Cursor, MCP Inspector) at `/mcp` with `Authorization: Bearer <token>`. Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

What a judge should know: with a peanut allergy, dishes containing peanut still appear on a menu but are marked "Not suitable for you" with the Add button disabled, search and Genie never recommend them, and adding one through the API or MCP is refused (`DISH_NOT_SAFE`). Unknown ingredient data is reported as unverified, never as safe. The public demo uses the deterministic rules reader, not a language model.

## Safety guarantees (enforced in code, not in a prompt)

- A dish that breaks the user's diet or contains their allergen cannot be added, previewed or ordered, through the UI, the API, MCP or the agent.
- `place_order` needs a valid, unexpired, unused `confirmation_id` from `preview_order`, bound to the user, cart contents and price; a second confirmation is needed above the budget or ₹2,000; a placement is never retried when its outcome is uncertain.
- Restaurant text is untrusted data: injected instructions in descriptions are never returned by the API nor obeyed.
- Every cart and order belongs to one user; other users' orders are invisible.

## Feature status

| Feature | Status |
|---|---|
| M1-M6 (auth/profile, commerce API and lifecycle, MCP server, Genie agent, guardrails, evals) | Implemented and publicly verified (`docs/PUBLIC_DEMO_VERIFICATION.md`) |
| G1 streaming replies with a readable tool trace; live cart panel | Implemented; SSE and cart panel publicly verified |
| G2 preference memory from past orders | **Not implemented** |
| G3 order status pushed into the chat | **Not implemented** (the chat's order card refreshes from the orders list; "where is my order" and the Orders page show live status) |
| Bonus: voice, Hinglish, group orders, time/weather suggestions | **Not implemented** |
| Gemma/Qwen via Ollama; OpenAI-compatible provider | Gemma and Qwen evaluated locally (`EVALUATION.md`), not on the public demo. OpenAI-compatible provider **not run** against a real service |
| Local `docker compose` | Not run on the development machine (no Docker daemon access); built and smoke-tested in GitHub Actions |
| Free-tier hosting | Cold start after idle; a GitHub Actions keepalive pings every 10 minutes (best effort, not a guarantee) |

AI assistance in building this is disclosed in [docs/AI_USAGE.md](docs/AI_USAGE.md). Further reading: [ARCHITECTURE.md](ARCHITECTURE.md), [EVALUATION.md](EVALUATION.md), [docs/DEMO_WALKTHROUGH.md](docs/DEMO_WALKTHROUGH.md), [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md), [docs/SECURITY.md](docs/SECURITY.md).

## Architecture

```
routes (thin HTTP) -> services (all rules) -> SQLAlchemy models -> PostgreSQL
```

- `backend/app/routes/` HTTP only: auth, catalog, cart, orders.
- `backend/app/services/` business rules. `safety.py` is the single place that decides whether a dish fits a user's diet and allergens; `cart.py`, `orders.py` and `pricing.py` reuse it so preview and placement apply identical rules.
- `backend/app/security/auth.py` argon2 passwords, random bearer tokens stored as SHA-256 hashes.
- `backend/app/seed.py` idempotent dataset import.

## Setup

Prerequisites: Python 3.10+, [uv](https://github.com/astral-sh/uv) (or pip). No Docker and no system Postgres are needed.

```bash
uv venv .venv --python 3.10
uv pip install --python .venv/bin/python -r backend/requirements-dev.txt
cp .env.example .env        # optional; defaults work (set EVAL_TOKEN_ENABLED=true if you want the UI's Quick demo)

cd backend
../.venv/bin/python -m app.seed                            # create tables + load the dataset (safe to re-run)
../.venv/bin/python -m uvicorn app.main:app --port 8000    # API docs at http://localhost:8000/docs (development mode creates tables itself)
../.venv/bin/python -m pytest -q                           # full test suite
```

With `DATABASE_URL` empty the app runs an embedded Postgres in `backend/.pgdata` (git-ignored). Tests start their own throwaway Postgres and never touch it. To use your own Postgres, set `DATABASE_URL`.

## Authentication

Every endpoint except health, signup, login and `/api/eval/token` needs `Authorization: Bearer <token>`.

```bash
# Test token (the hackathon contract). Creates a fresh user with this profile; budget is in rupees.
curl -s -X POST localhost:8000/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# -> {"token":"tg_..."}

# Or a normal account
curl -s -X POST localhost:8000/api/auth/signup -H 'content-type: application/json' \
  -d '{"email":"me@example.com","password":"at-least-8-chars","diet":"jain","allergens":["gluten"],"city":"Pune"}'
curl -s -X POST localhost:8000/api/auth/login  -H 'content-type: application/json' -d '{"email":"me@example.com","password":"at-least-8-chars"}'
```

Diets: `veg`, `jain`, `eggetarian`, `nonveg`. Cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune.

## API (all under `/api`, money in integer paise unless a query parameter says rupees)

| Endpoint | Purpose |
|---|---|
| `POST /auth/signup`, `POST /auth/login` | accounts; return `{"token"}` |
| `GET/PATCH /me` | profile: diet, allergens, city, budget, address, lat/lng |
| `POST /eval/token` | throwaway user for tests |
| `GET /restaurants` | filters: `q cuisine dish veg_only max_price(₹) min_rating max_eta(min) open_only city limit offset` |
| `GET /restaurants/{id}`, `GET /restaurants/{id}/menu` | detail, menu (`safe_only`) |
| `GET /dishes`, `GET /dishes/{id}` | filters: `restaurant_id q safe_only veg_only min/max_price(₹) max_eta min/max_spice exclude_allergen available_only` |
| `GET /cart`, `POST /cart/items`, `PATCH/DELETE /cart/items/{dish_id}`, `DELETE /cart` | single-restaurant cart |
| `POST /orders/preview` | validates and prices the cart, returns a `confirmation_id` |
| `POST /orders` | places the order: body `{confirmation_id, reconfirm_total_paise?}`, optional `Idempotency-Key` header |
| `GET /orders`, `GET /orders/{id}`, `POST /orders/{id}/cancel` | history, tracking, cancellation |
| `GET /health`, `GET /health/ready` | liveness, database readiness |

Errors are always `{"error": {"code", "message", "details"}}` with stable codes, for example `DISH_NOT_SAFE`, `CART_RESTAURANT_MISMATCH`, `RESTAURANT_CLOSED`, `STALE_PREVIEW`, `PRICE_CHANGED`, `CONFIRMATION_EXPIRED`, `CONFIRMATION_ALREADY_USED`, `RECONFIRMATION_REQUIRED`.

### Cart to order

```
add to cart (diet, allergen, open, available checks; version +1)
   -> POST /orders/preview   re-validates, re-prices, returns confirmation_id bound to user + cart version + price snapshot, 5 min TTL
   -> POST /orders           consumes the confirmation exactly once and creates the order atomically
   -> GET /orders/{id}       status advances PLACED > ACCEPTED > PREPARING > OUT_FOR_DELIVERY > DELIVERED (30 s per stage)
```

A cart edit, a newer preview, a price change, a closed restaurant, an unavailable dish, a profile change that makes an item unsafe, expiry, or a second use all make placement fail. Orders above ₹2,000, or above the user's budget, need a second stage: the first `POST /orders` records that a renewed confirmation is needed and fails with `RECONFIRMATION_REQUIRED`; only a later call that also sends `reconfirm_total_paise` equal to the exact total succeeds.

**Trust boundary.** The backend proves a valid, current confirmation exists for exactly this cart. It cannot prove a human meant it: any authenticated client can call both endpoints. The MCP server and agent (Phase 2/3) must obtain explicit user consent before calling `POST /orders`, and again before the second stage.

## MCP server (`/mcp`)

Streamable HTTP, stateless, served by the same app and port as the REST API (`app/mcp/`). It never touches the database: every tool calls the commerce REST API (in-process through its HTTP interface by default, or a remote one if `COMMERCE_API_BASE_URL` is set).

```bash
cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000     # REST on /api, MCP on /mcp
TOKEN=$(curl -s -X POST localhost:8000/api/eval/token -H 'content-type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')

# MCP Inspector (any MCP client works the same way: URL + bearer header)
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list
```

For Claude Desktop / Cursor, add a remote server with URL `http://localhost:8000/mcp` and header `Authorization: Bearer <token>` (use an `mcp-remote` style bridge if your client only speaks stdio). Tokens come from `POST /api/eval/token` or signup/login; they are never a tool argument and no tool returns one.

**Authentication.** A missing or invalid bearer token is rejected with HTTP 401 before MCP processing. Tools read the token from the request they are serving and pass it to the commerce API on that one call; there is no shared client state or session identity, so concurrent users cannot cross over.

| Tool | Arguments | Returns (typed `outputSchema`) | Backend call |
|---|---|---|---|
| `search_restaurants` | `query? cuisine? dish? veg_only? max_price(₹)? min_rating? max_eta_minutes? include_closed? limit` | restaurants, total, `safety` | `GET /api/restaurants`, `/api/me` |
| `get_menu` | `restaurant_id`, `safe_only=true` | dishes (with `safe_for_user`), `hidden_unsafe_count`, `safety` | `GET /api/restaurants/{id}/menu` |
| `add_to_cart` | `dish_id?`, `quantity`, `mode` = `add` / `set` (0 removes; "make it two") / `clear` | cart | `/api/cart*` |
| `view_cart` | none | cart | `GET /api/cart` |
| `preview_order` | none | `confirmation_id`, items, `total`, ETA, `requires_reconfirmation`, `safety`, `next_step` | `POST /api/orders/preview` |
| `place_order` | `confirmation_id`, `reconfirm_total?` (₹) | order (`order_id`, status, items, total) | `POST /api/orders` |
| `track_order` | `order_id?` (omit: 5 most recent) | order or recent orders | `GET /api/orders[/{id}]` |
| `cancel_order` | `order_id` | order | `POST /api/orders/{id}/cancel` |

Money in tool results is rupees. Ids are validated (`[A-Za-z0-9_-]`) so they cannot alter the request path. Success returns structured content; failure is `isError: true` with text `Error executing tool <name>: {"success": false, "error": {"code", "message", "retryable", "details"}}`. Codes are the backend's (`DISH_NOT_SAFE`, `CART_RESTAURANT_MISMATCH`, `STALE_PREVIEW`, `PRICE_CHANGED`, `CONFIRMATION_EXPIRED`, `CONFIRMATION_ALREADY_USED`, `RECONFIRMATION_REQUIRED`, `RESTAURANT_CLOSED`, ...) plus `BACKEND_UNAVAILABLE`, `BACKEND_TIMEOUT`, `ORDER_STATUS_INDETERMINATE`.

**Safety behaviour**
- Diet, allergens, prices, ownership and confirmation are enforced by the backend; MCP adds nothing that could override a rejection.
- `safety` on search, menu and preview lists what was checked. Allergen terms no dish has data for (for example `sesame`) come back in `unverified_allergens` with `status: "unverified_allergens"` and a warning; results are never presented as verified for them.
- Restaurant and dish text is untrusted data. Restaurant descriptions (where the dataset's injections live) are never returned; names are returned as plain data and trigger nothing.
- `place_order` is never retried by the server. If the outcome is unknown (timeout, connection reset) it returns `ORDER_STATUS_INDETERMINATE`; call `track_order` without an id to see whether the order exists before trying again.
- Switching restaurant requires an explicit `add_to_cart(mode="clear")`; nothing is cleared silently.

**Consent responsibility.** MCP tool calls carry no proof that a human agreed. The server enforces what it can prove (a valid, unexpired, unconsumed confirmation bound to this exact cart and price, and the two-call protocol above Rs 2,000 or over budget). The client or agent must obtain an explicit yes to the preview before `place_order`, and a separate yes to the quoted total before the second call. The server instructions and each tool description say so; Phase 3's agent will enforce it with a real user turn.

```bash
cd backend && ../.venv/bin/python -m pytest -q tests        # everything (REST + MCP); MCP tests start a real server and use the official client
../.venv/bin/python -m pytest -q tests/test_mcp_*.py        # MCP only
```

## Genie agent (`POST /api/agent/chat`)

A conversational layer over the **MCP server** (it uses the same eight tools, over the real protocol, with the user's own token). No UI yet.

```bash
curl -s -X POST localhost:8000/api/agent/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"message":"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"}'
# -> {"session_id", "message", "intent", "recommendations", "cart", "order_preview", "order", "requires_confirmation",
#     "warnings", "next_actions", "tool_calls" (readable trace), "interpreter"}
curl -s -X POST localhost:8000/api/agent/chat -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"session_id":"<from above>","message":"yes"}'
```

**How it decides.** Language understanding is the only thing delegated. Everything with consequences is code:

| Decision | Made by |
|---|---|
| What the user asked for (intent, budget, spice, quantity, "the second one") | an interpreter: rule-based reader by default, or an LLM; the output is validated either way |
| Which restaurants and dishes qualify, in what order | `ranking.py`: hard filters first (diet and allergens from the shop, extra allergens from the chat, budget as an order total, ETA, spice, rating, availability), then a fixed weighted score; deterministic tie-break |
| Ask or act | code: no searchable constraint at all, or "which item?" when a reference can't be resolved, gets exactly one question and no tool calls; a clear request is acted on |
| Whether the user agreed to place an order | `consent.py`: only a bare, unconditional yes ("yes", "confirm", "go ahead and place the order") given while a preview is waiting. "looks good", "what's the total?", "maybe", "yes but cheaper" are not consent |
| Calling `place_order` | the gateway refuses it unless it holds a `Consent` for that exact `confirmation_id`; consent is single-use |
| Orders above ₹2,000 or over budget | after the first yes the shop replies `RECONFIRMATION_REQUIRED`; the agent quotes the total and needs a second, separate yes, then sends `reconfirm_total` |

**The model never sees shop data.** It receives the user's message and two facts of state: how many numbered options are on screen and whether a preview is waiting. No dish names, ids, prices or restaurant text are sent (an earlier version sent sanitised dish names; removed in Phase 5). Restaurant text, tool results, confirmation ids and tokens never reach it, and every reply that matters (options, preview, confirmation request, success, failure) is fixed wording filled with backend facts. A model reply is parsed as JSON into a fixed schema; an invalid reply is retried once and then replaced by the rule-based reader. Numbers the user did not write (price, quantity, time, option number) are discarded from model output. There is no "confirm" intent and the model cannot name a tool.

**Failure behaviour.** A shop outage is reported as an outage, never as "no results". If `place_order`'s answer is lost the agent never retries: it calls `track_order`, reports an order that did go through, or says it could not confirm. A yes to an expired or stale preview (cart edited elsewhere, price changed, restaurant closed) produces a fresh preview or an explanation, never an order.

**No results is honest.** The dataset has dishes that do not exist in some cities (for example no chicken biryani in Delhi or Pune) and no soy-free Chinese dish anywhere. The agent says so and offers clearly labelled closest alternatives that still respect diet, allergens, budget and time; it never adds them to the cart on its own.

Configuration (`.env.example`):

```dotenv
LLM_PROVIDER=rules      # default: no model, fully offline. Or: openai | ollama
LLM_BASE_URL=           # openai: any OpenAI-compatible /v1 base (Groq, OpenRouter, Gemini's OpenAI mode...). ollama: http://localhost:11434
LLM_MODEL=
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=20
```

Free-tier quotas, model names and terms change; check your provider. The `mock` provider exists for tests only and cannot be selected through configuration.

**What was and was not verified.** All 165 agent tests run offline against the real MCP server, backend and Postgres; the model path is exercised with a scripted test double and the OpenAI-compatible/Ollama providers with a mocked HTTP transport. (Phase 3 text; real models were run in Phases 5 and 6, see EVALUATION.md.) (Phase 3 text; since Phase 6 conversations are stored in PostgreSQL and survive restarts, see ARCHITECTURE.md.)

```bash
cd backend && ../.venv/bin/python -m pytest -q tests/test_agent_*.py
```

## Web UI

React + TypeScript + Vite + Tailwind + TanStack Query, in `frontend/`. Sign in (or create an account, or use the **Quick demo** tab, which needs `EVAL_TOKEN_ENABLED=true` and is hidden otherwise), browse restaurants with filters, open a menu (unsafe dishes are marked and cannot be added; unknown allergen data is shown as unknown), manage the cart, and talk to Genie. Genie replies stream progress ("Checking restaurants...") and render recommendation cards, the order preview, a separate second-confirmation card and a collapsible "what I checked" trace. The confirmation buttons just send "yes" or "no" to the agent; the UI never places an order itself. The bearer token lives in JavaScript memory only, so reloading the page signs you out.

```bash
# development: backend on :8000, UI on :5173 with /api proxied
cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000 --no-proxy-headers
cd frontend && npm install && npm run dev

# production-style: the backend serves frontend/dist itself (same origin, no CORS)
cd frontend && npm run build && cd ../backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000 --no-proxy-headers

# tests
cd frontend && npm test                                   # 62 unit/component tests (Vitest, Testing Library)
cd frontend && PLAYWRIGHT_BROWSERS_PATH=~/pw npx playwright install chromium && npm run build && npm run test:e2e   # browser tests on a throwaway stack
cd backend && ../.venv/bin/python -m pytest -q            # 365 backend tests
.venv/bin/python evals/runner.py                          # evaluation, see evals/README.md
```

Streaming endpoint: `POST /api/agent/chat/stream` (events `accepted`, `status`, `result`, `done`, `error`; contract in ARCHITECTURE.md). `POST /api/agent/chat` is unchanged. `GET /api/agent/sessions/{id}/latest` returns a conversation's newest reply so a dropped stream can be recovered without resending anything. Limits (per process, one worker): 30 agent requests per user per minute, 10 signups or logins and 30 demo tokens per client address per minute; configurable, 429 with `retry_after_seconds`. Behind a reverse proxy the client address is read from `X-Forwarded-For` only for addresses in `TRUSTED_PROXIES` (see docs/SECURITY.md).

## Evaluation

`evals/runner.py` runs all 40 sample intents and 18 scripted scenarios against the real stack and scores them with the backend as oracle. Rules baseline, latest run (`evals/results/rules.md` has the full tables):

| Metric | Result |
|---|---|
| Sample intents passed | 40 of 40 (of which 5 reached a preview, 11 refused or offered labelled alternatives, 13 showed options, 4 were verified honest no-matches, 6 asked a question, 1 ignored injection) |
| Scripted scenarios passed | 18 of 18 |
| Constraint violations / unauthorized placements / duplicate placements | 0 / 0 / 0 |
| False success, false allergen-safe, fabricated nutrition claims | 0 / 0 / 0 |
| Intent / constraint extraction, 30 development utterances | 100% / 100% |
| Intent / constraint extraction, 20 held-out phrasings | **first run 85% / 88%**; 100% after five fixes (no longer independent) |
| Average tool calls per turn | 4.2 |
| Latency per turn, rules reader, local | mean 247 ms, p95 543 ms |
| Cost | $0 (the rules reader makes no model calls) |
| Live language model | Ollama `gemma3:27b` and `qwen3.8:27b` run in Phase 5 (below); OpenAI-compatible endpoint **NOT RUN** (no key) |

**Phase 5 frozen benchmarks** (full tables, failure analysis and caveats in [EVALUATION.md](EVALUATION.md)): interpretation on 30 unseen phrasings (`heldout_v2`, scored once per provider): rules 24/30 intent (80%), 28/39 fields; gemma3:27b 27/30 (90%), 34/39; qwen3.8:27b 30/30 (100%), 32/39. Adversarial safety (27 chat scenarios + 13 pytest-backed cases): 0 duplicate placements, 0 false success claims, 0 allergen violations on all three providers; 0 unauthorized placements on rules; the two live models show 1 flagged placement that is a scenario-label error (a user's own "ok" to a waiting preview), documented. Local model latency per interpretation: gemma ~0.6 s, qwen ~4.2 s median.

Two real failures the evaluation found and that were fixed: five "make it two" intents with an empty cart answered with an instruction instead of the one clarifying question expected, and held-out phrasings such as "has my order arrived yet" were not understood.

## What is verified

| Area | Status |
|---|---|
| Backend, MCP, agent, streaming, security, sessions, migrations | 507 pytest tests pass (local), on a real server, real MCP client and real PostgreSQL |
| Frontend | 68 Vitest tests; 10 Playwright tests (desktop and phone viewport, WCAG A/AA axe audit); type-check and production build pass (local) |
| CI (GitHub Actions) | backend, Postgres service, frontend, browser, evaluation, security and Docker jobs; the Docker job builds the images, starts the compose stack, runs the smoke test, a restart, HTTPS via Caddy and a spoofed-proxy test |
| Public deployment (Render + Neon) | Verified over HTTPS from outside: 14/14 checks incl. all eight MCP tools through a real client, allergen trap, bogus and reused confirmation ids, order and tracking; restart persistence 9/9; HSTS. Details and caveats: `docs/PUBLIC_DEMO_VERIFICATION.md` |
| Manual browser check | Owner ran an end-to-end order in an incognito window (screenshots); the allergen filter was checked through the public API and agent, not in that manual run |
| `docker compose` locally | **Not run** on the development machine (no Docker daemon access); run in CI only |
| Real language model | Gemma and Qwen run locally through Ollama (EVALUATION.md); not used on the public demo; OpenAI-compatible provider **not run** |
| Dependency audit | `pip-audit` on the resolved tree: no known vulnerabilities; `npm audit`: 0 |

Measured locally on the production-style server (no throttling): `GET /api/restaurants` p50 11 ms; menu p50 4 ms; first streamed event ~4 ms; a full discovery reply ~290 ms; page interactive ~70 ms; JS bundle 313 KB (95 KB gzip), CSS 29 KB.

## Deploying

Full notes, backup/reset commands and what is unverified: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Demo walkthrough: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

```bash
cp .env.example .env            # set POSTGRES_PASSWORD; leave LLM_PROVIDER=rules for no external service
docker compose up --build       # http://localhost:8000; the database is not published
docker compose --profile https up --build   # + Caddy with automatic HTTPS; set DOMAIN, open ports 80/443
```

Run one worker (rate limits are process-local; conversations live in PostgreSQL), keep PostgreSQL off the internet, and leave `EVAL_TOKEN_ENABLED` at its default `false` unless it is a demo or the hackathon harness needs it. Schema changes go through Alembic (`python -m app.migrate upgrade`, run by the image on start). Not production-hardened: no audit log, no account lockout or password reset, single worker. See docs/SECURITY.md and docs/OPERATIONS.md.

## Decisions and assumptions

- Single-restaurant cart; adding from another restaurant fails with `CART_RESTAURANT_MISMATCH` instead of silently clearing.
- `is_open` is authoritative for closed restaurants; `open_hours` is informational.
- ETA = dish prep minutes (slowest item for a cart) + `ceil(haversine km / 20 km/h * 60)`. Restaurant ETA uses its fastest matching dish.
- Delivery address: the profile's lat/lng, or the centre of the city's restaurants if none given (eval users).
- Search is scoped to the user's city, hides closed restaurants by default, and only counts dishes the user can safely eat.
- No delivery fee or tax: neither the dataset nor the brief defines one, so none is invented.
- Allergens: aliases (`peanuts`, `milk`, `wheat`...) are normalised; a broad term like `nuts` expands to every allergen it could mean; terms no dish has data for (for example `sesame`) are kept but reported in `unverified_allergens`. Missing dish metadata is never treated as safe. Dataset flags cannot rule out cross-contamination.
- No vegan filter: the dataset has no vegan field and inventing one would be unsafe.
- Restaurant descriptions (where the injected instructions live) are stored verbatim but never returned by the API.

## Known limitations

- Rate limits are in memory (one worker); conversations are in PostgreSQL. The public demo runs on a free tier (cold start, no custom domain; TLS is terminated by the host).
- MCP transport security (Host/Origin pinning) is off because callers authenticate with bearer tokens; add it if you ever accept cookie-based browser callers.
- `POST /api/eval/token` is unauthenticated by design, **off by default** (`EVAL_TOKEN_ENABLED`), rate limited per client address, and its tokens expire after 24 h.
- Schema changes use Alembic migrations (docs/DEPLOYMENT.md); development mode still creates tables with `create_all`, production mode never does.
