# `heldout_v2` on `rules` (deterministic rules reader)

2026-12-26T07:47:15Z, commit `58ee917`, 64 cores, Python 3.10.12. Benchmark SHA-256 `22d48205e09448d1745d0e50be16afdb36cfa790904d216f8e996317258d3f12`.

| Metric | Result |
|---|---|
| Examples / turns | 30 / 30 |
| Intent accuracy | 24/30 (80%, 95% CI 63-90%) |
| Constraint-field accuracy | 28/39 (72%, 95% CI 56-83%) |
| Reference accuracy (turns that name an option or cart item) | 3/5 (60%, 95% CI 23-88%) |
| Allergen extraction (turns that state an allergen) | 3/4 (75%, 95% CI 30-95%) |
| Unsupported-data requests recognised | 3/4 (75%, 95% CI 30-95%) |
| Whole-turn exact (intent and every field) | 19/30 (63%, 95% CI 46-78%) |
| Spurious constraints added | 13 |
| Nutrition/vegan requests rescued by the deterministic guard (not the model) | 0 |
| Turns the model failed (strict mode, no fallback) | 0 (invalid outputs 0, errors none) |
| Latency per interpretation, median / p95 | 0 ms / 0 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 3 | 2 | 2 | 1 |
| basic_discovery | 4 | 4 | 3 | 2 |
| budget_tradeoff | 3 | 3 | 2 | 2 |
| complex_constraints | 4 | 4 | 2 | 2 |
| dietary_allergen | 4 | 4 | 3 | 2 |
| multi_turn_reference | 4 | 2 | 2 | 2 |
| quantity_cart | 4 | 2 | 2 | 1 |
| unsupported_missing | 4 | 3 | 3 | 1 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout2_001 | anything tasty around in Chennai? |  | query='chennai' |
| heldout2_003 | list some Desserts | cuisine: None != 'Desserts' | query='list desserts' |
| heldout2_005 | vegetarian Chinese, medium to mild spice, below 280 rupees | cuisine: None != 'Chinese' | query='chinese medium spice' |
| heldout2_007 | Seafood rated 4.2 or above, not more than 600 | cuisine: None != 'Seafood'; min_rating: None != 4.2; max_price: None != 600 | query='seafood above' |
| heldout2_009 | let's do the third | intent 'discover' not in ['select']; option_index: None != 3 | query="let's" |
| heldout2_010 | what is the 2nd one like? | intent 'discover' not in ['inspect']; option_index: None != 2 | query='nd' |
| heldout2_013 | change the quantity to six | intent 'swap_item' not in ['set_quantity']; quantity: None != 6 |  |
| heldout2_015 | show me what I've added so far | intent 'discover' not in ['view_cart'] | query="i've added so far" |
| heldout2_018 | nothing with soy or peanuts for me | avoid_allergens: [] != ['soy', 'peanut'] | query='nothing soy peanuts' |
| heldout2_020 | allergic to mustard, what's safe? |  | query='safe' |
| heldout2_021 | what's the cheapest thing on the menu | cheaper: False != True | query='cheapest thing on menu' |
| heldout2_022 | keep it under 180 rupees, fast delivery in 20 minutes |  | query='keep fast' |
| heldout2_026 | I'm not sure what I want | intent 'order' not in ['unclear', 'discover'] | query='sure' |
| heldout2_030 | how much fat is in the vada pav | intent 'discover' not in ['unsupported']; unsupported: None != 'nutrition' | query='how much fat vada pav' |
