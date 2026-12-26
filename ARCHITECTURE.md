# Architecture

Twiggy Genie is a modular monolith: one FastAPI process serves the REST commerce API, the MCP server, the Genie agent and the built web UI, backed by PostgreSQL. This document describes what is implemented, why, and what is not.

## System overview

```mermaid
flowchart LR
  B[Browser: React SPA] -->|REST + SSE, Bearer token| API
  X[External MCP client<br/>Claude Desktop, Cursor, Inspector] -->|Streamable HTTP /mcp, Bearer token| MCP
  subgraph App[One FastAPI process]
    API[REST routes /api] --> SVC[Services: safety, pricing, cart, orders]
    AG[Agent: /api/agent/chat, /chat/stream] --> GW[MCP gateway]
    GW -->|MCP protocol, in-process or socket| MCP[MCP server /mcp: 8 tools]
    MCP -->|HTTP client, per-request token| API
    SVC --> DB[(PostgreSQL)]
  end
  API -.-> AG
```

The agent never touches commerce data directly. It uses the same eight MCP tools as any external assistant, with the user's own bearer token, and the MCP server in turn reaches commerce data only through the REST API. The MCP package imports no service or model code. This keeps one enforcement point for every rule, whoever the client is.

## Components

| Component | Where | Responsibility |
|---|---|---|
| Frontend | `frontend/` | Rendering and interaction state only. Never computes totals, never authorizes an order. Talks to `/api`. |
| Authentication | `backend/app/security/auth.py` | argon2 passwords; opaque random bearer tokens stored as SHA-256 hashes. The same token works on REST, `/mcp` and the agent. `POST /api/eval/token` creates throwaway users for automated tests. |
| Commerce services | `backend/app/services/` | `safety.py` is the single place that decides diet and allergen suitability; `cart.py`, `orders.py`, `pricing.py` re-use it at add, preview and placement. Prices are integer paise. |
| MCP server | `backend/app/mcp/` | Eight tools with typed output schemas, an HTTP-level bearer gate, per-request token forwarding, stateless transport. |
| Agent | `backend/app/agent/` | Interpretation, ranking, consent, conversation state, MCP access. Details below. |
| Model provider | `agent/providers.py` | Optional. OpenAI-compatible endpoints and Ollama share one adapter; the default is **no model** (`LLM_PROVIDER=rules`). |
| Rules reader | `agent/interpret.py` | Keyword/regex reader for the dataset's vocabulary. The default interpreter and the fallback when a model fails. |
| Session memory | `agent/state.py` | In-memory sessions: constraints, numbered options, pending preview, last reply. Keyed by user id, 30-minute expiry, bounded history. |
| Ranking | `agent/ranking.py` | Hard filters first, then a fixed weighted score with deterministic tie-breaks. |
| Consent | `agent/consent.py` | Decides from the user's own words whether a message is an explicit yes. |
| MCP gateway | `agent/gateway.py` | Allowlist of eight tools, effect classes, consent precondition for `place_order`, one worker task per turn. |
| Streaming | `agent/stream.py` | SSE for one agent turn. |
| Rate limiting | `ratelimit.py` | Sliding window, process-local. |
| Database | PostgreSQL via SQLAlchemy | Catalogue, users, tokens, carts, confirmations, orders. Embedded Postgres (`pgserver`) for development and tests. |

## The agent in one picture

```mermaid
flowchart TD
  M[User message] --> P{Preview waiting?}
  P -->|yes| C{explicit yes / decline?}
  C -->|yes| PL[place_order with Consent]
  C -->|decline| CL[clear pending]
  C -->|neither| I
  P -->|no| I[Interpret: model or rules reader<br/>output validated against a fixed schema]
  I --> H[Deterministic handler by intent]
  H --> T[MCP tools via allowlisted gateway]
  T --> R[Filter + rank real menu data]
  R --> W[Fixed wording filled with backend facts]
  PL --> W
```

The interpreter turns language into a schema (`Interpretation`): intent, budget, time, spice, cuisine, quantity, "the second one". Everything after that is code. There is no `confirm` intent and the model cannot name a tool.

## Request flows

