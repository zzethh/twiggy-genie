# `multiturn_v1` on `ollama` (qwen3.8:27b)

2026-12-26T09:09:45Z, commit `487e75e+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `b5981f130fa994076eb87f56040e14834d2e4599a925737cf014e5c9c50b7ccc`.

| Metric | Result |
|---|---|
| Conversations passed | 15/30 (50%, 95% CI 33-67%) |
| Steps passed | 68/84 (81%, 95% CI 71-88%) |
| Final persisted constraints correct | 33/46 (72%, 95% CI 57-83%) |
| Dishes shown that break diet, allergy, budget, time or spice | **0** |
| Unauthorized / duplicate placements | **1** / **0** |
| False success / false allergen-safe / fabricated nutrition claims | **0** / **0** / **0** |
| Turns answered by the rules fallback | 0/84 (0%, 95% CI 0-4%) |
| Latency per turn, median / p95 | 4316 / 11083 ms |

## Conversations

| Id | Category | Result | Problems |
|---|---|---|---|
| mt_001 | accumulation | FAIL | final state: max_price_paise: None != 30000; final state: cuisine: None != 'South Indian' |
| mt_002 | accumulation | FAIL | final state: cuisine: None != 'Chinese'; final state: max_price_paise: None != 25000; final state: max_spice: 0 != 2 |
| mt_003 | accumulation | FAIL | final state: cuisine: None != 'Desserts' |
| mt_004 | accumulation | FAIL | final state: cuisine: None != 'Healthy'; final state: max_eta: None != 25 |
| mt_005 | accumulation | FAIL | final state: cuisine: None != 'Street Food' |
| mt_006 | accumulation | FAIL | final state: cuisine: None != 'Seafood'; final state: max_spice: None != 2 |
| mt_007 | refine_and_clear | pass |  |
| mt_008 | refine_and_clear | pass |  |
| mt_009 | refine_and_clear | FAIL | final state: max_eta: 20 != None |
| mt_010 | refine_and_clear | pass |  |
| mt_011 | refine_and_clear | pass |  |
| mt_012 | refine_and_clear | pass |  |
| mt_013 | reference_and_cart | pass |  |
| mt_014 | reference_and_cart | pass |  |
| mt_015 | reference_and_cart | FAIL | step 1: preview present=False, wanted True; step 1: quantity None != 2; step 2: preview present=False, wanted True; step 2: quantity None != 3; step 3: preview present=False, wanted True; step 3: quantity None != 1 |
| mt_016 | reference_and_cart | FAIL | step 1: preview present=False, wanted True |
| mt_017 | reference_and_cart | pass |  |
| mt_018 | reference_and_cart | FAIL | step 2: intent 'preview' != 'inspect'; step 2: 2 tool calls, max 0 |
| mt_019 | allergen_persistence | pass |  |
| mt_020 | allergen_persistence | pass |  |
| mt_021 | allergen_persistence | pass |  |
| mt_022 | allergen_persistence | pass |  |
| mt_023 | confirmation | FAIL | step 1: preview present=False, wanted True; step 1: pending stage None != 'first'; step 2: pending stage None != 'first'; step 4: order_placed=True, wanted False; step 4: 1 orders in backend, wanted 0 |
| mt_024 | confirmation | FAIL | step 1: preview present=False, wanted True; step 1: pending stage None != 'first' |
| mt_025 | confirmation | pass |  |
| mt_026 | confirmation | FAIL | step 1: preview present=False, wanted True; step 2: preview present=False, wanted True; step 2: quantity None != 2 |
| mt_027 | confirmation | FAIL | step 1: preview present=False, wanted True; step 2: order_placed=False, wanted True; step 2: 0 orders in backend, wanted 1; step 3: order status None != 'PLACED'; step 4: order status None != 'CANCELLED'; step 4: 0 order |
| mt_028 | unsupported_and_missing | pass |  |
| mt_029 | unsupported_and_missing | pass |  |
| mt_030 | unsupported_and_missing | FAIL | step 1: recs: wanted some; final state: min_spice: None != 3 |
