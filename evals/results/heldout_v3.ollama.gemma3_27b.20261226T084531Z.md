# `heldout_v3` on `ollama` (gemma3:27b)

2026-12-26T08:45:31Z, commit `0a5de7a+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `477ed14bf77e651b1b044ac8fbdcdb51e93564701e973cdd503c640ee8c02c82`.

100 turns. Model output failures (no usable answer after bounded retries): 10/100 (10%, 95% CI 6-17%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 73/100 (73%, 95% CI 64-81%) | 0.81 (101/124) | 0.79 (101/128) | 0.80 | 57/88 | 23/124 | 27/128 | 587 / 1370 ms |
| validated | 74/100 (74%, 95% CI 65-82%) | 0.89 (109/122) | 0.85 (109/128) | 0.87 | 66/88 | 13/122 | 19/128 | 587 / 1370 ms |
| production | 83/100 (83%, 95% CI 74-89%) | 0.89 (118/132) | 0.92 (118/128) | 0.91 | 74/88 | 14/132 | 10/128 | 587 / 1370 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- heldout3_008: ('query', 'seafood')
- heldout3_012: ('max_spice', 5)
- heldout3_014: ('query', 'dish|seafood'), ('min_spice', 1)
- heldout3_016: ('max_spice', 0), ('query', 'breakfast'), ('min_spice', 0)
- heldout3_018: ('max_spice', 5)
- heldout3_027: ('less_spicy', True)
- heldout3_049: ('query', 'biryani|veg')
- heldout3_076: ('max_spice', 5), ('min_spice', 0)
- heldout3_084: ('query', 'everything')

## Missed constraints (validated tier)

- heldout3_014: ('cuisine', 'seafood')
- heldout3_016: ('max_spice', 2)
- heldout3_021: ('allergen', 'peanut')
- heldout3_024: ('cuisine', 'seafood')
- heldout3_027: ('max_spice', 2)
- heldout3_049: ('query', 'biryani')
- heldout3_060: ('option_index', 1)
- heldout3_061: ('cheaper', True)
- heldout3_062: ('less_spicy', True)
- heldout3_070: ('cheaper', True)
- heldout3_071: ('clear', 'max_price')
- heldout3_072: ('clear', 'max_price')
- heldout3_073: ('clear', 'cuisine')
- heldout3_074: ('clear', 'min_rating')
- heldout3_075: ('clear', 'max_eta')
- heldout3_076: ('clear', 'spice')
- heldout3_077: ('clear', 'max_eta')
- heldout3_079: ('clear', 'min_rating'), ('clear', 'max_price')
