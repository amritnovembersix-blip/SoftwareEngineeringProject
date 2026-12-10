# Agentic review service: bug report

## How to read this

Bugs found while discussing error handling, input partitions and reliability for `agentic/`. Code state: commit `ab54caf` (2026-11-11). **Update 2026-11-11:** the targeted pass (option C) fixed #1, #4, #5, #6, #8, #13 and the restart half of #9, each with a regression test in `agentic/tests/service/test_bug_pass.py`. The rest wait for the later test sweep.

Status meanings:

- **Reproduced:** run and seen to happen.
- **Confirmed:** the faulty logic was re-read in the current code (date given).
- **Traced:** followed by reading the code before the v2 pipeline became the default. Recheck on v2 before citing as current.

## High: wrong results that look correct

| # | Bug | Effect | Where | Status |
|---|---|---|---|---|
| 1 | **Attempt mismatch.** `fetch` reviews the student's *latest* attempt but keeps the webhook's `submission_id` and `attempt` on the result | Findings are immutable, so they stay attached to the wrong attempt; the earlier attempt is never really reviewed | `agentic/src/agentic/review/nodes.py` (`make_fetch`), `agentic/src/agentic/review/v2/graph.py` (`fetch`) | Confirmed 2026-11-11 (MVP and v2) | **Fixed: the result carries the attempt actually reviewed**
| 2 | **A blank essay counts as mastery** under RAG: no issues means `met_codes=None`, and `aggregate` treats every standard as met | A student who needs help looks fine | `agentic/src/agentic/review/strategies.py` (`RagStrategy.run`, `StrategyResult.met_codes`) | Traced (MVP) |
| 3 | **A review with no standards in scope still succeeds.** Targets that match nothing (silently ignored), or a course grade outside 3–12, give zero findings and zero met, saved as `succeeded` | Looks like "nothing to report" instead of an error | `agentic/src/agentic/standards/strand_filter.py` (`TargetFilter`) | Traced; the silent ignore confirmed 2026-11-11 |
| 4 | **One malformed essay row makes `POST /sweeps` return a plain 500 and create no run.** The listing step catches only `LookupError` and `FileNotFoundError`, and a sweep of all courses stops healthy courses too | The teacher sees nothing, and there is no failed run to show | `agentic/src/agentic/service/app.py` (`sweeps`) | Reproduced 2026-11-05 (JSONL Adapter); handler unchanged 2026-11-11 | **Fixed: 502 `lms_data_error` for a named course; a sweep of every course skips it and lists it in `unreadable_courses`**

## Medium: wrong scope, or the service gets stuck

| # | Bug | Where | Status |
|---|---|---|---|
| 5 | An **empty-string** `course_id` or `assignment_id` is treated as "not given" (truthiness check), so the sweep covers everything. An empty `assignment_id` without a course also passes the "requires course_id" check | `service/app.py` (`sweeps`, `SweepRequest`) | Confirmed 2026-11-11 | **Fixed: IDs are trimmed and blank is a 422**
| 6 | An **unknown `assignment_id`** returns 202 with 0 submissions and the run ends `succeeded`. `test_sweep_one_assignment` asserts this, so the test locks the bug in | `service/app.py`; `agentic/tests/service/test_sweeps.py` | Traced | **Fixed: 422 `unknown_assignment`; the test that locked it in now asserts the fix**
| 7 | `strands: "RL"` (a string, not a list) is split into characters and becomes strands `R` and `L`, so the wrong strand is reviewed | `agentic/src/agentic/dataset.py` (`read_assignment`, `normalize_strands`) | Confirmed 2026-11-11 |
| 8 | **No time limit on Gemini or Postgres calls** (only the Jev call has one, 60 s). A hung call leaves the run `running` with no end, and repeat sweeps of that scope come back as duplicates until a restart | `llm/gemini.py`, Postgres connections, `service/runs.py` (`RunStore.create`) | Confirmed 2026-11-05 | **Fixed: `LLM_TIMEOUT_S` (120 s) on Gemini calls; `connect_timeout` 10 s and `DB_STATEMENT_TIMEOUT_S` (60 s) on Postgres**
| 9 | **Run history lives only in memory**, and `docker-compose.yml` has no restart policy for `agentic`. A crash loses runs (including failures) and in-flight reviews, and the service stays down | `service/runs.py` (`RunStore`), `docker-compose.yml` | Confirmed 2026-11-05 | **Half fixed: `restart: unless-stopped` (lab and exported compose); runs are still held in memory**

## Low: silent defaults and misleading errors

| # | Bug | Where |
|---|---|---|
| 10 | A missing assignment file silently means "generic argument essay, W only"; misspelled keys are ignored; `notes` are dropped when there is no `prompt` | `dataset.py` (`load_assignment`), `review/prompts.py` (`assignment_block`) |
| 11 | Misleading errors: a broken assignment file always blames `type`; missing essays are reported as `unknown_course`; the service keeps only the error class even for errors that hold no student text | `dataset.py`, `service/app.py` |
| 12 | A model reply that fails to parse fails the whole review with no retry (only HTTP 429 and 5xx are retried) | `llm/gemini.py`, `llm/ratelimit.py` |
| 13 | Sweep deduplication keys on the raw request, so `{}` and `{"assignment_id": ""}` start two runs for the same scope | `service/runs.py` (`RunStore.create`) | **Fixed by #5: a blank scope is rejected, so it can't start a second run**

## Fixed earlier

- **Parallel sweep:** a timed real-model run had 14 of 20 reviews fail with `OutOfOrderTransactionNesting` (workers built reviewers at the same time on the shared standards connection). Fake-model tests could not catch it. Fixed in PR #7 with a Postgres regression test.

## Process gaps behind these bugs

- No CI and no Python linter: tests run only when someone runs them locally.
- Tests check input types well but rarely boundary values (empty strings, unknown IDs, empty scope).

## Suggested fix order

1. **#1, attempt mismatch:** it creates wrong findings that can't be edited.
2. **#2 and #3, a "can't review" outcome:** report no review instead of a clean result.
3. **#4 and #8, contain and time-limit failures:** limit damage to one row or one course, and put a time limit on every outside call.
4. **#5 and #6, tighten request checks:** reject empty and unknown IDs, and fix the test that locks in #6.
