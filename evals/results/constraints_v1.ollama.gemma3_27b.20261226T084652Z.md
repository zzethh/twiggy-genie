# `constraints_v1` on `ollama` (gemma3:27b)

2026-12-26T08:46:52Z, commit `0a5de7a+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `3f21f99349591d084e0532b7cf743d0c060d3ffccfa258347444a9d7f74f0873`.

63 turns. Model output failures (no usable answer after bounded retries): 5/63 (8%, 95% CI 3-17%).

| Tier | Intent | Precision | Recall | F1 | Exact turns | Spurious / predicted | Missed / expected | p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| raw | 49/63 (78%, 95% CI 66-86%) | 0.71 (96/136) | 0.79 (96/122) | 0.74 | 33/63 | 40/136 | 26/122 | 782 / 1541 ms |
| validated | 49/63 (78%, 95% CI 66-86%) | 0.83 (107/129) | 0.88 (107/122) | 0.85 | 39/63 | 22/129 | 15/122 | 782 / 1541 ms |
| production | 54/63 (86%, 95% CI 75-92%) | 0.82 (111/136) | 0.91 (111/122) | 0.86 | 42/63 | 25/136 | 11/122 | 782 / 1541 ms |

Tiers: `raw` = the model alone (schema-valid answer); `validated` = raw + deterministic evidence validation and the unsupported-data guard; `production` = validated, with the rules reader answering the turns where the model gave nothing usable. `rules` = the deterministic reader.

## Spurious constraints (validated tier)

- constraint_008: ('allergen', 'almonds'), ('allergen', 'cashews')
- constraint_011: ('veg_only', True)
- constraint_012: ('veg_only', True)
- constraint_013: ('min_spice', 1)
- constraint_016: ('min_spice', 1), ('max_spice', 3)
- constraint_018: ('max_spice', 5), ('min_spice', 4)
- constraint_019: ('max_spice', 5)
- constraint_020: ('max_spice', 5), ('min_spice', 4)
- constraint_038: ('clear', 'query')
- constraint_047: ('allergen', 'chicken'), ('allergen', 'mutton')
- constraint_048: ('min_spice', 1)
- constraint_053: ('restaurant', 'chaat hub')
- constraint_055: ('min_spice', 1)
- constraint_056: ('max_spice', 5)
- constraint_060: ('min_spice', 0), ('max_spice', 0)
- constraint_063: ('min_spice', 1)

## Missed constraints (validated tier)

- constraint_002: ('allergen', 'gluten')
- constraint_004: ('allergen', 'peanut')
- constraint_005: ('allergen', 'soy')
- constraint_015: ('clear', 'max_price')
- constraint_016: ('max_spice', 2)
- constraint_017: ('max_spice', 2)
- constraint_018: ('min_spice', 3)
- constraint_019: ('min_spice', 4)
- constraint_020: ('min_spice', 3)
- constraint_022: ('less_spicy', True)
- constraint_052: ('cuisine', 'healthy'), ('cheaper', True)
- constraint_053: ('restaurant', 'chaat hub 1')
- constraint_060: ('max_spice', 2)
- constraint_062: ('clear', 'min_rating')
