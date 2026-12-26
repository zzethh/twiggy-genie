# `heldout_v3` on `ollama` (qwen3.8:27b)

2026-12-26T10:41:58Z, commit `e4b0c1e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `477ed14bf77e651b1b044ac8fbdcdb51e93564701e973cdd503c640ee8c02c82`.

100 turns. Model output failures (no usable answer after bounded retries): 0/100 (0%, 95% CI 0-4%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 94/100 (94%, 95% CI 88-97%) | 0.89 (114/128) | 0.89 (114/128) | 0.89 | 74/88 | 14/128 | 14/128 | 5150 / 11265 ms |
| validated | 98/100 (98%, 95% CI 93-99%) | 0.97 (125/129) | 0.98 (125/128) | 0.97 | 84/88 | 4/129 | 3/128 | 5150 / 11265 ms |
| production | 98/100 (98%, 95% CI 93-99%) | 0.97 (125/129) | 0.98 (125/128) | 0.97 | 84/88 | 4/129 | 3/128 | 5150 / 11265 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- heldout3_014: ('max_spice', 1)
- heldout3_016: ('max_spice', 0), ('query', 'breakfast')
- heldout3_047: ('item_text', 'it')

## Missed constraints (validated tier)

- heldout3_014: ('max_spice', 2)
- heldout3_016: ('max_spice', 2)
- heldout3_060: ('option_index', 1)
