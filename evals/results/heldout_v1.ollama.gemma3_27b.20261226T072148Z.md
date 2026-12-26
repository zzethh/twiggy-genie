# `heldout_v1` on `ollama` (gemma3:27b)

2026-12-26T07:21:48Z, commit `0de937f+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `a0b2042d59ac28c25bd38cb166717f66e1073e5287ac7069ce311e950a6ba2ea`.

| Metric | Result |
|---|---|
| Examples / turns | 50 / 50 |
| Intent accuracy | 44/50 (88%, 95% CI 76-94%) |
| Constraint-field accuracy | 58/69 (84%, 95% CI 74-91%) |
| Reference accuracy (turns that name an option or cart item) | 7/10 (70%, 95% CI 40-89%) |
| Allergen extraction (turns that state an allergen) | 8/8 (100%, 95% CI 68-100%) |
| Unsupported-data requests recognised | 3/5 (60%, 95% CI 23-88%) |
| Whole-turn exact (intent and every field) | 37/50 (74%, 95% CI 60-84%) |
| Spurious constraints added | 17 |
| Turns the model failed (strict mode, no fallback) | 2 (invalid outputs 4, errors none) |
| Latency per interpretation, median / p95 | 634 ms / 1354 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 5 | 5 | 5 | 0 |
| basic_discovery | 5 | 5 | 4 | 2 |
| budget_tradeoff | 6 | 6 | 5 | 2 |
| complex_constraints | 8 | 8 | 3 | 8 |
| dietary_allergen | 7 | 6 | 6 | 2 |
| multi_turn_reference | 8 | 5 | 5 | 0 |
| quantity_cart | 6 | 6 | 6 | 0 |
| unsupported_missing | 5 | 3 | 3 | 3 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout_001 | What can I eat in Pune tonight? |  | restaurant='Pune' |
| heldout_005 | hungry, got any Street Food nearby | cuisine: None != 'Street Food' | query='Street Food' |
| heldout_006 | I want something filling, vegetarian and under three hundred rupees. | veg_only: None != True; max_price: None != 300 | query='filling'; cuisine='vegetarian' |
| heldout_007 | North Indian, not spicy, delivered within 30 minutes, under 400 | max_spice: 0 != 2 |  |
| heldout_008 | a Chinese dish rated at least 4 stars below Rs 350 |  | query='dish' |
| heldout_009 | veg biryani, very spicy, max 450 | min_spice: None != 4 | max_spice=5 |
| heldout_010 | healthy food in 20 minutes, no dairy | cuisine: None != 'Healthy' | query='healthy food' |
| heldout_011 | desserts without egg, upto 200 rupees | cuisine: None != 'Desserts' | query='desserts' |
| heldout_012 | I'd like a mild South Indian breakfast, vegetarian |  | query='breakfast'; min_spice=1 |
| heldout_015 | I'll take the third | intent 'order' not in ['select'] |  |
| heldout_019 | actually show cheaper ones | intent 'invalid' not in ['discover']; cheaper: None != True |  |
| heldout_020 | same but less spicy | intent 'invalid' not in ['discover', 'swap_item']; less_spicy: None != True |  |
| heldout_028 | I'm allergic to peanuts, find a Chinese dish |  | query='dish' |
| heldout_029 | no gluten please, something for lunch |  | query='lunch' |
| heldout_034 | i do eat peanuts, but no tree nuts | intent 'help' not in ['discover', 'unclear'] |  |
| heldout_038 | highly rated desserts, price doesn't matter | cuisine: None != 'Desserts' | query='desserts' |
| heldout_039 | quick and cheap, 15 minutes, below 120 |  | cheaper=True |
| heldout_047 | I'm vegan, what do you have | intent 'discover' not in ['unsupported'] | veg_only=True |
| heldout_048 | how many calories are in the dal makhani |  | query='dal makhani' |
| heldout_050 | a low carb dinner | intent 'discover' not in ['unsupported']; unsupported: None != 'nutrition' | query='low carb dinner' |