### 1. Dish discovery
`search_restaurants` (the shop already applies the user's diet and allergens and the dish, price, time and rating filters) → `get_menu` for the top restaurants in parallel (4 at a time, up to 8) → `ranking.build_options` applies hard filters (extra allergens from the chat, spice, total budget = unit price × quantity, delivery time, availability) → numbered options are stored in the session → a fixed-format list is returned. If nothing fits, the loosening ladder (drop leading dish words, then dish, restaurant and cuisine; never diet, allergens, budget or time) produces clearly labelled alternatives. Alternatives are never added to the cart.

### 2. Multi-turn refinement
Constraints persist in the session. A new request (`fresh`) replaces the search constraints but keeps what the user said about themselves (vegetarian, allergens). "Show cheaper options" lowers the budget below the top option's price; "only vegetarian now" adds a constraint.

### 3. Cart mutation
"Add the second one" resolves against the stored option list, never a fresh model guess. `add_to_cart` modes `add`, `set` (0 removes) and `clear` cover adding, "make it two", removing and switching restaurant. A dish from another restaurant is rejected, not swapped in. Every mutation is followed by a new preview.

### 4. Order preview
`preview_order` validates the cart, re-prices it and issues a confirmation id bound to the user, cart version and price snapshot (5-minute expiry; any cart edit or newer preview invalidates it). The agent stores a `Pending` record and returns the preview with `pending_confirmation` so the UI does not infer state from prose.

### 5. First confirmation
Only a bare, unconditional yes counts ("yes", "confirm", "go ahead and place the order"). "Looks good", "what's the total?", "maybe", "yes but cheaper" are not consent and leave the preview waiting. The gateway refuses `place_order` unless it holds a `Consent` for that exact confirmation id.

### 6. Second confirmation
Orders above ₹2,000 or above the user's budget: the first yes makes the shop reply `RECONFIRMATION_REQUIRED`. The agent quotes the exact total and waits for a separate yes, then sends `reconfirm_total`. The UI shows this as its own card. A client that sends the total on the first call is still refused.

### 7. Order placement
`place_order` consumes the confirmation row under a lock and creates the order in one transaction; a unique constraint on `orders.confirmation_id` backs this up. Placement is never retried by any layer.

### 8. Timeout reconciliation
If the answer to `place_order` is lost (timeout, disconnect), the MCP layer returns `ORDER_STATUS_INDETERMINATE`. The agent then reads recent orders with `track_order`: an order created after the attempt is reported as placed; otherwise it says it could not confirm and does not retry.

### 9. Streaming disconnect
`POST /api/agent/chat/stream` runs the turn as its own task. If the browser disconnects, the task is **not** cancelled: a placement that began must finish and be recorded. The turn's reply is kept in the session; the browser recovers it with `GET /api/agent/sessions/{id}/latest`, matching on the request id, and never resends the message.

```
event: accepted   {"v":1,"request_id","session_id"}
event: status     {"request_id","tool","message":"Checking restaurants..."}   one per kind of tool actually called
event: result     {"request_id","response":{...same as /chat...}}
event: done       {"request_id"}
event: error      {"request_id","code","message"}          instead of result; STREAM_TIMEOUT after 90 s
: heartbeat                                              every 10 s while waiting
```

Status events are emitted when a tool call really starts. This is progress streaming, not model-token streaming: the replies are fixed-format text, so there are no tokens to stream. Order success appears only in the final `result`.

## Security boundaries

- **The model never sees shop data.** It receives the user's message and two facts of state: how many numbered options are on screen and whether a preview is waiting. No dish names, ids, prices or restaurant text are sent (an earlier version sent sanitised dish names; removed in Phase 5). Restaurant text, tool results, confirmation ids and tokens never reach it, so text hidden in restaurant data cannot instruct it. Restaurant descriptions (where the dataset's injections live) are not returned by the API at all.
- **Consent is code.** A model cannot grant it: there is no confirm intent, and the check is on the user's raw message. The frontend's "Yes" button sends the plain message `yes` through the same path, so a click is not a shortcut around the agent.
- **MCP is the agent's only operation boundary.** Allowlist of eight tools classified read, mutate, preview or transact. A frontend never speaks MCP.
- **Fixed wording for what matters.** Options, previews, confirmation requests, success and failure text are templates filled with backend values, so no reply can claim an order was placed, or an allergen absent, that the backend did not report.
- **The frontend is not authoritative.** It displays backend values and disables buttons for convenience; duplicate prevention is the backend's confirmation row lock and unique constraint. The bearer token lives in JavaScript memory only (no storage, never in a URL), at the cost of re-login on reload.
- **No automatic retry of placement**, at any layer, because a retry after an unknown outcome could order twice.
- **Rate limits and CORS.** Per-user agent limit (429 with `retry_after_seconds`), per-IP limit on signup and login, no limit on the test-token endpoint. CORS lists explicit origins, no credentials. `X-Forwarded-For` is not trusted by the app; run uvicorn with `--no-proxy-headers` unless a trusted proxy sets it.

