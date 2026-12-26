# AI usage log

Honest account of where AI was used. Nothing here is embellished.

## Building the project
- The code, tests, documentation and CI in this repository were written with **Claude Code** (Anthropic's coding agent; the assistant models used across the sessions were Claude Sonnet-class models), working in the author's terminal under the author's direction, over 2026-12-25 to 2026-12-27. The author supplied the brief, set the rules (public repository, no secrets, tests must run offline, no fabricated results, no AI trailers in commits), reviewed and steered each phase, and runs and owns the result.
- Each phase was driven by a written prompt (scaffold, commerce backend, MCP server, agent, UI/evaluation/deployment files, validation, hardening). `docs/PROJECT_STATE.md` records each phase's decisions and test status.
- AI-written code was verified by running it: backend tests (506 at the time of writing), frontend unit tests, browser tests, GitHub Actions, and the evaluation scripts. Bugs the AI introduced and the tests caught are listed in `docs/PROJECT_STATE.md` and `EVALUATION.md` (for example: a consent-test label error, a session-test isolation bug, wrong CI port-check logic).
- The dataset (restaurants, dishes, 40 sample intents) is the organisers' file; it was not modified or augmented.

## At runtime
- The deployed application's default interpreter is a **deterministic rules reader: no AI model is called**. Optional language models (Ollama `gemma3:27b`, `qwen3.8:27b`, or any OpenAI-compatible endpoint) only translate a user's message into a validated JSON intent; they never see menu data, prices or confirmation ids, cannot choose tools and cannot give consent.
- Models were run locally on the author's server for the evaluations in `EVALUATION.md`; no paid API was used and no data was sent to a third party.

## What the AI did not decide
Order placement, consent, allergen/diet enforcement, price and availability checks, ownership and confirmation validity are ordinary code and database constraints.
