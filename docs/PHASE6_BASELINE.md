# Phase 6 baseline (HEAD `0840747`, tags `v0.4.0`, `v1.0.0-rc1`)

Run at the start of Phase 6 before any change. `main` == `origin/main`, clean working tree.

| Check | Command | Result |
|---|---|---|
| Backend | `cd backend && ../.venv/bin/python -m pytest -q -p no:cacheprovider` | 403 passed, 0 failed, 0 skipped (188 s) |
| Frontend type-check / Vitest / build | `npx tsc --noEmit`, `npm test`, `npm run build` | clean / 62 passed / JS 313.57 kB |
| Playwright (+axe) | `npm run test:e2e` | 10 passed |
| Legacy evaluation (rules) | `python evals/runner.py` | 40/40 intents, 18/18 scenarios, 0 unauthorized, 0 duplicate |
| Frozen benchmarks | `python evals/validate_benchmarks.py` | valid, unchanged |
| Demo prompts | `python evals/runner.py --suite demo` | 6/6 |
| GitHub Actions run on `0840747` (public API, no login) | run 51918622905 | success: secrets, deploy-config (compose validation and `docker build`), backend, evaluation, frontend, browser |

No discrepancy with the Phase 5 report. One correction to Phase 5: its report said CI had not run; it had, and passed (this phase found out by reading the public Actions API).

## Environment
Linux 6.8 (NVIDIA), 64 cores, 251 GB RAM, Python 3.10.12, Node 22.12.0, SQLAlchemy 2.0.59, FastAPI 0.162.5, Alembic 1.20.1 (present in the venv, not yet in requirements), embedded PostgreSQL via `pgserver` for tests, Ollama running with `gemma3:27b` and `qwen3.8:27b`.

## Blocked locally
- **Docker daemon:** `docker version` shows the 25.0.3 client; `/var/run/docker.sock` is `root:docker` and this user is not in the `docker` group; `sudo` requires a password. Rootless Docker was attempted in user space (`dockerd-rootless.sh`) and fails with `newuidmap: executable file not found`; installing `uidmap` needs root. Status: **BLOCKED** for local container execution. Container evidence in this phase can therefore come only from GitHub-hosted runners (they have Docker).
- **GitHub CLI:** not authenticated. Pushing works over SSH; Actions results are read through the public REST API.
