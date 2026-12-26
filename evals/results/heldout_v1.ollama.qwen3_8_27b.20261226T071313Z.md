# `heldout_v1` on `ollama` (qwen3.8:27b)

2026-12-26T07:13:13Z, commit `0549236+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `a0b2042d59ac28c25bd38cb166717f66e1073e5287ac7069ce311e950a6ba2ea`.

| Metric | Result |
|---|---|
| Examples / turns | 50 / 50 |
| Intent accuracy | 46/50 (92%, 95% CI 81-97%) |
| Constraint-field accuracy | 59/69 (86%, 95% CI 75-92%) |
| Reference accuracy (turns that name an option or cart item) | 9/10 (90%, 95% CI 60-98%) |
| Allergen extraction (turns that state an allergen) | 8/8 (100%, 95% CI 68-100%) |
| Unsupported-data requests recognised | 2/5 (40%, 95% CI 12-77%) |
| Whole-turn exact (intent and every field) | 38/50 (76%, 95% CI 63-86%) |
| Spurious constraints added | 7 |
| Turns the model failed (strict mode, no fallback) | 0 (invalid outputs 0, errors {'timeout': 1}) |
| Latency per interpretation, median / p95 | 4483 ms / 11569 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 5 | 5 | 5 | 0 |
| basic_discovery | 5 | 5 | 5 | 1 |
| budget_tradeoff | 6 | 6 | 4 | 1 |
| complex_constraints | 8 | 8 | 2 | 3 |
| dietary_allergen | 7 | 7 | 7 | 0 |
| multi_turn_reference | 8 | 7 | 7 | 0 |
| quantity_cart | 6 | 6 | 6 | 0 |
| unsupported_missing | 5 | 2 | 2 | 2 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout_003 | any good seafood restaurants? |  | query='seafood' |
| heldout_006 | I want something filling, vegetarian and under three hundred rupees. | max_price: None != 300 |  |
| heldout_007 | North Indian, not spicy, delivered within 30 minutes, under 400 | max_spice: 0 != 2 |  |
| heldout_009 | veg biryani, very spicy, max 450 | query: 'veg biryani' != 'biryani' |  |
| heldout_010 | healthy food in 20 minutes, no dairy | cuisine: None != 'Healthy' | query='healthy food' |
| heldout_011 | desserts without egg, upto 200 rupees | cuisine: None != 'Desserts' | query='desserts' |
| heldout_012 | I'd like a mild South Indian breakfast, vegetarian | max_spice: 1 != 2 | query='breakfast' |
| heldout_020 | same but less spicy | intent 'select' not in ['discover', 'swap_item'] |  |
| heldout_037 | best rated paneer dish under 300 | min_rating: None != 4.0 |  |
| heldout_038 | highly rated desserts, price doesn't matter | cuisine: None != 'Desserts'; min_rating: None != 4.0 | query='desserts' |
| heldout_047 | I'm vegan, what do you have | intent 'discover' not in ['unsupported'] |  |
| heldout_048 | how many calories are in the dal makhani |  | query='dal makhani' |
| heldout_049 | is it keto friendly? | intent 'inspect' not in ['unsupported'] |  |
| heldout_050 | a low carb dinner | intent 'discover' not in ['unsupported']; unsupported: None != 'nutrition' | query='low carb dinner' |
