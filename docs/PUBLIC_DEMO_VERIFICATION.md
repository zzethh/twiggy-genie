# Public demo verification

URL: https://twiggy-genie-wdco.onrender.com
Run: 2026-12-26 14:30 UTC by `deploy/verify_public.py` from an external machine (fresh HTTP clients, no cookies, no tunnel).

Result: **FAILURES - see below** (13/14)

| Check | Result | Detail |
|---|---|---|
| deploy/smoke.py (frontend, auth, API, agent, SSE, MCP, order, persistence of state) | FAIL | 25/26 checks passed; FAILED: HSTS over HTTPS |
| POST /api/eval/token with the brief's profile returns {token} | PASS |  |
| MCP (real client over HTTPS): exactly the eight tools | PASS |  |
| MCP tools have typed input and output schemas | PASS |  |
| MCP search_restaurants respects the profile (veg, peanut allergy) | PASS |  |
| MCP allergen/diet trap: an unsafe dish cannot be added | PASS |  |
| MCP add_to_cart | PASS |  |
| MCP view_cart | PASS |  |
| MCP place_order refuses an unknown confirmation id | PASS |  |
| MCP preview_order returns a confirmation id | PASS |  |
| MCP place_order with the real id places the order | PASS |  |
| MCP the same confirmation id cannot be used twice | PASS |  |
| MCP track_order | PASS |  |
| readiness (database reachable, schema current) | PASS |  |

Note on the one failure: HSTS is not sent by the public deployment. TLS is terminated by Render's edge, which does not add `Strict-Transport-Security`; the Caddy compose profile does (verified in CI). It is a hardening header, not a functional defect, and is accepted for the demo.

Manual checks (browser, incognito) are recorded in docs/SUBMISSION_CHECKLIST.md once done.

## Persistence across a redeploy
After pushing `cf58011` (Render autoDeploy rebuilds and restarts the service), `deploy/smoke.py --after-restart` was run against the public URL: the order and token created in the first run were still readable (`order survived the restart`, `order readable after restart` pass; only HSTS failed, see above). Caveat: I could not see Render's dashboard, so that the redeploy had finished before the check is inferred from the timing (about 6.5 minutes after the push), not confirmed. The data lives in Neon, not in the service.
