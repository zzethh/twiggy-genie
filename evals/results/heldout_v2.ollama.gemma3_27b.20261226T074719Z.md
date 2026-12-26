# `heldout_v2` on `ollama` (gemma3:27b)

2026-12-26T07:47:19Z, commit `58ee917+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `22d48205e09448d1745d0e50be16afdb36cfa790904d216f8e996317258d3f12`.

| Metric | Result |
|---|---|
| Examples / turns | 30 / 30 |
| Intent accuracy | 27/30 (90%, 95% CI 74-97%) |
| Constraint-field accuracy | 34/39 (87%, 95% CI 73-94%) |
| Reference accuracy (turns that name an option or cart item) | 4/5 (80%, 95% CI 38-96%) |
| Allergen extraction (turns that state an allergen) | 4/4 (100%, 95% CI 51-100%) |
| Unsupported-data requests recognised | 4/4 (100%, 95% CI 51-100%) |
| Whole-turn exact (intent and every field) | 23/30 (77%, 95% CI 59-88%) |
| Spurious constraints added | 7 |
| Nutrition/vegan requests rescued by the deterministic guard (not the model) | 1 |
| Turns the model failed (strict mode, no fallback) | 1 (invalid outputs 2, errors none) |
| Latency per interpretation, median / p95 | 649 ms / 1437 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 3 | 2 | 2 | 0 |
| basic_discovery | 4 | 4 | 3 | 3 |
| budget_tradeoff | 3 | 3 | 3 | 0 |
| complex_constraints | 4 | 4 | 2 | 2 |
| dietary_allergen | 4 | 3 | 2 | 2 |
| multi_turn_reference | 4 | 3 | 3 | 0 |
| quantity_cart | 4 | 4 | 4 | 0 |
| unsupported_missing | 4 | 4 | 4 | 0 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout2_001 | anything tasty around in Chennai? |  | query='tasty'; restaurant='Chennai' |
| heldout2_003 | list some Desserts | cuisine: None != 'Desserts' | query='Desserts' |
| heldout2_005 | vegetarian Chinese, medium to mild spice, below 280 rupees | max_spice: 4 != 2 | min_spice=3 |
| heldout2_008 | spicy veg street food without gluten | cuisine: None != 'Street Food' | query='street food' |
| heldout2_011 | hmm, anything cheaper than these? | intent 'invalid' not in ['discover']; cheaper: None != True |  |
| heldout2_017 | I'm allergic to eggs, any dessert? | cuisine: None != 'Desserts' | query='dessert' |
| heldout2_019 | jain food only please |  | cuisine='jain' |
| heldout2_020 | allergic to mustard, what's safe? | intent 'help' not in ['discover', 'unclear'] |  |
| heldout2_025 | yeah that one | intent 'order' not in ['unclear', 'select'] |  |
