# Public demo verification

URL: https://twiggy-genie-wdco.onrender.com
Run: 2026-12-26 19:31 UTC by `deploy/verify_public.py` from an external machine (fresh HTTP clients, no cookies, no tunnel).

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
Observation at that time: the order card already shown in the chat kept its old "Order placed" label after the status moved on. Fixed in `7f70ae3` and verified on the public site (see "Deployment of `fd98994`").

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
Configured: cron every 10 minutes plus `workflow_dispatch`, pings `/health/ready` of the public URL, up to 6 tries 20 s apart, fails with an error annotation if unhealthy, no secrets. Manually executed once (run 51967131229, 2026-12-26 15:19 UTC): success. Scheduled executions: one observed, success (2026-12-26 18:52 UTC), but it ran far less often than every 10 minutes (GitHub throttles scheduled runs), so it is best effort; earlier none had been observed (GitHub may delay or skip scheduled runs on new workflows). Free-tier behaviour after idle is not guaranteed by the workflow; a cold start of about a minute can still occur.

## Incident: failed deploy of `548b086` (2026-12-26, evening IST)
The owner's manual Render deploy of `548b086` failed: migrations completed ("schema at 0003"), then no port opened and Render timed out after about 18 minutes ("Timed out after waiting for internal health check ... :7860/health/ready").
Diagnosis (from the Render logs the owner screenshotted and from probing Neon):
- The start command ran the full idempotent seed before starting the server. That is about 3,100 `merge` round trips (one SELECT each) from Render to Neon over the internet, which can take minutes and had not finished when Render stopped waiting.
- Independently, the already-running instance (`f1626ab`) later answered `/health/live` but hung on `/health/ready`: Neon's free compute had suspended when idle, and pooled connections went stale with no timeout. Waking Neon from another client made it answer in about 1 s again. The 10-minute keepalive would have prevented the suspend, but no scheduled run had fired yet.
Fix (commit `fd98994` on `main`; CI run 51974192406 success; deployed and verified, see the next section): `python -m app.seed --if-missing` (two COUNT queries instead of the merges; 5.5 s against Neon, measured) in both Dockerfiles; and for `DATABASE_URL` engines a 15 s connect timeout, TCP keepalives, and pool recycling after 240 s. Tests: `tests/test_seed.py` (2 new), full backend suite 509 passed.
Rollback target remains `f1626ab` (the live deploy before the failed attempt) / tag `v1.0.0-rc2`.

## Deployment of `fd98994` (2026-12-27)
Render dashboard screenshot supplied by the owner: "Deploy succeeded | Live", source `fd98994`, "Manually deployed by you via Dashboard", 2026-12-26 10:02 PM IST (GMT+5:30), duration 49.9 s; its logs show `/health/ready` returning 200 in about 430 ms every 5 s. Evidence from the public URL afterwards:
- `/health/live` 200, `/health/ready` 200 (about 0.8 s), `Strict-Transport-Security: max-age=31536000` present.
- The served frontend bundle is `index-B8IoK6y8.js`, identical to the bundle built locally from `fd98994`, so the UI changes (order-card refresh, cold-start notice) are live.
- `deploy/verify_public.py`: 14/14 (inside it `deploy/smoke.py`: 26/26), table above.
- Automated browser check (Playwright, script run against the live site, not a manual check): demo login, `Find vegetarian meals under ₹300`, `add option 1`, `checkout`, `yes`; the order card in the chat then changed by itself from "Order placed" to "Accepted by the restaurant" (36 s), "Being prepared" (63 s) and "Out for delivery" (90 s) without any reload.
- NOT RUN: the "Connecting to the demo" cold-start notice against a really sleeping instance, scheduled keepalive executions.

## Restart verification of `fd98994` (2026-12-27)
Owner performed Manual Deploy > Restart service on Render and reported the service healthy again and still running `fd98994`. The order and token were created by `deploy/verify_public.py` against this same build immediately before the restart (state in `deploy/.smoke-state.json`, git-ignored).
- `deploy/smoke.py https://twiggy-genie-wdco.onrender.com --after-restart`: **9/9 passed**, including `order survived the restart` and `order readable after restart`. The pre-restart token still authenticated, so tokens persist (they are stored hashed in Neon).
- `/health/live` 200 (0.35 s), `/health/ready` 200 (0.83 s), `Strict-Transport-Security: max-age=31536000`.
- MCP: `/mcp` without a token returns 401; with a fresh eval token a real MCP client lists exactly the eight tools and `search_restaurants` succeeds.
- Tested application commit: `fd98994`. Everything committed after it is documentation only (this file, the checklist); the tag `v1.0.0-rc3` points at the documentation commit that records this result, not at a different build.
- Still not covered: a long idle spin-down/cold start from a sleeping instance, and manual browser verification of the newest build (owner's manual run was on `f1626ab`).

## Keepalive: observed behaviour (2026-12-27, supersedes the keepalive paragraph above)
Runs seen on GitHub Actions: manual 2026-12-26 20:49 IST success; scheduled 00:22 IST success; scheduled 04:01 IST failure (2 min 10 s); scheduled 07:21 IST failure (2 min 12 s). GitHub fired the schedule every 3 to 4 hours instead of every 10 minutes, so the workflow cannot keep a free Render instance awake (it idles out after 15 minutes); at best it wakes it.
The two failures ended after the six 20 s retries, so `/health/ready` kept answering with a non-200 for about 2 minutes. The run log does not record the HTTP codes, and the cause was not determined.
Controlled cold-start measurement (this repository's tooling, not a browser): after 17 idle minutes the first `/health/ready` request returned 200 after 39.3 s, and the next one 200 in 0.85 s. A second cold hit earlier the same morning took 38.6 s for `/health/live`. So a cold start of about 40 s was reproduced; a failure lasting 2 minutes was not.
Consequence for users and graders: the first request after idle can take about 40 s, and an unexplained longer delay occurred twice overnight. The keepalive is best effort and should not be relied on. No application change was made.