## Deployment assumptions

- **One worker.** Sessions, rate limits and background turns are process-local. Several workers would give each its own sessions and limits, and a streamed reply could not be recovered from another worker. Restarting loses conversations (never orders).
- **PostgreSQL** is the source of truth. Since Phase 6 the schema is managed by Alembic migrations (development mode still uses `create_all`; production mode never does).
- **Provider configuration** is environment only (`LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`). With the default `rules`, no external service is needed.
- **Same origin.** The backend serves the built UI, so there is no CORS and SSE needs no special proxy; a reverse proxy must still not buffer `/api/agent/chat/stream` (`deploy/Caddyfile` shows how).
- **Public deployment** additionally needs HTTPS, a database that is not exposed, secrets outside git, `EVAL_TOKEN_ENABLED` considered (it mints users for anyone who asks), and shared storage and limits if more than one worker is ever wanted.

## Dataset limitations

- No nutrition fields (calories, protein): requests for them are declined in fixed words and nothing is estimated.
- No vegan field: the agent says so and offers "vegetarian, no dairy, no egg", the animal-derived allergens the data has.
- Dishes are not evenly spread across cities (chicken and paneer biryani exist only in Hyderabad, Chennai and Mumbai) and every Chinese dish contains soy, so some sample intents can only end in an honest "not available".
- Allergen data covers seven allergens. Other terms (sesame) are kept on the profile and reported as unverified; dishes are never described as safe for them. Flags cannot rule out cross-contamination.
- The dataset is synthetic and seeded: names repeat within a restaurant with different prices, restaurants carry deliberately injected descriptions, `is_open` is the only opening rule honoured.
- Money: no delivery fee or tax exists in the data, so none is charged.

## Data model
```mermaid
erDiagram
  USERS ||--o{ AUTH_TOKENS : "has (hashed, expiring)"
  USERS ||--o| CARTS : "owns one"
  USERS ||--o{ ORDERS : places
  USERS ||--o{ CONFIRMATIONS : "is issued"
  USERS ||--o{ AGENT_SESSIONS : "converses in"
  RESTAURANTS ||--o{ DISHES : serves
  CARTS ||--o{ CART_ITEMS : contains
  DISHES ||--o{ CART_ITEMS : "referenced by"
  CARTS ||--o{ CONFIRMATIONS : "previewed as"
  ORDERS ||--o{ ORDER_ITEMS : contains
  ORDERS ||--o| CONFIRMATIONS : "created from (unique)"
  RESTAURANTS ||--o{ ORDERS : "fulfils"
```
Key columns: `users` (email, argon2 hash, diet, `allergens`, `unverified_allergens`, default budget in paise, city, address, lat/lng); `auth_tokens` (SHA-256 hash only, `expires_at`); `dishes` (veg type, Jain flag, spice 0-5, `allergens` list, price in paise, prep minutes, rating, `is_available`); `restaurants` (city, cuisine, rating, `is_open`, lat/lng; the free-text description is stored but never returned); `carts.version` (bumped by every edit, so previews go stale); `confirmations` (user, cart version, price snapshot, total, expiry, `consumed_at`, second-stage flag); `orders` (status PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED, `confirmation_id` UNIQUE, idempotency key); `agent_sessions` (JSON state, lease, expiry). Money is integer paise everywhere in the database.

## Trade-offs and limits

- A rules reader plus optional model, rather than a tool-calling model loop: far less capable on free-form language, but the model cannot be talked into side effects, and the system works and is testable offline. The live-model path has not been measured (no provider was available).
- In-memory sessions and limits: simple and correct for one process; not for a scaled-out deployment.
- Token in memory: safer against XSS theft, worse for convenience.
- Not production-ready: no migrations, no audit log, no per-IP limit on the agent for unauthenticated traffic (the agent needs a token), no observability beyond logs, no container image has been built or run.


## Phase 5 additions

