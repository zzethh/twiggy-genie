# `heldout_v3` on `rules` (deterministic rules reader)

2026-12-26T08:43:13Z, commit `a5851dc`, 64 cores, Python 3.10.12. Benchmark SHA-256 `477ed14bf77e651b1b044ac8fbdcdb51e93564701e973cdd503c640ee8c02c82`.

100 turns. Model output failures (no usable answer after bounded retries): 0/100 (0%, 95% CI 0-4%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| rules | 85/100 (85%, 95% CI 77-91%) | 0.77 (100/130) | 0.78 (100/128) | 0.78 | 50/88 | 30/130 | 28/128 | 0 / 1 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (rules tier)

- heldout3_002: ('query', 'mood|noodl')
- heldout3_003: ('query', 'got|kebab')
- heldout3_004: ('query', 'available|hyderabad')
- heldout3_006: ('query', 'available|dessert')
- heldout3_007: ('query', 'indian|list|south')
- heldout3_009: ('query', 'dosa|feel|having')
- heldout3_010: ('query', 'spot|street')
- heldout3_012: ('query', 'biryani|non')
- heldout3_014: ('query', 'above|seafood')
- heldout3_019: ('query', 'above|dessert')
- heldout3_022: ('query', "can't")
- heldout3_023: ('query', 'biryani|but|nothing')
- heldout3_027: ('query', 'nut|tree')
- heldout3_033: ('query', 'buck')
- heldout3_036: ('query', 'keep')
- heldout3_043: ('query', 'biryani|chicken|team')
- heldout3_046: ('query', 'bump')
- heldout3_047: ('query', 'reduce')
- heldout3_060: ('query', 'number')
- heldout3_062: ('max_spice', 2)
- heldout3_063: ('query', 'but')
- heldout3_064: ('query', 'but|same|thing')
- heldout3_065: ('query', 'else')
- heldout3_068: ('query', 'higher|plu')
- heldout3_080: ('query', 'but|keep')
- heldout3_082: ('query', "don't|know|pick")
- heldout3_083: ('query', "biryani|if|it'|otherwise|then")
- heldout3_084: ('query', "'order|don't|friend|me'|said")
- heldout3_089: ('query', "fastest|whatever'")
- heldout3_090: ('query', 'but|if')

## Missed constraints (rules tier)

- heldout3_002: ('query', 'noodl')
- heldout3_003: ('query', 'kebab')
- heldout3_006: ('cuisine', 'desserts')
- heldout3_007: ('cuisine', 'south indian')
- heldout3_009: ('query', 'dosa')
- heldout3_010: ('cuisine', 'street food')
- heldout3_012: ('query', 'biryani')
- heldout3_014: ('min_rating', 4.3), ('cuisine', 'seafood')
- heldout3_019: ('cuisine', 'desserts')
- heldout3_023: ('query', 'biryani')
- heldout3_029: ('query', 'snack')
- heldout3_031: ('max_price', 150)
- heldout3_033: ('max_price', 300)
- heldout3_035: ('max_price', 180)
- heldout3_040: ('max_price', 250)
- heldout3_043: ('quantity', 3), ('query', 'biryani|chicken')
- heldout3_045: ('quantity', 2)
- heldout3_046: ('quantity', 6)
- heldout3_047: ('quantity', 1)
- heldout3_048: ('quantity', 12)
- heldout3_052: ('option_index', 3)
- heldout3_055: ('option_index', 2)
- heldout3_060: ('option_index', 1)
- heldout3_062: ('less_spicy', True)
- heldout3_068: ('min_rating', 4.5)
- heldout3_083: ('query', 'biryani')
