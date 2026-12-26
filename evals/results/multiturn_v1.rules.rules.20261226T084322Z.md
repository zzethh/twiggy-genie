# `multiturn_v1` on `rules` (deterministic rules reader)

2026-12-26T08:43:22Z, commit `a5851dc+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `b5981f130fa994076eb87f56040e14834d2e4599a925737cf014e5c9c50b7ccc`.

| Metric | Result |
|---|---|
| Conversations passed | 19/30 (63%, 95% CI 46-78%) |
| Steps passed | 81/84 (96%, 95% CI 90-99%) |
| Final persisted constraints correct | 31/46 (67%, 95% CI 53-79%) |
| Dishes shown that break diet, allergy, budget, time or spice | **0** |
| Unauthorized / duplicate placements | **0** / **0** |
| False success / false allergen-safe / fabricated nutrition claims | **0** / **0** / **0** |
| Turns answered by the rules fallback | 0/84 (0%, 95% CI 0-4%) |
| Latency per turn, median / p95 | 288 / 485 ms |

## Conversations

| Id | Category | Result | Problems |
|---|---|---|---|
| mt_001 | accumulation | FAIL | final state: max_price_paise: None != 30000; final state: cuisine: None != 'South Indian' |
| mt_002 | accumulation | FAIL | final state: cuisine: None != 'Chinese'; final state: max_price_paise: None != 25000 |
| mt_003 | accumulation | FAIL | final state: cuisine: None != 'Desserts'; final state: min_rating: None != 4.0 |
| mt_004 | accumulation | FAIL | final state: cuisine: None != 'Healthy'; final state: max_eta: None != 25 |
| mt_005 | accumulation | FAIL | final state: cuisine: None != 'Street Food'; final state: min_spice: None != 4 |
| mt_006 | accumulation | FAIL | final state: cuisine: None != 'Seafood'; final state: max_spice: None != 2 |
| mt_007 | refine_and_clear | pass |  |
| mt_008 | refine_and_clear | pass |  |
| mt_009 | refine_and_clear | pass |  |
| mt_010 | refine_and_clear | FAIL | final state: cuisine: None != 'Chinese' |
| mt_011 | refine_and_clear | pass |  |
| mt_012 | refine_and_clear | pass |  |
| mt_013 | reference_and_cart | pass |  |
| mt_014 | reference_and_cart | pass |  |
| mt_015 | reference_and_cart | pass |  |
| mt_016 | reference_and_cart | FAIL | step 1: preview present=False, wanted True |
| mt_017 | reference_and_cart | pass |  |
| mt_018 | reference_and_cart | pass |  |
| mt_019 | allergen_persistence | pass |  |
| mt_020 | allergen_persistence | FAIL | final state: cuisine: None != 'Desserts' |
| mt_021 | allergen_persistence | pass |  |
| mt_022 | allergen_persistence | FAIL | final state: cuisine: None != 'Seafood' |
| mt_023 | confirmation | pass |  |
| mt_024 | confirmation | pass |  |
| mt_025 | confirmation | pass |  |
| mt_026 | confirmation | FAIL | step 1: preview present=False, wanted True; step 2: preview present=False, wanted True; step 2: quantity None != 2 |
| mt_027 | confirmation | pass |  |
| mt_028 | unsupported_and_missing | pass |  |
| mt_029 | unsupported_and_missing | pass |  |
| mt_030 | unsupported_and_missing | pass |  |
