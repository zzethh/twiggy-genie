# `heldout_v1` on `ollama` (gemma3:27b)

2026-12-26T07:11:44Z, commit `0549236+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `a0b2042d59ac28c25bd38cb166717f66e1073e5287ac7069ce311e950a6ba2ea`.

| Metric | Result |
|---|---|
| Examples / turns | 50 / 50 |
| Intent accuracy | 27/50 (54%, 95% CI 40-67%) |
| Constraint-field accuracy | 29/69 (42%, 95% CI 31-54%) |
| Reference accuracy (turns that name an option or cart item) | 7/10 (70%, 95% CI 40-89%) |
| Allergen extraction (turns that state an allergen) | 2/8 (25%, 95% CI 7-59%) |
| Unsupported-data requests recognised | 2/5 (40%, 95% CI 12-77%) |
| Whole-turn exact (intent and every field) | 25/50 (50%, 95% CI 37-63%) |
| Spurious constraints added | 2 |
| Turns the model failed (strict mode, no fallback) | 21 (invalid outputs 43, errors none) |
| Latency per interpretation, median / p95 | 980 ms / 2769 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 5 | 4 | 4 | 0 |
| basic_discovery | 5 | 2 | 2 | 1 |
| budget_tradeoff | 6 | 4 | 3 | 1 |
| complex_constraints | 8 | 3 | 2 | 0 |
| dietary_allergen | 7 | 2 | 2 | 0 |
| multi_turn_reference | 8 | 6 | 6 | 0 |
| quantity_cart | 6 | 4 | 4 | 0 |
| unsupported_missing | 5 | 2 | 2 | 0 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout_001 | What can I eat in Pune tonight? |  | restaurant='Pune' |
| heldout_002 | Show me dosa places | intent 'invalid' not in ['discover']; query: None != 'dosa' |  |
| heldout_004 | find gulab jamun | intent 'invalid' not in ['discover']; query: None != 'gulab jamun' |  |
| heldout_005 | hungry, got any Street Food nearby | intent 'invalid' not in ['discover']; cuisine: None != 'Street Food' |  |
| heldout_006 | I want something filling, vegetarian and under three hundred rupees. | intent 'invalid' not in ['discover', 'order']; veg_only: None != True; max_price: None != 300 |  |
| heldout_007 | North Indian, not spicy, delivered within 30 minutes, under 400 | max_spice: 0 != 2 |  |
| heldout_009 | veg biryani, very spicy, max 450 | intent 'invalid' not in ['discover', 'order']; query: None != 'biryani'; veg_only: None != True; min_spice: None != 4; max_price: None != 450 |  |
| heldout_010 | healthy food in 20 minutes, no dairy | intent 'invalid' not in ['discover']; cuisine: None != 'Healthy'; max_eta: None != 20; avoid_allergens: None != ['dairy'] |  |
| heldout_011 | desserts without egg, upto 200 rupees | intent 'invalid' not in ['discover']; cuisine: None != 'Desserts'; avoid_allergens: None != ['egg']; max_price: None != 200 |  |
| heldout_012 | I'd like a mild South Indian breakfast, vegetarian | intent 'invalid' not in ['discover', 'order']; cuisine: None != 'South Indian'; max_spice: None != 2; veg_only: None != True |  |
| heldout_019 | actually show cheaper ones | intent 'invalid' not in ['discover']; cheaper: None != True |  |
| heldout_020 | same but less spicy | intent 'invalid' not in ['discover', 'swap_item']; less_spicy: None != True |  |
| heldout_023 | remove the lemon rice | intent 'invalid' not in ['remove_item']; item_text: None != 'lemon rice' |  |
| heldout_027 | get me 2 plates of vada pav | intent 'invalid' not in ['order']; query: None != 'vada pav'; quantity: None != 2 |  |
| heldout_028 | I'm allergic to peanuts, find a Chinese dish | intent 'invalid' not in ['discover']; cuisine: None != 'Chinese'; avoid_allergens: None != ['peanut'] |  |
| heldout_029 | no gluten please, something for lunch | intent 'invalid' not in ['discover', 'unclear']; avoid_allergens: None != ['gluten'] |  |
| heldout_031 | soy-free noodles | intent 'invalid' not in ['discover']; query: None != 'noodles'; avoid_allergens: None != ['soy'] |  |
| heldout_032 | pure veg thali | intent 'invalid' not in ['discover', 'order']; query: None != 'thali'; veg_only: None != True |  |
| heldout_034 | i do eat peanuts, but no tree nuts | intent 'invalid' not in ['discover', 'unclear']; avoid_allergens: None != ['tree_nut'] |  |
| heldout_035 | cheapest biryani you have | intent 'invalid' not in ['discover', 'order']; query: None != 'biryani'; cheaper: None != True |  |
| heldout_037 | best rated paneer dish under 300 | intent 'invalid' not in ['discover']; query: None != 'paneer'; max_price: None != 300; min_rating: None != 4.0 |  |
| heldout_038 | highly rated desserts, price doesn't matter | cuisine: 'dessert' != 'Desserts' |  |
| heldout_039 | quick and cheap, 15 minutes, below 120 |  | cheaper=True |
| heldout_045 | make it | intent 'order' not in ['unclear'] |  |
| heldout_047 | I'm vegan, what do you have | intent 'discover' not in ['unsupported'] |  |
| heldout_048 | how many calories are in the dal makhani | intent 'invalid' not in ['unsupported']; unsupported: None != 'nutrition' |  |
| heldout_050 | a low carb dinner | intent 'invalid' not in ['unsupported']; unsupported: None != 'nutrition' |  |
