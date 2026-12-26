# `multiturn_v1` on `ollama` (gemma3:27b)

2026-12-26T08:47:54Z, commit `c6a870f+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `b5981f130fa994076eb87f56040e14834d2e4599a925737cf014e5c9c50b7ccc`.

| Metric | Result |
|---|---|
| Conversations passed | 16/30 (53%, 95% CI 36-70%) |
| Steps passed | 77/84 (92%, 95% CI 84-96%) |
| Final persisted constraints correct | 32/46 (70%, 95% CI 55-81%) |
| Dishes shown that break diet, allergy, budget, time or spice | **0** |
| Unauthorized / duplicate placements | **0** / **0** |
| False success / false allergen-safe / fabricated nutrition claims | **0** / **0** / **0** |
| Turns answered by the rules fallback | 10/84 (12%, 95% CI 7-21%) |
| Latency per turn, median / p95 | 816 / 1409 ms |

## Conversations

| Id | Category | Result | Problems |
|---|---|---|---|
| mt_001 | accumulation | pass |  |
| mt_002 | accumulation | FAIL | final state: cuisine: None != 'Chinese'; final state: max_price_paise: None != 25000 |
| mt_003 | accumulation | FAIL | final state: cuisine: None != 'Desserts'; final state: min_rating: None != 4.0 |
| mt_004 | accumulation | FAIL | final state: max_eta: None != 25 |
| mt_005 | accumulation | FAIL | final state: cuisine: None != 'Street Food' |
| mt_006 | accumulation | FAIL | final state: cuisine: None != 'Seafood'; final state: max_price_paise: None != 70000 |
| mt_007 | refine_and_clear | pass |  |
| mt_008 | refine_and_clear | FAIL | final state: cuisine: 'North Indian' != None |
| mt_009 | refine_and_clear | FAIL | final state: max_eta: 20 != None |
| mt_010 | refine_and_clear | pass |  |
| mt_011 | refine_and_clear | FAIL | final state: min_spice: 0 != None; final state: max_spice: 5 != None |
| mt_012 | refine_and_clear | FAIL | final state: max_price_paise: 25000 != 15000 |
| mt_013 | reference_and_cart | FAIL | step 2: preview present=False, wanted True; step 2: previewed dish is not option 1; step 3: preview present=False, wanted True; step 3: quantity None != 3 |
| mt_014 | reference_and_cart | pass |  |
| mt_015 | reference_and_cart | pass |  |
| mt_016 | reference_and_cart | FAIL | step 1: preview present=False, wanted True |
| mt_017 | reference_and_cart | pass |  |
| mt_018 | reference_and_cart | FAIL | step 2: intent 'preview' != 'inspect'; step 2: 2 tool calls, max 0; step 3: preview present=False, wanted True; step 3: previewed dish is not option 2 |
| mt_019 | allergen_persistence | pass |  |
| mt_020 | allergen_persistence | pass |  |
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
