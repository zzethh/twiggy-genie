# Release checklist

| Gate | Evidence | Status |
|---|---|---|
| Baseline | `docs/PHASE6_BASELINE.md` (403 backend, 62 Vitest, 10 Playwright re-run at the start) | PASS |
| Backend | 506 passed, 0 failed, 0 skipped (local, final code); GitHub Actions `backend` job green | PASS |
| Frontend | tsc clean, 62 Vitest, build ok (JS 314.72 kB / 96.35 kB gzip) | PASS |
| Browser | Playwright 10 passed locally with the new live-cart panel; CI `browser` job green on the previous commit | PASS (CI for the newest commit: see below) |
| Database | Alembic: fresh to head with no drift, Phase 5 upgrade with data kept, downgrade/re-upgrade, production refuses a stale schema (6 tests) + CI `postgres-service` against a real Postgres 16 service | PASS |
| Session safety | `test_sessions_pg.py` (14): restart recovery, expiry/cleanup, isolation, concurrent and busy turns | PASS |
| Transaction safety | 12 simultaneous "yes" -> 1 order; 20 users at once -> 20 orders; `adversarial_v1/v2`: 0 unauthorized/duplicate placements, 0 false success claims (evaluated scenarios only) | PASS |
| Security | no known vulnerabilities in the full resolved Python tree or npm; no secrets in tree or history; fail-closed production config; trusted-proxy model tested incl. through Caddy in CI. Open items: docs/SECURITY.md "Known gaps" (no lockout/reset, process-local limits, demo endpoint open when enabled) | PASS with documented gaps |
| Docker | image build, `compose up --wait`, smoke, app restart, down/up with volume, HTTPS through Caddy, spoofed-header test, log hygiene: GitHub Actions job `docker`, **PASS on a GitHub-hosted runner** (run links below). Local daemon: BLOCKED | PASS (CI) |
| Integration | `deploy/smoke.py` 25 checks in CI `docker`, `postgres-service` | PASS (CI) |
| CI | GitHub Actions, all jobs green: run 51924887893 (commit 20d7e26) and run 51929526756 (commit adb48b3) | PASS for those commits |
| Documentation | README, ARCHITECTURE (diagram, data model, trade-offs), DEPLOYMENT, OPERATIONS, SECURITY, EVALUATION, DEMO_SCRIPT, SUBMISSION_CHECKLIST, AI_USAGE | PASS |
| Evaluation | frozen independent suites with checksums, scored once before any fix, fixes and re-runs labelled as tuned (EVALUATION.md) | PASS |
| **Public deployment** | none yet | **BLOCKED** (needs your Neon and Hugging Face accounts, docs/PUBLIC_DEPLOY.md) |

## Decision
`v1.0.0` is **not** created: a public, independently reachable deployment (the submission's actual requirement) has not been verified, and several limits are documented (single worker, no lockout/reset, no cloud run). `v1.0.0-rc1` is unchanged. After the public URL passes `deploy/verify_public.py`, tag `v1.0.0-rc2` (or `v1.0.0` if you accept the documented limits as the release scope).
