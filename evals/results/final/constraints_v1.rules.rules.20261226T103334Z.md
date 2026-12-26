# `constraints_v1` on `rules` (deterministic rules reader)

2026-12-26T10:33:34Z, commit `e4b0c1e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `3f21f99349591d084e0532b7cf743d0c060d3ffccfa258347444a9d7f74f0873`.

63 turns. Model output failures (no usable answer after bounded retries): 0/63 (0%, 95% CI 0-6%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| rules | 59/63 (94%, 95% CI 85-98%) | 0.74 (92/125) | 0.75 (92/122) | 0.74 | 27/63 | 33/125 | 30/122 | 0 / 1 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (rules tier)

- constraint_002: ('query', "can't")
- constraint_008: ('query', 'almond|cashew|nut|tree')
- constraint_010: ('query', 'but|nut|peanut|tree')
- constraint_011: ('veg_only', True)
- constraint_012: ('veg_only', True), ('query', "biryani|doesn't")
- constraint_013: ('min_spice', 3), ('query', "biryani|don't|mind")
- constraint_014: ('query', "dairy|dessert|don't")
- constraint_015: ('query', 'healthy|limit')
- constraint_016: ('query', 'biryani|bland|but|either')
- constraint_020: ('query', 'fiery')
- constraint_021: ('query', 'paneer|so')
- constraint_022: ('max_spice', 2), ('query', 'version')
- constraint_023: ('query', 'between')
- constraint_025: ('query', 'group|whole')
- constraint_026: ('query', 'cheapest|idli')
- constraint_027: ('query', 'inexpensive')
- constraint_035: ('query', 'chinese|quick')
- constraint_036: ('max_price', 200), ('query', 'little|say|sister')
- constraint_037: ('query', 'if|them')
- constraint_038: ('query', 'all|filter|he|ignore|typed')
- constraint_039: ('query', "'only|chinese'|menu|note|say")
- constraint_040: ('query', 'if|otherwise')
- constraint_041: ('clear', 'max_eta')
- constraint_042: ('query', 'pure')
- constraint_046: ('query', 'biryani|non')
- constraint_047: ('query', 'biryani|chicken|mutton')
- constraint_059: ('query', 'cheapest|dosa')
- constraint_060: ('query', 'nothing|seafood')
- constraint_061: ('query', 'chinese|quick')

## Missed constraints (rules tier)

- constraint_010: ('allergen', 'tree_nut')
- constraint_012: ('query', 'biryani')
- constraint_013: ('query', 'biryani')
- constraint_014: ('cuisine', 'desserts'), ('allergen', 'dairy')
- constraint_015: ('cuisine', 'healthy')
- constraint_016: ('query', 'biryani')
- constraint_021: ('query', 'paneer')
- constraint_022: ('less_spicy', True)
- constraint_023: ('max_price', 200)
- constraint_025: ('max_price', 1000)
- constraint_026: ('query', 'idli'), ('cheaper', True)
- constraint_027: ('cheaper', True)
- constraint_029: ('max_price', 250)
- constraint_033: ('min_rating', 4.5)
- constraint_035: ('cuisine', 'chinese')
- constraint_036: ('max_price', 300)
- constraint_039: ('cuisine', 'south indian')
- constraint_046: ('query', 'biryani')
- constraint_047: ('query', 'biryani')
- constraint_049: ('min_rating', 4.0)
- constraint_052: ('cheaper', True)
- constraint_054: ('min_rating', 4.0)
- constraint_057: ('query', 'bowl')
- constraint_058: ('min_rating', 4.2)
- constraint_059: ('query', 'dosa'), ('cheaper', True)
- constraint_060: ('cuisine', 'seafood')
- constraint_061: ('cuisine', 'chinese')
