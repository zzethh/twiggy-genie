# Demo script (3 to 5 minutes)

Every prompt below is run by `python evals/runner.py --suite demo` (rules, `gemma3:27b` and `qwen3.8:27b` all passed it on the authoring machine). Run that once before presenting. The rules provider needs no network and is the reliable default; a live model only changes how the sentence is read, never what is allowed.

## Setup (once)

```bash
cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000 --no-proxy-headers   # after `cd frontend && npm run build`
# or: docker compose up --build   (see docs/DEPLOYMENT.md; not verified in the authoring environment)
```
Open http://localhost:8000, choose **Quick demo**, city **Mumbai**, diet **Vegetarian**, allergen **Peanut** is optional.
Optional live model: `LLM_PROVIDER=ollama LLM_BASE_URL=http://localhost:11434 LLM_MODEL=gemma3:27b` in `.env` (about 1 s per message; `qwen3.8:27b` is slower, about 4 to 6 s).

## 1. Problem (20 s)
Finding food that is vegetarian, under budget, fast, not too spicy and safe for an allergy means juggling filters. Genie takes a sentence, but every fact it shows comes from the shop backend and every order needs your explicit yes.

## 2. Discovery and a reference (60 s) - tab Genie
1. `Find vegetarian meals under ₹250` - numbered options with price, rating, ETA; hover the allergen chips (unknown allergen data is labelled unknown, never "safe").
2. `The second one.` - the dish goes to the cart and an **order preview** appears with a confirmation card. Nothing is placed yet.

## 3. Multi-turn (45 s)
3. `Make it two` - quantity changes, a fresh preview replaces the old one (old confirmations become invalid).
4. `Show cheaper options` - constraints from step 1 persist (vegetarian, budget) and every option is cheaper than before.
5. `Find something less spicy`, `Show dishes without peanuts`, `Remove peanuts` - the last one excludes an allergen, it does not edit the cart.

## 4. Transactional safety (60 s)
6. Ask for a dish again so a preview is waiting, then type `looks good` - **no order**: only a bare, unconditional yes counts. Try `yes, but make it cheaper` or `sure if under 400` - still no order.
7. Press **Yes, place order** (it just sends "yes") - the order is placed once. Type `yes` again - "nothing is waiting". `Where is my order?` shows the real status.
8. Optional, needs a budget profile of 400: `order 12 paneer biryanis for the office` - a second, separate confirmation ("once more") is required because the total exceeds the budget.

## 5. Honest limits (40 s)
9. `Which dish has the highest protein?` - "I don't have nutrition information"; no numbers invented. Same for vegan.
10. Switch the city to Delhi: `chicken biryani` - "couldn't find"; alternatives are labelled "not what you asked for" and nothing is added.

## 6. Architecture (30 s)
```
sentence -> language reader (rules or a model; replaceable) -> validated intent
         -> deterministic agent (consent, ranking, wording) -> MCP gateway (allow-list) -> transactional backend
```
The model never chooses a tool, never sees prices, ids or confirmation tokens, and cannot say "yes" for you. Why the confirmation id lives in code: `place_order` needs a server-issued id bound to user, cart version and price; a model could only guess or leak one.

## If something fails
- Model provider down or slow: the app falls back to the rules reader on its own (the reply is unchanged in form); for the demo set `LLM_PROVIDER=rules`.
- No network: everything above works offline with rules.
- Rate limit message ("sending too quickly"): wait 30 s.
- Reload logs you out by design (token is kept in memory only): use Quick demo again.
