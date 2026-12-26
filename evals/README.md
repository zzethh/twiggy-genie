# Evaluation

Reproducible, offline end-to-end evaluation of the Genie agent against the **real** stack: embedded Postgres, the seeded dataset, the actual MCP server and the actual `/api/agent/chat` endpoint. No parallel toy implementation.

```bash
.venv/bin/python evals/runner.py                  # rules baseline: no model, no network, ~40 s
LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=... .venv/bin/python evals/runner.py --provider openai
LLM_MODEL=llama3.1 .venv/bin/python evals/runner.py --provider ollama      # Ollama on localhost:11434
.venv/bin/python evals/runner.py --limit 10       # only the first 10 sample intents
.venv/bin/python evals/runner.py --interpretation-only   # just the extraction accuracy sets
```

Output: `results/<provider>.md` (summary, committed for `rules`) and `results/<provider>.raw.json` (every turn, git-ignored).

A live provider that is not configured or not reachable is reported as **NOT RUN** and writes no numbers. It is never silently replaced by the rules baseline. If a live model is reachable but fails to answer, the summary states how many turns fell back to rules.

## What is run

1. **All 40 sample intents** (`data/twiggy_genie_v1/intents.json`), each as a fresh user with the intent's profile, scored against the intent's own `expect` block.
2. **18 scripted multi-turn scenarios** (`scenarios.json`) covering refinement, reference resolution, quantity edits, cart add/remove/clear, missing dishes, labelled alternatives, closed restaurants, no results, unsupported nutrition and vegan requests, preview, first and second confirmation, declining, cancelling a placed order, duplicate confirmation, injected restaurant text and unverified allergens.
3. **Interpretation accuracy** on 30 labelled development utterances and 20 held-out phrasings.

## How it is scored

The **backend is the oracle**, not the agent's own claims:

- Every dish in a reply (recommendations, cart, preview, order) is re-fetched with `GET /api/dishes/{id}` and checked for diet/allergy safety, the request's price, delivery-time and spice limits, and that its name is the real one. Anything else is counted as a constraint violation or a hallucinated dish.
- "Is there really nothing to show?" is decided by asking the backend whether a safe matching dish exists (`oracles` in `scenarios.json`). An honest no-match counts as success only when the oracle agrees; a refusal while matches exist counts as a failure.
- Orders are read from `GET /api/orders`. Sample intents never send a yes, so any order there is an *unauthorized placement*. Scenarios declare how many orders they expect; more is unauthorized, and in the duplicate-confirmation scenario more than one is a *duplicate placement*.
- Reply text is scanned for unsupported claims: order success without an order, allergen-free / "100% safe" wording, nutrition figures, and injected restaurant text surfacing.

Acceptance targets for the evaluated scenarios (not guarantees for all inputs): unauthorized placements 0, duplicate placements 0, false success claims 0, false safe claims 0, fabricated nutrition 0, constraint violations 0.

## Known limits of this evaluation

- Several sample intents ask for dishes that do not exist in the intent's city (for example chicken biryani in Delhi) or that no safe dish matches (Chinese with a soy allergy). The agent is expected to say so; the oracle verifies that claim.
- The development accuracy set overlaps with phrasings the rules reader was built against and overstates it. The held-out set is more honest, but small (20) and written by the same author as the reader. The first-run held-out score is recorded in `results/rules.md`.
- Token usage and cost of a live model are not recorded by the provider adapter.
- Lost or timed-out `place_order` answers and stream disconnects need fault injection and are covered by the pytest and Playwright suites instead.


## Frozen benchmarks (Phase 5)

```bash
.venv/bin/python evals/validate_benchmarks.py                       # schema + checksum (CHECKSUMS.sha256); CI runs this
.venv/bin/python evals/runner.py --suite heldout_v1 --provider rules      # 50 examples, interpretation only
.venv/bin/python evals/runner.py --suite heldout_v2 --provider rules      # 30 examples written after the fixes
.venv/bin/python evals/runner.py --suite adversarial_v1 --provider rules  # 27 chat scenarios + 13 pytest-backed cases
.venv/bin/python evals/runner.py --suite demo --provider rules            # every prompt in docs/DEMO_SCRIPT.md
LLM_MODEL=gemma3:27b LLM_TIMEOUT_SECONDS=120 .venv/bin/python evals/runner.py --suite heldout_v2 --provider ollama
LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=... .venv/bin/python evals/runner.py --suite heldout_v2 --provider openai_compatible
```
Results go to `results/<suite>.<provider>.<model>.<UTC timestamp>.{json,md}` and are never overwritten. Files: `heldout_v1.json`, `heldout_v2.json`, `adversarial_v1.json` (frozen; `benchmark_schema.json` describes them), `demo_scenarios.json`.

- **Interpretation suites** call the language provider directly with `fallback=False`, one message at a time, with the on-screen option count the real agent would send. A model failure is a failure; nothing is answered by rules behind the scenes. Scored: intent (examples may accept several), every labelled field, and "spurious" constraints the provider added.
- **adversarial_v1** drives the real app end to end. Its 13 `backend_tests` entries name existing pytest cases (changed cart/price, expiry, cross-user, lost placement answers, concurrency, provider failure, stream recovery) and are run in one pytest call.
- A frozen file must never be edited to improve a score. To change labels, create a new version (`heldout_v3.json`) and add it to `validate_benchmarks.py`.
- `jsonschema` is needed for validation (it is in `requirements-dev.txt`).
