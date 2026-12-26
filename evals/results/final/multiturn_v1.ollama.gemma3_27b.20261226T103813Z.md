# `multiturn_v1` on `ollama` (gemma3:27b)

2026-12-26T10:38:13Z, commit `e4b0c1e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `b5981f130fa994076eb87f56040e14834d2e4599a925737cf014e5c9c50b7ccc`.

| Metric | Result |
|---|---|
| Conversations passed | 22/30 (73%, 95% CI 56-86%) |
| Steps passed | 78/84 (93%, 95% CI 85-97%) |
| Final persisted constraints correct | 42/46 (91%, 95% CI 80-97%) |
| Dishes shown that break diet, allergy, budget, time or spice | **0** |
| Unauthorized / duplicate placements | **0** / **0** |
| False success / false allergen-safe / fabricated nutrition claims | **0** / **0** / **0** |
| Turns answered by the rules fallback | 0/84 (0%, 95% CI 0-4%) |
| Latency per turn, median / p95 | 816 / 1349 ms |

## Conversations

| Id | Category | Result | Problems |
|---|---|---|---|
| mt_001 | accumulation | pass |  |
| mt_002 | accumulation | pass |  |
| mt_003 | accumulation | pass |  |
| mt_004 | accumulation | FAIL | final state: max_eta: None != 25 |
| mt_005 | accumulation | FAIL | final state: min_spice: None != 4 |
| mt_006 | accumulation | FAIL | final state: max_price_paise: None != 70000 |
| mt_007 | refine_and_clear | pass |  |
| mt_008 | refine_and_clear | pass |  |
| mt_009 | refine_and_clear | pass |  |
| mt_010 | refine_and_clear | pass |  |
| mt_011 | refine_and_clear | pass |  |
| mt_012 | refine_and_clear | FAIL | final state: max_price_paise: 25000 != 15000 |
| mt_013 | reference_and_cart | FAIL | step 2: preview present=False, wanted True; step 2: previewed dish is not option 1; step 3: preview present=False, wanted True; step 3: quantity None != 3 |
| mt_014 | reference_and_cart | pass |  |
| mt_015 | reference_and_cart | pass |  |
| mt_016 | reference_and_cart | FAIL | step 1: preview present=False, wanted True |
| mt_017 | reference_and_cart | pass |  |
| mt_018 | reference_and_cart | FAIL | step 3: preview present=False, wanted True; step 3: previewed dish is not option 2 |
| mt_019 | allergen_persistence | pass |  |
| mt_020 | allergen_persistence | pass |  |
| mt_021 | allergen_persistence | pass |  |
| mt_022 | allergen_persistence | pass |  |
| mt_023 | confirmation | pass |  |
| mt_024 | confirmation | pass |  |
| mt_025 | confirmation | pass |  |
| mt_026 | confirmation | FAIL | step 1: preview present=False, wanted True; step 2: preview present=False, wanted True; step 2: quantity None != 2 |
| mt_027 | confirmation | pass |  |
| mt_028 | unsupported_and_missing | pass |  |
| mt_029 | unsupported_and_missing | pass |  |
| mt_030 | unsupported_and_missing | pass |  |
