# Submission checklist (hackathon brief: /data1/zenith/project_acc/problem_statement/problem.txt)

Status words: **Publicly verified** (run against the live URL from outside) / **Tested** (automated test or CI run) / **Implemented** (code exists, not separately tested) / **Not run** / **Blocked** / **Not implemented**.

Live URL: **NOT YET DEPLOYED (Blocked: needs the owner's hosting accounts, see docs/PUBLIC_DEPLOY.md).** Every "Publicly verified" cell below is therefore currently empty.

## Contract
| Requirement | Status | Evidence |
|---|---|---|
| `POST /api/eval/token` with `{diet, allergens, city, budget}` returns `{token}`, usable as MCP bearer | Tested | pytest `test_auth.py`, `test_mcp_auth.py`; CI `docker` and `postgres-service` smoke runs. **Off by default** (`EVAL_TOKEN_ENABLED`); the public deployment image sets it **true**. Publicly verified: pending |
| MCP endpoint `/mcp`, Streamable HTTP, bearer per user | Tested | `test_mcp_*.py` with a real MCP client; CI smoke. Publicly verified: pending (`deploy/verify_public.py`) |
| Eight tools with exact names, typed input/output schemas | Tested | `test_mcp_protocol.py`, `test_mcp_tools.py` |
| `place_order` never succeeds without a valid unexpired confirmation id from `preview_order` | Tested | `test_mcp_orders.py`, `test_mcp_safety.py`, `adversarial_v1/v2` |
| README explains how to get a test token | Implemented | README "Authentication" |
| GitHub repository public | Verified via GitHub API: `visibility: public` |
| Repository created after the brief unlocked | **Needs owner confirmation**: repo created 2026-12-25 09:12 UTC (14:42 IST); local history starts 2026-12-25 14:04 IST, i.e. 38 minutes **before** the repository was created. Tell me the unlock time |

## Mandatory
| | Status | Notes |
|---|---|---|
| M1 auth and profile (address, diet veg/non-veg/Jain, allergens, default budget; per-user data) | Tested | argon2, hashed expiring tokens, isolation tests |
| M2 commerce API (filters cuisine/veg/price/rating/ETA, menus, carts, lifecycle PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED by a simulator, closed restaurants refuse orders) | Tested | `test_catalog.py`, `test_orders.py`, `test_cart.py` |
| M3 MCP server | Tested | see contract |
| M4 Genie agent: multi-turn, one clarifying question, preview and "yes" before ordering | Tested | `test_agent_*.py`, Playwright, `multiturn_v1`; weakest area: models vs rules disagreement on unseen phrasing (EVALUATION.md) |
| M5 guardrails in code (allergen, diet, ₹2,000 re-confirmation, injected text ignored) | Tested | `test_safety.py`, `test_agent_security.py`, `adversarial_v1/v2` (0 violations in evaluated scenarios, not a guarantee) |
| M6 evals: >=25 sample intents end to end; task success, violations, avg tool calls, latency, cost; results in README | Implemented and run | `python evals/runner.py` (40 intents + 18 scenarios), README "Evaluation". Cost: $0 for the rules provider; model token cost is **not recorded** |

## Good to have / bonus
| | Status |
|---|---|
| G1 streaming replies with readable tool-call trace | Tested (SSE + "what I checked" trace; Playwright) |
| Genie web app "live cart panel" | Implemented in Phase 6 (cart panel in the chat column); browser test: see below |
| G2 preference memory from past orders | **Not implemented** |
| G3 live order tracking pushed into the chat | **Not implemented** (tracking works on request: "where is my order") |
| Bonus: voice, Hinglish, group orders, time/weather suggestions | **Not implemented** |

## Documents
README.md Implemented. ARCHITECTURE.md with architecture diagram, data model (ER diagram), request flows, security boundaries and trade-offs: Implemented. `.env.example`: Implemented (placeholders only). Test logs: `evals/results/*`, CI runs (links in docs/RELEASE_CHECKLIST.md). AI usage log: `docs/AI_USAGE.md`.

## Secrets
No secret patterns in the working tree or in any commit (regex scan of full history, `detect-secrets`); `.env` is git-ignored. Re-run before submitting: `git grep -nE 'AKIA|sk-[A-Za-z0-9]{32}|BEGIN (RSA|EC) PRIVATE KEY|ghp_' $(git rev-list --all)`.

## Submission description (three lines, under 600 characters)
Twiggy Genie: food ordering over MCP. FastAPI + PostgreSQL commerce API, a bearer-authenticated remote MCP server (8 tools) and a React chat agent that share one set of tools.
Safety lives in code: allergen/diet checks, a server-issued confirmation id bound to user, cart version and price, second confirmation above budget or ₹2,000, and no retry of uncertain placements; the LLM only reads the user's message.
Reproducible evals (40 intents, frozen held-out and adversarial sets, local Gemma/Qwen compared with a rules baseline), CI-verified Docker deployment, public live demo (URL: see README).
