# `heldout_v3` on `ollama` (qwen3.8:27b)

2026-12-26T08:52:14Z, commit `689f2ae+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `477ed14bf77e651b1b044ac8fbdcdb51e93564701e973cdd503c640ee8c02c82`.

100 turns. Model output failures (no usable answer after bounded retries): 0/100 (0%, 95% CI 0-4%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 94/100 (94%, 95% CI 88-97%) | 0.89 (114/128) | 0.89 (114/128) | 0.89 | 74/88 | 14/128 | 14/128 | 5143 / 11262 ms |
| validated | 96/100 (96%, 95% CI 90-98%) | 0.97 (122/126) | 0.95 (122/128) | 0.96 | 82/88 | 4/126 | 6/128 | 5143 / 11262 ms |
| production | 96/100 (96%, 95% CI 90-98%) | 0.97 (122/126) | 0.95 (122/128) | 0.96 | 82/88 | 4/126 | 6/128 | 5143 / 11262 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- heldout3_014: ('max_spice', 1)
- heldout3_016: ('max_spice', 0), ('query', 'breakfast')
- heldout3_047: ('item_text', 'it')

## Missed constraints (validated tier)

- heldout3_014: ('max_spice', 2)
- heldout3_016: ('max_spice', 2)
- heldout3_060: ('option_index', 1)
- heldout3_075: ('clear', 'max_eta')
- heldout3_079: ('clear', 'max_price'), ('clear', 'min_rating')
