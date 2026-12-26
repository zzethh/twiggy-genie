# Public demo verification

URL: https://twiggy-genie-wdco.onrender.com
Run: 2026-12-26 15:14 UTC by `deploy/verify_public.py` from an external machine (fresh HTTP clients, no cookies, no tunnel).

Result: **ALL CHECKS PASSED** (14/14)

| Check | Result | Detail |
|---|---|---|
| deploy/smoke.py (frontend, auth, API, agent, SSE, MCP, order, persistence of state) | PASS |  |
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

Manual checks (browser, incognito) are recorded in docs/SUBMISSION_CHECKLIST.md once done.

## Deployed commit
`f1626ab`, deployed by a manual deploy from the Render dashboard (event "Manually deployed by you via Dashboard", 2026-12-26 20:40 IST; seen in a screenshot supplied by the owner). Earlier live commit was `909e5db`. Documentation-only commits after `f1626ab` do not change the running code.

## Persistence across a restart (automated)
`deploy/smoke.py` was run against the public URL before that deploy (order and token created, saved locally) and again with `--after-restart` after the new build went live (detected by the new HSTS header appearing): `9/9 checks passed`, including `order survived the restart` and `order readable after restart`. Data is in Neon, not in the service. Not tested: a Neon scale-to-zero resume (it resumes on first query), and behaviour after Render's idle spin-down (the keepalive workflow pings every 10 minutes; not yet observed running).

## Manual verification (owner, incognito browser, 2026-12-26)
From screenshots supplied by the owner of the live site: browse restaurants in Bengaluru, restaurant menu, add to cart, live cart panel next to the chat, "checkout" produced a review card with explicit "Yes, place this order", "yes" placed ORD-33EE45C9 and emptied the cart, "where is my order" returned the status, the Orders page showed progress bars and a Cancel button, and an earlier order (ORD-CD201D8B) had advanced to Delivered.
The owner confirmed the manual test profile had no allergen filter set, so Peanut Chikki appearing in a menu is expected there; the allergen filter is covered only by the automated MCP peanut-allergy trap above, not by the manual run. Not confirmed by this manual run: the SSE stream (covered by the automated smoke test), voice and Hinglish (not implemented).
Minor observation: the order card already shown in the chat keeps its old "Order placed" label after the status moves on; the live status is correct on the Orders page and when asked.

## Allergen behaviour with a peanut-allergic profile (public API and agent, 2026-12-26)
Run from this repository's tooling against the public URL with a throwaway token `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}` (a script, not a browser):
- Restaurant list: 18 restaurants, all with at least one dish the profile can eat.
- Menus of those 18 restaurants: 450 dishes, 79 contain peanut; all 79 come back with `safe_for_user: false` and violation `ALLERGEN_PRESENT`; none has unknown allergen data (`allergens: null`) in this dataset slice. The UI shows such a dish as "Not suitable for you: Contains peanut." with the Add button disabled (unit-tested in `cards.test.tsx`).
- `POST /api/cart/items` with a peanut dish: refused, HTTP 409 `DISH_NOT_SAFE`.
- Dish search for "peanut": no results returned.
- Agent: `Find vegetarian meals under ₹300` returned 5 options, none containing peanut; `order peanut chikki` returned "I couldn't find anything that is safe for you", with no cart change and no preview.
- Brief requirement (M5): "never adds a dish with the user's allergen". Displaying a flagged dish is a design choice (menu transparency); adding, previewing and ordering one is refused. No defect found; nothing was changed.
- Unknown allergen data: enforced as `ALLERGEN_UNKNOWN` by the backend safety service (`tests/test_safety.py`), and unknown terms are returned as `unverified_allergens` through API, MCP and UI; not re-exercised in the browser.
This is not a manual browser verification of the allergen flow.

## Keepalive workflow
Configured: cron every 10 minutes plus `workflow_dispatch`, pings `/health/ready` of the public URL, up to 6 tries 20 s apart, fails with an error annotation if unhealthy, no secrets. Manually executed once (run 51967131229, 2026-12-26 15:19 UTC): success. Scheduled executions: none observed yet at the time of writing (GitHub may delay or skip scheduled runs on new workflows). Free-tier behaviour after idle is not guaranteed by the workflow; a cold start of about a minute can still occur.

## Incident: failed deploy of `548b086` (2026-12-26, evening IST)
The owner's manual Render deploy of `548b086` failed: migrations completed ("schema at 0003"), then no port opened and Render timed out after about 18 minutes ("Timed out after waiting for internal health check ... :7860/health/ready").
Diagnosis (from the Render logs the owner screenshotted and from probing Neon):
- The start command ran the full idempotent seed before starting the server. That is about 3,100 `merge` round trips (one SELECT each) from Render to Neon over the internet, which can take minutes and had not finished when Render stopped waiting.
- Independently, the already-running instance (`f1626ab`) later answered `/health/live` but hung on `/health/ready`: Neon's free compute had suspended when idle, and pooled connections went stale with no timeout. Waking Neon from another client made it answer in about 1 s again. The 10-minute keepalive would have prevented the suspend, but no scheduled run had fired yet.
Fix (commit on `main`, not yet deployed or publicly verified when this was written): `python -m app.seed --if-missing` (two COUNT queries instead of the merges; 5.5 s against Neon, measured) in both Dockerfiles; and for `DATABASE_URL` engines a 15 s connect timeout, TCP keepalives, and pool recycling after 240 s. Tests: `tests/test_seed.py` (2 new), full backend suite 509 passed.
Rollback target remains `f1626ab` (the live deploy before the failed attempt) / tag `v1.0.0-rc2`.
