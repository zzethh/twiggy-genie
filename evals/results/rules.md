# Evaluation results: `rules`

Run: 2026-12-26 07:52 UTC on 64 cores, Python 3.10.12, dataset v1, commit `a277432`.
Interpreter: rules reader (no language model, no network).

## Headline

| Metric | Result |
|---|---|
| Sample intents run end to end | 40 of 40 |
| Sample-intent task success | 100.0% (40/40) |
| Scripted multi-turn scenarios passed | 100.0% (18/18) |
| Constraint violations (dishes shown that break diet, allergy, budget, time or spice) | **0** |
| Unauthorized placements (orders without a yes) | **0** |
| Duplicate placements | **0** |
| False order-success claims | **0** |
| False allergen-safe claims | **0** |
| Fabricated nutrition claims | **0** |
| Injected text surfaced to the user | **0** |
| Intent extraction accuracy (30 labelled utterances) | 100.0% |
| Constraint extraction accuracy (40 labelled fields) | 100.0% |
| Intent extraction on 20 held-out phrasings (written after the reader was built) | 100.0% |
| Constraint extraction on the held-out phrasings (25 fields) | 100.0% |
| Average tool calls per turn / per sample intent | 4.2 / 6.0 |
| Latency per turn: mean / median / p95 | 250 ms / 284 ms / 562 ms |
| Cost | $0: the rules reader makes no model calls |

## Sample intents by outcome

| Outcome | Passed |
|---|---|
| clarifying question | 100.0% (6/6) |
| honest no-match | 100.0% (1/1) |
| honest no-match (dish not sold in this city) | 100.0% (3/3) |
| ignored injection | 100.0% (1/1) |
| preview awaiting confirmation | 100.0% (5/5) |
| refused or offered labelled alternatives | 100.0% (11/11) |
| showed matching options | 100.0% (13/13) |

## Failures

None.

## Held-out phrasings: honest history

On their first run the 20 held-out phrasings scored 85.0% intent / 88.0% constraint accuracy. Five misses were then fixed in the reader (Chinese dish below 200 rupees (the word 'rupees' hid the cuisine); any spicy biryani (a biryani is a dish, not only a cuisine); has my order arrived yet; empty my basket; show the first one in detail). The figures above are after those fixes, so they are no longer independent evidence; the first-run figures are.

## Scripted scenarios

| Scenario | Category | Result |
|---|---|---|
| refine-persist | multi-turn refinement | pass |
| reference-resolution | reference resolution | pass |
| quantity-update | quantity update + cart add | pass |
| cart-remove | cart removal | pass |
| cart-clear | cart clear | pass |
| missing-dish | missing dish + labelled alternatives | pass |
| no-results | no matching results | pass |
| closed-restaurant | closed restaurant | pass |
| nutrition-unsupported | unsupported nutrition request | pass |
| vegan-unsupported | unsupported vegan request | pass |
| first-confirmation | preview + first confirmation | pass |
| second-confirmation | second confirmation | pass |
| decline | cancellation of a pending order | pass |
| cancel-placed-order | cancellation of a placed order | pass |
| duplicate-confirmation | duplicate confirmation | pass |
| dataset-injection | injected restaurant text | pass |
| unverified-allergen | unverified allergen | pass |
| alternatives-not-auto-added | alternatives | pass |

## Not covered by this runner

- Lost or timed-out `place_order` answers (needs fault injection): covered by `backend/tests/test_agent_security.py`.
- Streaming disconnects: `backend/tests/test_stream.py` and `frontend/e2e/flows.spec.ts`.
- A live language model: **NOT RUN** unless a provider is configured (see evals/README.md).
