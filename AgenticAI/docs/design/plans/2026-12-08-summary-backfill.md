# AI summary backfill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m agentic_lab backfill-summaries` writes AI teacher summaries, baseline overviews and released student summaries for the 11-week `fill-demo` mock data.

**Architecture:** A lab module rebuilds the answer-key results with `fill_demo.demo_results`, keeps the ones whose submission is saved and has no teacher summary, reads each essay from the course folder, and calls the existing `summarize_assignment` in a thread pool. Rows are saved through `PostgresSummaryStore`. Then `wiring.after_analysis` (overviews and the open report) and `write_student_summaries` for every other assignment.

**Tech Stack:** Python 3.12, psycopg 3, pytest; existing `agentic.summaries` package.

**Spec:** `docs/superpowers/specs/2026-12-08-summary-backfill-design.md`

## Global Constraints

- Lab only (`agentic_lab/`); production never imports it.
- Model calls on worker threads; every database write on the main thread.
- Never print or log essay text or model output text (class names only on failure, as the CLIs do).
- Rerunnable: skip a submission that already has a teacher summary; `write_student_summaries` already skips done ones.

## Review Focus

- A submission removed by `reset-reviews` (not in `submission`) → skipped, no summary.
- Multiple choice → no essay text sent (`text=None`), like the review graph.
- A summary whose claims were all dropped → nothing saved, counted as `empty`, the run goes on.
- One model call raises → counted as `failed`, the run goes on; a rerun retries it.
- The assignment with the open class report → its student summaries are not released.

---

### Task 1: Backfill module

**Files:**
- Create: `agentic_lab/src/agentic_lab/backfill_summaries.py`
- Test: `agentic_lab/tests/test_backfill_summaries.py`

**Interfaces:**
- Produces:
  - `submission_text(row: SubmissionRow, submission_type: str) -> str | None`: paragraphs joined by blank lines; short-answer item texts joined by blank lines; `None` for multiple choice.
  - `for_prompt(findings: list[Finding]) -> list[Finding]`: copies with the leading `"Demo data, not a real review: "` removed from `summary`.
  - `BackfillCounts` dataclass: `pending: int, written: int, empty: int, failed: int, overviews: int, released: int`.
  - `backfill(s: Settings, through_week: int = 11, workers: int = 4, dry_run: bool = False, chat: ChatModel | None = None) -> BackfillCounts`.

- [ ] **Step 1: Tests**: `test_essay_text_joins_paragraphs`, `test_multiple_choice_sends_no_text`, `test_short_answer_joins_item_texts` (build `SubmissionRow` directly); `test_for_prompt_strips_demo_prefix_only` (prefix gone, rest of summary kept, other fields equal); `@pytest.mark.db test_backfill_writes_summaries_overviews_and_releases` against the test database: `fill_demo(s, through_week=2, reset=True)`, then `backfill(s, through_week=2, chat=<fake chat whose SummaryDraft cites the first code in the user message>)` → teacher summary count == saved submissions, a second run reports `pending == 0`, `released > 0`, and no released student row for the open report's assignment.
- [ ] **Step 2:** Run `(cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest tests/test_backfill_summaries.py -q)`; expect import failures.
- [ ] **Step 3: Implement.** Pending = results whose `(lms_submission_id, attempt)` maps to a `submission` row with no `assignment_summary` row of audience `teacher`. Save with `AssignmentSummaryRow(audience="teacher", body=body_of(d), citations=citations_of(d), prompt_version=SUMMARY_PROMPT, model=model_label(chat), injection_*)`, ids from `submission`/`assignment`. Then per classroom `wiring.after_analysis`, then `write_student_summaries` (with `PostgresClassData` `findings`/`describe`) for every assignment of the class except the open `class_report`'s. Commit after each saved row.
- [ ] **Step 4:** Run the tests; expect PASS.
- [ ] **Step 5:** Commit `lab: backfill AI summaries for the fill-demo data`.

### Task 2: CLI and docs

**Files:**
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (new `backfill-summaries` parser next to `fill-demo`)
- Modify: `agentic_lab/README.md` (one paragraph under fill-demo)
- Test: `agentic_lab/tests/test_cli.py`

- [ ] **Step 1: Test** `test_backfill_summaries_dry_run_prints_counts` (monkeypatch `backfill` to return counts; output names the model and `pending`).
- [ ] **Step 2:** Implement `--through-week` (default 11), `--workers` (default 4), `--dry-run`; print `model: <LLM_MODEL>` first, then the counts; errors print the class only.
- [ ] **Step 3:** Run the lab tests; expect PASS. Commit `lab: backfill-summaries command`.
