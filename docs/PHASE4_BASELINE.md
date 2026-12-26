# Phase 4 baseline (tag `v0.4.0`, commit `b53da19`)

Re-verified at the start of Phase 5 on the same commit, clean working tree.

| Check | Result |
|---|---|
| Backend tests (`pytest -q`) | 365 passed, 0 failed, 0 skipped |
| Frontend type-check / Vitest / build | clean / 62 passed / ok (JS 313.57 kB, 96.10 kB gzip) |
| Playwright (incl. 2 axe audits) | 10 passed |
| Rules evaluation | 40/40 sample intents, 18/18 scenarios (`evals/results/rules.md`) |
| Docker image build/run | NOT RUN (daemon socket permission denied) |
| Live model | NOT RUN at Phase 4 |

Known limitations at this baseline: in-memory sessions and rate limits (one worker), no migrations, token kept in browser memory,
no nutrition/vegan fields in the dataset, the 100% accuracy on the dev and held-out interpretation sets is not independent
evidence (the first held-out run scored 85% intent / 88% constraint before five reader fixes).

Environment: Python 3.10, Node 22.12, 1x/3x RTX A6000 (49 GB each) visible, 251 GB RAM, Ollama server running locally.
