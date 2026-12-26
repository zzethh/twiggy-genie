# `constraints_v1` on `ollama` (gemma3:27b)

2026-12-26T10:37:08Z, commit `e4b0c1e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `3f21f99349591d084e0532b7cf743d0c060d3ffccfa258347444a9d7f74f0873`.

63 turns. Model output failures (no usable answer after bounded retries): 0/63 (0%, 95% CI 0-6%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 54/63 (86%, 95% CI 75-92%) | 0.71 (100/141) | 0.82 (100/122) | 0.76 | 37/63 | 41/141 | 22/122 | 729 / 1540 ms |
| validated | 54/63 (86%, 95% CI 75-92%) | 0.82 (113/137) | 0.93 (113/122) | 0.87 | 44/63 | 24/137 | 9/122 | 729 / 1540 ms |
| production | 54/63 (86%, 95% CI 75-92%) | 0.82 (113/137) | 0.93 (113/122) | 0.87 | 44/63 | 24/137 | 9/122 | 729 / 1540 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- constraint_008: ('allergen', 'almonds'), ('allergen', 'cashews')
- constraint_011: ('veg_only', True)
- constraint_012: ('veg_only', True)
- constraint_013: ('min_spice', 1)
- constraint_016: ('max_spice', 3), ('min_spice', 1)
- constraint_017: ('less_spicy', True)
- constraint_018: ('min_spice', 4), ('max_spice', 5)
- constraint_019: ('max_spice', 5)
- constraint_020: ('min_spice', 4), ('max_spice', 5)
- constraint_038: ('clear', 'query')
- constraint_041: ('clear', 'max_eta')
- constraint_047: ('allergen', 'mutton'), ('allergen', 'chicken')
- constraint_048: ('min_spice', 1)
- constraint_053: ('restaurant', 'chaat hub')
- constraint_055: ('min_spice', 1)
- constraint_056: ('max_spice', 5)
- constraint_060: ('min_spice', 0), ('max_spice', 0)
- constraint_063: ('min_spice', 1)

## Missed constraints (validated tier)

- constraint_016: ('max_spice', 2)
- constraint_017: ('max_spice', 2)
- constraint_018: ('min_spice', 3)
- constraint_019: ('min_spice', 4)
- constraint_020: ('min_spice', 3)
- constraint_052: ('cheaper', True), ('cuisine', 'healthy')
- constraint_053: ('restaurant', 'chaat hub 1')
- constraint_060: ('max_spice', 2)
