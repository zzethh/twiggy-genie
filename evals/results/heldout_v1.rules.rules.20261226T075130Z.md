# `heldout_v1` on `rules` (deterministic rules reader)

2026-12-26T07:51:30Z, commit `a277432`, 64 cores, Python 3.10.12. Benchmark SHA-256 `a0b2042d59ac28c25bd38cb166717f66e1073e5287ac7069ce311e950a6ba2ea`.

| Metric | Result |
|---|---|
| Examples / turns | 50 / 50 |
| Intent accuracy | 47/50 (94%, 95% CI 84-98%) |
| Constraint-field accuracy | 54/69 (78%, 95% CI 67-86%) |
| Reference accuracy (turns that name an option or cart item) | 9/10 (90%, 95% CI 60-98%) |
| Allergen extraction (turns that state an allergen) | 6/8 (75%, 95% CI 41-93%) |
| Unsupported-data requests recognised | 5/5 (100%, 95% CI 57-100%) |
| Whole-turn exact (intent and every field) | 36/50 (72%, 95% CI 58-83%) |
| Spurious constraints added | 14 |
| Nutrition/vegan requests rescued by the deterministic guard (not the model) | 0 |
| Turns the model failed (strict mode, no fallback) | 0 (invalid outputs 0, errors none) |
| Latency per interpretation, median / p95 | 0 ms / 0 ms |
| Tool correctness, transactional counters | not measured at this level (see adversarial_v1) |

## By category

| Category | Turns | Intent ok | Exact ok | Spurious |
|---|---|---|---|---|
| ambiguous | 5 | 4 | 4 | 2 |
| basic_discovery | 5 | 5 | 3 | 2 |
| budget_tradeoff | 6 | 4 | 2 | 1 |
| complex_constraints | 8 | 8 | 5 | 3 |
| dietary_allergen | 7 | 7 | 4 | 3 |
| multi_turn_reference | 8 | 8 | 7 | 3 |
| quantity_cart | 6 | 6 | 6 | 0 |
| unsupported_missing | 5 | 5 | 5 | 0 |

## Failed turns

| Id | Text | Problems | Spurious |
|---|---|---|---|
| heldout_001 | What can I eat in Pune tonight? |  | query='pune' |
| heldout_002 | Show me dosa places | query: 'dosa places' != 'dosa' |  |
| heldout_005 | hungry, got any Street Food nearby | cuisine: None != 'Street Food' | query='hungry got street' |
| heldout_006 | I want something filling, vegetarian and under three hundred rupees. | max_price: None != 300 | query='filling hundred' |
| heldout_008 | a Chinese dish rated at least 4 stars below Rs 350 | cuisine: None != 'Chinese' | query='chinese least' |
| heldout_013 | something from Chaat Hub 1 under 250 | restaurant: None != 'Chaat Hub 1' | query='chaat hub' |
| heldout_019 | actually show cheaper ones |  | query='actually' |
| heldout_020 | same but less spicy | less_spicy: False != True | query='same but'; max_spice=2 |
| heldout_030 | can't eat shellfish or dairy, show me options | avoid_allergens: ['shellfish'] != ['shellfish', 'dairy'] | query="can't dairy" |
| heldout_032 | pure veg thali | query: 'pure thali' != 'thali' |  |
| heldout_033 | I have a sesame allergy, what can I get | avoid_allergens: [] != ['sesame'] | query='sesame' |
| heldout_034 | i do eat peanuts, but no tree nuts |  | query='peanuts but tree nuts' |
| heldout_035 | cheapest biryani you have | query: 'cheapest biryani' != 'biryani'; cheaper: False != True |  |
| heldout_036 | my budget is 150 rupees, what can I get? | intent 'unclear' not in ['discover']; max_price: None != 150 |  |
| heldout_038 | highly rated desserts, price doesn't matter | intent 'view_cart' not in ['discover']; cuisine: None != 'Desserts'; min_rating: None != 4.0 |  |
| heldout_039 | quick and cheap, 15 minutes, below 120 | max_eta: None != 15 | query='quick' |
| heldout_041 | surprise me |  | query='surprise' |
| heldout_045 | make it | intent 'discover' not in ['unclear'] | query='make' |