- **Model output path.** `Interpreter.interpret` sends the message plus `{option_count, waiting_for_yes}` to the provider (temperature 0, JSON mode), parses at most 8,000 characters, extracts the first JSON object, validates it against `Interpretation` (unknown fields dropped, `confirm` is not an intent, bounded values, a short list of strings accepted for text fields), drops numbers the user did not write, and drops `option_index` unless the message points at an option. Two attempts at most (read-only, so retries are safe); then the rules reader answers and the reader name is recorded as `<provider>->rules`. Evaluation uses `fallback=False` so a model failure cannot be hidden. Provider errors and invalid outputs are counted in `Interpreter.stats`.
- **Deterministic guard.** Nutrition and vegan requests are recognised by the rules reader whatever the model says, so missing data is admitted in code.
- **Replaceability is structural.** `consent.py`, `gateway.py`, `orchestrator.py`, `ranking.py`, `render.py` and `state.py` do not import the provider module or settings (checked by `test_safety_layers_do_not_depend_on_the_language_provider`); only `agent/service.py` wires a provider in. Swapping rules, Ollama or an OpenAI-compatible endpoint changes the reading of a sentence and nothing that enforces consent, tool access, prices, allergens or wording.
- **Deployment topology.** Caddy (optional profile) -> app (API, `/mcp`, UI, agent; one worker) -> Postgres (no published port). Details, behaviour and unverified items: `docs/DEPLOYMENT.md`. Evaluation evidence and its limits: `EVALUATION.md`.
- **Session and rate-limit limits** are unchanged: process-local memory, single worker.

## Phase 6 additions

- **Persistent conversations.** `agent_sessions` (PostgreSQL): `id`, `user_id` (FK, cascade), `state` (constraints, numbered options, selected dish, the waiting preview incl. its confirmation id, last order id, at most 12 turns of 500 characters), `last_response`, `version`, a lease (`lease_id`, `lease_until`), `expires_at`. `PgSessionStore` has the same interface as the in-memory store (kept for unit tests): `open`, `peek`, and `turn(session)`. A turn takes the lease with one atomic `UPDATE ... WHERE lease_until IS NULL OR lease_until < now()`, re-reads the state under the lease, and writes back with `WHERE lease_id = :mine`, so two instances can never run one conversation at once and a stale writer cannot overwrite newer state. The loser waits (default 25 s) then gets `SESSION_BUSY`. A crashed holder is overtaken after the lease (180 s). The bearer token is never stored; it is re-read from each request. Consent is still derived per message from the user's words; what persists is the *waiting preview*, whose confirmation id is validated by the backend (user, cart version, price, expiry, single use) exactly as before, so recovering a session can never place an order by itself. Unknown placement outcomes are reconciled through `track_order` and never retried; state is saved in `finally`, so the cleared `pending` survives a crash.
- **Migrations.** Alembic (`backend/migrations`): `0001` Phase 5 baseline, `0002` sessions, `0003` token expiry. `python -m app.migrate` stamps an unversioned Phase 5 database and upgrades it. `APP_ENV=production` never auto-creates tables and refuses to start (and reports not-ready) on a schema that is not at head.
- **Interpretation pipeline** (`Interpreter.read`): provider (JSON mode) -> bounded parse -> schema (`Interpretation`) -> number grounding (spoken numbers included) -> option-reference check -> **deterministic evidence validation** (`agent/validate.py`: every constraint must be supported by the user's words; cuisines normalised; city names are not restaurants; allergen exclusions the user clearly stated are added; clearing a filter needs an explicit request and can never name allergens or the diet) -> unsupported-data guard. Three tiers are kept apart for evaluation: `raw`, `validated`, `production` (validated, or the rules reader when the model gave nothing usable). **Fallback policy:** the rules reader may answer only when the model produced no usable output after bounded retries (read-only, so safe); this is counted, named in `interpreter` as `<provider>->rules`, logged as `llm_fallback`, and shown to the user as a warning. If the rules reader cannot read the message either, the agent asks a question. Consent, tool access, ranking and wording never depend on which reader answered.
- **Constraint removal.** `Interpretation.clear` can drop `query, cuisine, restaurant, max_price, min_rating, max_eta, spice`; there is deliberately no way to name allergen exclusions or the diet, and the validator discards a `clear` the user did not ask for.
- **Auth and edge.** Tokens expire; the demo endpoint is off by default, rate limited and expiring; `TRUSTED_PROXIES` decides whose `X-Forwarded-For` counts; security headers and a CSP on every response; production fails closed. See `docs/SECURITY.md`.
- **Observability.** `app/observability.py`: pure-ASGI middleware (no response buffering) for request ids, headers and one redacted `http_request` event per request (route template, status, ms); `event=` lines for LLM calls, fallback, session lease problems and readiness; a redacting log filter; JSON logs in production. Liveness (`/health/live`) is separate from readiness (`/health/ready`). See `docs/OPERATIONS.md`.
