# `heldout_v2` on `ollama` (qwen3.8:27b)

2026-12-26T07:47:53Z, commit `58ee917+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `22d48205e09448d1745d0e50be16afdb36cfa790904d216f8e996317258d3f12`.

| Metric | Result |
|---|---|
| Examples / turns | 30 / 30 |
| Intent accuracy | 30/30 (100%, 95% CI 89-100%) |
| Constraint-field accuracy | 32/39 (82%, 95% CI 67-91%) |
| Reference accuracy (turns that name an option or cart item) | 5/5 (100%, 95% CI 57-100%) |
| Allergen extraction (turns that state an allergen) | 4/4 (100%, 95% CI 51-100%) |
| Unsupported-data requests recognised | 4/4 (100%, 95% CI 51-100%) |
| Whole-turn exact (intent and every field) | 23/30 (77%, 95% CI 59-88%) |
| Spurious constraints added | 10 |
| Nutrition/vegan requests rescued by the deterministic guard (not the model) | 3 |
| Turns the model failed (strict mode, no fallback) | 0 (invalid outputs 0, errors none) |
| Latency per interpretation, median / p95 | 4208 ms / 17630 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 3 | 3 | 3 | 0 |
| basic_discovery | 4 | 4 | 3 | 2 |
| budget_tradeoff | 3 | 3 | 1 | 1 |
| complex_constraints | 4 | 4 | 1 | 4 |
| dietary_allergen | 4 | 4 | 3 | 2 |
| multi_turn_reference | 4 | 4 | 4 | 0 |
| quantity_cart | 4 | 4 | 4 | 0 |
| unsupported_missing | 4 | 4 | 4 | 1 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout2_001 | anything tasty around in Chennai? |  | query='tasty' |
| heldout2_003 | list some Desserts | cuisine: None != 'Desserts' | query='desserts' |
| heldout2_005 | vegetarian Chinese, medium to mild spice, below 280 rupees | max_spice: 3 != 2 | min_spice=1 |
| heldout2_006 | a South Indian meal under Rs 200 that arrives within 25 minutes |  | query='meal' |
| heldout2_007 | Seafood rated 4.2 or above, not more than 600 | cuisine: None != 'Seafood' | query='seafood' |
| heldout2_008 | spicy veg street food without gluten | cuisine: None != 'Street Food' | query='street food' |
| heldout2_017 | I'm allergic to eggs, any dessert? | cuisine: None != 'Desserts' | query='dessert' |
| heldout2_019 | jain food only please |  | unsupported='vegan' |
| heldout2_021 | what's the cheapest thing on the menu | cheaper: False != True |  |
| heldout2_023 | top rated North Indian dishes, any price | min_rating: None != 4.0 | query='North Indian' |
| heldout2_030 | how much fat is in the vada pav |  | query='vada pav' |
