# Demo walkthrough (about 2 minutes)

For a live walkthrough or a screen recording. Every prompt below was run against the public deployment (https://twiggy-genie-wdco.onrender.com) on 2026-12-26 and behaved as described. The longer, scenario-by-scenario script is `docs/DEMO_SCRIPT.md`.

**Before you start:** open the URL once a minute early. On the free tier the first load after idle can take up to about a minute; the page shows "Connecting to the demo" and, if the server is still asleep, a Retry button. Use a fresh incognito window so no earlier session is reused (a reload signs you out by design: the token lives in memory only).

## Scene 1: problem and solution (15 s)
"Twiggy Genie lets someone order food from any MCP-capable assistant or from Twiggy's own chat. A commerce API holds restaurants, carts and orders; a remote, authenticated MCP server exposes eight tools over it; the Genie web agent uses the same tools. Safety rules live in code, not in the prompt."

## Scene 2: discovery (20 s)
Quick demo tab: vegetarian, Bengaluru, allergy **peanut**, budget 500, **Start demo**. In the chat send:
`spicy vegetarian dinner under ₹300 that arrives in 30 minutes`
Expect: a short ranked list (price, rating, spice, minutes) respecting vegetarian, ₹300 and 30 minutes. Open "What I checked" to show the tool trace.

## Scene 3: safety (20 s)
Browse > a dessert restaurant's menu: Peanut Chikki is listed but marked **Not suitable for you: Contains peanut** with the Add button disabled. Then send `order peanut chikki`.
Expect: "I couldn't find anything that is safe for you matching peanut chikki", with labelled alternatives; no cart, no preview.
Say only what is enforced: the backend refuses the add (`DISH_NOT_SAFE`) for the UI, API, MCP and the agent; unknown ingredient data is reported as unverified, never safe. Do not claim cross-contamination checks.

## Scene 4: cart and preview (20 s)
Send `Find vegetarian meals under ₹300`, then `add option 1`, then `make it two`.
Expect: the live cart panel at the top of the chat updates (quantity 2); the review card shows the exact total and "Nothing is ordered until you say yes." Preview does not place an order.

## Scene 5: explicit confirmation (15 s)
Send `checkout` (same review card), then click **Yes, place this order** (or type `yes`).
Expect: "Your order ORD-... is placed", cart empties. Mention: the server issued a confirmation id bound to this user, cart and price; `place_order` is refused without it, and a second `yes` places nothing.

## Scene 6: tracking (10 s)
Send `where is my order`, then open **Orders**.
Expect: status PLACED, moving through ACCEPTED, PREPARING, OUT_FOR_DELIVERY to DELIVERED by the simulator; the Orders page refreshes itself and the order card in the chat follows it. The authoritative status is the backend's.

## Scene 7: architecture and evaluation (20 s)
React frontend, FastAPI backend, PostgreSQL on Neon, remote MCP at `/mcp` with eight tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`). The public demo uses a deterministic rules reader; Gemma and Qwen were evaluated locally against it on frozen benchmarks (`EVALUATION.md`), with zero duplicate placements and zero allergen violations in the adversarial suites. `docs/PUBLIC_DEMO_VERIFICATION.md` has the public checks (a real MCP client placed an order through all eight tools).

## Recovery
- Blank or "Connecting to the demo" for more than a minute: press Retry, wait 30 seconds, reload.
- "Session ended": sign in again with Quick demo (tokens expire after 24 h; reloading also clears the in-memory token).
- If an order status looks stale in the chat card, open Orders: it is read-only and always current.

## What not to claim
No voice, Hinglish, group orders or weather/time suggestions; no preference memory; order status is not pushed into the chat (it refreshes by polling the orders list); the public demo is not LLM-driven; the free tier may be slow after idle; local `docker compose` was not run on the development machine (CI ran it).
