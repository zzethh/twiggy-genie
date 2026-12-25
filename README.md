# Twiggy Genie

Order food from any AI assistant, over MCP. A commerce API, a remote MCP server and the Genie web agent.

**Status: the commerce backend (Phase 1) and the MCP server (Phase 2) are built and tested. The Genie agent, web UI, evals and deployment are not built yet.** See `docs/PROJECT_STATE.md` for exact status.

## Phase 1 architecture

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
cp .env.example .env        # optional; defaults work

cd backend
../.venv/bin/python -m app.seed                            # create tables + load the dataset (safe to re-run)
../.venv/bin/python -m uvicorn app.main:app --port 8000    # API docs at http://localhost:8000/docs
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

- Not built yet: agent, UI, evals, deployment, ARCHITECTURE.md.
- MCP transport security (Host/Origin pinning) is off because callers authenticate with bearer tokens; add it if you ever accept cookie-based browser callers.
- `POST /api/eval/token` is unauthenticated by design and can be switched off with `EVAL_TOKEN_ENABLED=false`; there is no rate limiting.
- No schema migrations: tables come from `create_all`, so a model change needs a fresh database.
