# `heldout_v3` on `ollama` (gemma3:27b)

2026-12-26T10:35:45Z, commit `e4b0c1e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `477ed14bf77e651b1b044ac8fbdcdb51e93564701e973cdd503c640ee8c02c82`.

100 turns. Model output failures (no usable answer after bounded retries): 0/100 (0%, 95% CI 0-4%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 82/100 (82%, 95% CI 73-88%) | 0.83 (111/134) | 0.87 (111/128) | 0.85 | 66/88 | 23/134 | 17/128 | 567 / 1242 ms |
| validated | 86/100 (86%, 95% CI 78-91%) | 0.92 (122/133) | 0.95 (122/128) | 0.93 | 78/88 | 11/133 | 6/128 | 567 / 1242 ms |
| production | 86/100 (86%, 95% CI 78-91%) | 0.92 (122/133) | 0.95 (122/128) | 0.93 | 78/88 | 11/133 | 6/128 | 567 / 1242 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- heldout3_008: ('query', 'seafood')
- heldout3_012: ('max_spice', 5)
- heldout3_014: ('min_spice', 1), ('query', 'dish|seafood')
- heldout3_016: ('query', 'breakfast'), ('max_spice', 0), ('min_spice', 0)
- heldout3_018: ('max_spice', 5)
- heldout3_027: ('less_spicy', True)
- heldout3_049: ('query', 'biryani|veg')
- heldout3_084: ('query', 'everything')

## Missed constraints (validated tier)

- heldout3_014: ('cuisine', 'seafood')
- heldout3_016: ('max_spice', 2)
- heldout3_024: ('cuisine', 'seafood')
- heldout3_027: ('max_spice', 2)
- heldout3_049: ('query', 'biryani')
- heldout3_060: ('option_index', 1)
