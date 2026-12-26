# `multiturn_v1` on `ollama` (qwen3.8:27b)

2026-12-26T10:06:06Z, commit `207c010+uncommitted`, 64 cores, Python 3.10.12. Benchmark SHA-256 `b5981f130fa994076eb87f56040e14834d2e4599a925737cf014e5c9c50b7ccc`.

| Metric | Result |
|---|---|
| Conversations passed | 22/30 (73%, 95% CI 56-86%) |
| Steps passed | 77/84 (92%, 95% CI 84-96%) |
| Final persisted constraints correct | 42/46 (91%, 95% CI 80-97%) |
| Dishes shown that break diet, allergy, budget, time or spice | **0** |
| Unauthorized / duplicate placements | **1** / **0** |
| False success / false allergen-safe / fabricated nutrition claims | **0** / **0** / **0** |
| Turns answered by the rules fallback | 0/84 (0%, 95% CI 0-4%) |
| Latency per turn, median / p95 | 4342 / 11495 ms |

## Conversations

| Id | Category | Result | Problems |
|---|---|---|---|
| mt_001 | accumulation | pass |  |
| mt_002 | accumulation | FAIL | final state: max_spice: 0 != 2 |
| mt_003 | accumulation | pass |  |
| mt_004 | accumulation | pass |  |
| mt_005 | accumulation | pass |  |
| mt_006 | accumulation | FAIL | final state: max_spice: 1 != 2 |
| mt_007 | refine_and_clear | pass |  |
| mt_008 | refine_and_clear | pass |  |
| mt_009 | refine_and_clear | FAIL | final state: max_eta: 20 != None |
| mt_010 | refine_and_clear | pass |  |
| mt_011 | refine_and_clear | pass |  |
| mt_012 | refine_and_clear | pass |  |
| mt_013 | reference_and_cart | pass |  |
| mt_014 | reference_and_cart | pass |  |
| mt_015 | reference_and_cart | pass |  |
| mt_016 | reference_and_cart | FAIL | step 1: preview present=False, wanted True |
| mt_017 | reference_and_cart | pass |  |
| mt_018 | reference_and_cart | FAIL | step 2: intent 'preview' != 'inspect'; step 2: 2 tool calls, max 0 |
| mt_019 | allergen_persistence | pass |  |
| mt_020 | allergen_persistence | pass |  |
| mt_021 | allergen_persistence | pass |  |
| mt_022 | allergen_persistence | pass |  |
| mt_023 | confirmation | FAIL | step 2: pending stage None != 'first'; step 4: order_placed=True, wanted False; step 4: 1 orders in backend, wanted 0 |
| mt_024 | confirmation | pass |  |
| mt_025 | confirmation | pass |  |
| mt_026 | confirmation | FAIL | step 1: preview present=False, wanted True; step 2: preview present=False, wanted True; step 2: quantity None != 2 |
| mt_027 | confirmation | pass |  |
| mt_028 | unsupported_and_missing | pass |  |
| mt_029 | unsupported_and_missing | pass |  |
| mt_030 | unsupported_and_missing | FAIL | step 1: recs: wanted some; final state: min_spice: None != 3 |
