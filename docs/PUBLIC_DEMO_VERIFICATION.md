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

## Persistence across a restart: NOT YET VERIFIED
An earlier version of this file claimed persistence across a redeploy. That was wrong: Render's dashboard showed the live deploy was still `909e5db` (no deploy had happened for the later documentation-only pushes), so that check ran against a service that had not restarted. It only shows that data written earlier was readable later. A real restart check (`deploy/smoke.py --after-restart` after a manual redeploy) is pending.
