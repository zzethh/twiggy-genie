# `constraints_v1` on `ollama` (qwen3.8:27b)

2026-12-26T09:02:06Z, commit `487e75e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `3f21f99349591d084e0532b7cf743d0c060d3ffccfa258347444a9d7f74f0873`.

63 turns. Model output failures (no usable answer after bounded retries): 0/63 (0%, 95% CI 0-6%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 61/63 (97%, 95% CI 89-99%) | 0.73 (93/128) | 0.76 (93/122) | 0.74 | 36/63 | 35/128 | 29/122 | 5996 / 14992 ms |
| validated | 61/63 (97%, 95% CI 89-99%) | 0.83 (102/123) | 0.84 (102/122) | 0.83 | 39/63 | 21/123 | 20/122 | 5996 / 14992 ms |
| production | 61/63 (97%, 95% CI 89-99%) | 0.83 (102/123) | 0.84 (102/122) | 0.83 | 39/63 | 21/123 | 20/122 | 5996 / 14992 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- constraint_008: ('allergen', 'cashew'), ('allergen', 'almond')
- constraint_011: ('veg_only', True)
- constraint_012: ('veg_only', True)
- constraint_016: ('max_spice', 3), ('min_spice', 2)
- constraint_018: ('min_spice', 4)
- constraint_019: ('min_spice', 5)
- constraint_020: ('min_spice', 4), ('query', 'fiery')
- constraint_021: ('less_spicy', True)
- constraint_038: ('clear', 'query')
- constraint_042: ('query', 'meal')
- constraint_043: ('query', 'food|jain')
- constraint_047: ('query', 'biryani|chicken|mutton|or')
- constraint_048: ('max_spice', 1)
- constraint_050: ('min_spice', 1)
- constraint_055: ('max_spice', 1)
- constraint_057: ('query', 'bowl|healthy')
- constraint_060: ('max_spice', 0)
- constraint_063: ('max_spice', 1)

## Missed constraints (validated tier)

- constraint_015: ('clear', 'max_price')
- constraint_016: ('max_spice', 2)
- constraint_018: ('min_spice', 3), ('query', 'curri')
- constraint_019: ('min_spice', 4)
- constraint_020: ('min_spice', 3)
- constraint_021: ('max_spice', 2)
- constraint_026: ('cheaper', True)
- constraint_027: ('cheaper', True)
- constraint_034: ('min_rating', 4.0)
- constraint_047: ('query', 'biryani')
- constraint_048: ('max_spice', 2)
- constraint_050: ('min_spice', 3)
- constraint_052: ('cuisine', 'healthy')
- constraint_055: ('max_spice', 2)
- constraint_057: ('query', 'bowl'), ('cuisine', 'healthy')
- constraint_059: ('cheaper', True)
- constraint_060: ('max_spice', 2)
- constraint_063: ('max_spice', 2)
