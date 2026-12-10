# Plan: parallel class review

Spec: `docs/superpowers/specs/2026-10-16-parallel-sweep-design.md` · Branch: `feature/parallel-sweep`

| # | Step | Files | Status |
|---|---|---|---|
| 1 | Tests first: concurrent limiter callers get distinct slots; two Gemini clients share one limiter; a sweep runs in parallel (never above the setting) with one reviewer per thread; one writer per thread, all closed; failures and re-run skips counted | `tests/llm/test_ratelimit.py`, `tests/test_wiring.py`, `tests/service/test_sweeps.py` | Done |
| 2 | Thread-safe `RateLimiter` (reserve a slot under a lock, wait outside it) | `llm/ratelimit.py` | Done |
| 3 | `GeminiChatModel` accepts a shared limiter; `wiring` hands out one per (provider, model, rpm) | `llm/gemini.py`, `wiring.py` | Done |
| 4 | `REVIEW_CONCURRENCY` setting (default 1) | `config.py`, `.env.example`, `agentic/README.md` | Done |
| 5 | Sweep on a thread pool: per-thread reviewer and writer, counts under a lock, writers closed at the end | `service/app.py` | Done |
| 6 | Full suites: production (with Postgres) and lab | | Done: 216 and 68 passed |
| 7 | Lab PR, then merge | | Done (lab #6, team #11) |
| 8 | Timed real-model run (`REVIEW_CONCURRENCY=5`, `LLM_RPM=60`) to confirm the demo time and check Jev under parallel load | | First run: 14 of 20 failed (`OutOfOrderTransactionNesting`): workers built reviewers concurrently on the shared standards connection, and each build registers pgvector types inside a transaction. Fixed by building reviewers one at a time (`fix/parallel-reviewer-build`, with a Postgres regression test). Fake-model tests could not catch it: they never use that connection. Rerun after the fix: **20 of 20 succeeded in 126 s** (43 findings, 15 standards). About 30 s per review under 5-way concurrency vs about 10 s alone. Fits a sub-5-minute recording. Next lever if needed: lower Gemini thinking level |
| 9 | Sync to the team repo (export script, team PR) | | Done: team #11 (feature), #12 (fix + DB-test robustness) |
