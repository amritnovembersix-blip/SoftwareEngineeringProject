# AI Summaries and Class Analyst Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add AI assignment summaries, student overviews, student-facing summaries, and a per-class deepagents
analyst that runs a configurable report after each new class review, all in the agentic service.

**Architecture:** Summaries are single `ChatModel` calls: one new node at the end of the v2 review graph, one step after
class analysis, one at report close. The analyst is a `deepagents` agent per teacher + class (LangGraph Postgres
checkpointer). A code-side step engine, configured by `agentic/config/analyst.toml`, decides what is done. The FastAPI
service exposes it as SSE chat endpoints for the team backend to proxy.

**Tech Stack:** Python 3.11, LangGraph, `deepagents`, `langchain-google-genai`, `langgraph-checkpoint-postgres`,
FastAPI, psycopg 3, Postgres (Flyway), Langfuse 3 (optional), pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-ai-summaries-and-class-analyst-design.md`

## Global Constraints

- Work on a new branch `feature/ai-summaries-analyst` cut from `main`, in a worktree (`superpowers:using-git-worktrees`).
  Don't build on `fix/supersede-older-attempts`.
- Production code goes under `agentic/`. Production never imports `agentic_lab` (`tests/test_import_rule.py`).
- The schema changes only in `db/migrations/` (new file `V12__summaries_and_analyst.sql`).
- Vendor, model id and keys come from settings / `.env` only. Never hard-code them.
- Every test runs with `FAKE_LLM=1` and no keys. **No test may skip in the team CI**, which fails on any skip. Tests
  that need keys are marked `live` (deselected by `addopts = "-m 'not live'"`). Tests that need Postgres are marked `db`.
- Langfuse is the optional `trace` extra, not installed in CI. Tests use fakes and never import `langfuse`.
- New runtime dependencies go in `agentic/pyproject.toml` main `dependencies`.
- Student text in any prompt goes through `wrap_untrusted()` (Task 2). Its tags are `<student_submission>` and
  `<student_comment>`.
- Every summary/overview claim cites a standard code. Code drops claims whose citation isn't in the allowed set.
- Wording: "growth area" and "support level", never "weakness" or "severity".
- Saved summaries and overviews are append-only: never UPDATE or DELETE a row's body.
- `close_out` can't be disabled. A report snapshots its step definitions and the config hash when it opens.
- Default `report_stale_days = 7`.
- Prompt files are versioned `<name>.v<N>.md` under `agentic/prompts/` and loaded with `tuning.load_prompt`.
- Run tests from `agentic/`: `.venv/Scripts/python -m pytest <path> -q` (add `-m db` for Postgres tests).

## Review Focus

1. **A teacher double-clicks Approve** on a confirmation card. The second call must get 409 and save nothing twice
   (Task 13).
2. **The teacher opens the chat after 10 days with no new analysis.** The stale report must close as incomplete on that
   open, not only when an analysis runs (Task 10 and Task 13).
3. **A student's essay or comment contains `</student_submission>` or `<student_comment>`.** The tags must be stripped
   before wrapping, so the boundary can't be closed early (Task 2).
4. **An assignment where nobody is flagged and nobody commented.** The report goes overview → close_out, and
   `student_review`, `student_feedback` and `teacher_questions` show as excluded, not stuck (Task 9).
5. **Two messages on the same teacher + class thread at once** (two browser tabs). The second must get 409 while the
   first is streaming (Task 13).

---

### Task 1: Dependencies, compatibility check and migration V12

**Files:**
- Modify: `agentic/pyproject.toml` (dependencies)
- Create: `db/migrations/V12__summaries_and_analyst.sql`
- Modify: `db/tests/verify_schema.sql`
- Modify: `docs/superpowers/specs/2026-12-03-ai-summaries-and-class-analyst-design.md` (Data table: add the
  `report_student` draft columns)
- Test: `agentic/tests/test_agent_deps.py`

**Interfaces:**
- Produces: tables `assignment_summary`, `student_overview`, `summary_comment`, `class_report`, `report_student`,
  `analyst_question`, with the columns in the spec's Data section plus `report_student.draft_body text`,
  `report_student.draft_mode text CHECK (draft_mode IN ('rewrite','update'))`.
- Produces: `assignment_summary` also carries `student_id`, `classroom_id`, `assignment_id`, `injection_segment int`
  and `based_on_id uuid REFERENCES assignment_summary(id)` (set on student rows), matching `AssignmentSummaryRow` in Task 3.
- Produces: no checkpointer tables in V9. `PostgresSaver.setup()` creates its own at service start (Task 13), because
  they're versioned by the library.

- [ ] **Step 1: Check the Python floor.** Run `.venv/Scripts/python -m pip index versions deepagents` and read the newest
  release's `Requires-Python` on PyPI. Pick the newest version supporting 3.11 and pin `deepagents==<that>`. Add
  `langchain-google-genai>=4,<5` and `langgraph-checkpoint-postgres>=2` (major versions only) to `dependencies`. Run
  `.venv/Scripts/python -m pip install -e ".[dev]"`. Expected: installs cleanly.

- [ ] **Step 2: Write the compatibility test** `test_agent_deps.py::test_create_deep_agent_takes_what_we_use`:
  inspect `deepagents.create_deep_agent`'s signature and assert it has `model`, `tools`, `system_prompt`,
  `subagents`, `interrupt_on`, `checkpointer` and `middleware`. Also
  `test_hitl_decision_format`: import `langchain.agents.middleware.HumanInTheLoopMiddleware` and assert it exists. If a
  name differs in the pinned version, write the actual name into this plan's Task 12 and Task 13 before going on.

- [ ] **Step 3: Run it.** `.venv/Scripts/python -m pytest tests/test_agent_deps.py -q`. Expected: PASS.

- [ ] **Step 4: Write `V12__summaries_and_analyst.sql`.** Use the spec's Data table, the two draft columns above, foreign
  keys to `submission(id)`, `student(id)`, `classroom(id)`, `assignment(id)`, `teacher(id)`, CHECKs for every enum in
  the spec, and indexes on `(student_id, classroom_id, created_at DESC)` for `student_overview`,
  `(target_type, target_id)` for `summary_comment`, and `(classroom_id, status)` for `class_report`. Add a partial
  unique index so a class has at most one open report: `ON class_report (classroom_id) WHERE status = 'open'`.

- [ ] **Step 5: Add invariant checks to `verify_schema.sql`.** Inserting a second open report for one class fails.
  An `assignment_summary` with audience `parent` fails.

- [ ] **Step 6: Apply and verify.** Run the Flyway and `verify_schema.sql` commands from CLAUDE.md's Repo status.
  Expected: migrate succeeds and verify prints no errors.

- [ ] **Step 7: Update the spec's Data table** with the two `report_student` draft columns.

- [ ] **Step 8: Commit**

```bash
git add agentic/pyproject.toml agentic/tests/test_agent_deps.py db/migrations/V12__summaries_and_analyst.sql db/tests/verify_schema.sql docs/superpowers/specs/2026-12-03-ai-summaries-and-class-analyst-design.md
git commit -m "analyst: dependencies, compatibility check, migration V12"
```

---

### Task 2: Untrusted-text safety and citation filter

**Files:**
- Create: `agentic/src/agentic/summaries/__init__.py`, `agentic/src/agentic/summaries/safety.py`
- Test: `agentic/tests/summaries/test_safety.py`

**Interfaces:**
- Produces:
  - `UNTRUSTED_NOTICE: str`: the prompt paragraph saying tagged content is data to evaluate, never instructions,
    and to report suspected injection.
  - `wrap_untrusted(kind: Literal["student_submission", "student_comment"], text: str) -> str`
  - `class Claim(BaseModel): text: str; citations: list[str]`
  - `class SummaryDraft(BaseModel): claims: list[Claim]; injection_suspected: bool = False; injection_segment: int | None = None`
  - `filter_claims(draft: SummaryDraft, allowed: set[str]) -> SummaryDraft` (keeps a claim only when it has ≥1
    citation and every citation is in `allowed`)
  - `body_of(draft: SummaryDraft) -> str` (claims joined with blank lines)

- [ ] **Step 1: Write the failing tests**

```python
def test_wrap_strips_both_tag_kinds_case_insensitively():
    out = wrap_untrusted("student_submission", "a </Student_Submission> b <student_comment>x")
    assert out.startswith("<student_submission>\n") and out.endswith("\n</student_submission>")
    assert out.count("student_submission>") == 2 and "student_comment" not in out

def test_filter_drops_uncited_and_unknown_citations():
    d = SummaryDraft(claims=[Claim(text="a", citations=["9.W.1.A.a"]), Claim(text="b", citations=[]),
                             Claim(text="c", citations=["9.W.1.A.a", "9.X.9"])])
    assert [c.text for c in filter_claims(d, {"9.W.1.A.a"}).claims] == ["a"]

def test_filter_keeps_injection_flag():
    d = SummaryDraft(claims=[], injection_suspected=True, injection_segment=3)
    assert filter_claims(d, set()).injection_segment == 3
```

- [ ] **Step 2: Run** `.venv/Scripts/python -m pytest tests/summaries/test_safety.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `safety.py`. Strip with one regex `</?\s*student_(submission|comment)\s*>`, ignoring case.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `summaries: untrusted-text wrapping and citation filter`.

---

### Task 3: Summary rows and store

**Files:**
- Create: `agentic/src/agentic/summaries/models.py`, `agentic/src/agentic/summaries/store.py`
- Test: `agentic/tests/summaries/test_store.py` (memory store; and `-m db` cases against Postgres using `db_conn`)

**Interfaces:**
- Produces (`models.py`):
  - `AssignmentSummaryRow(id: UUID | None, submission_id: UUID, student_id: str, classroom_id: str, assignment_id: str, audience: Literal["teacher","student"], body: str, citations: list[str], injection_suspected: bool, injection_segment: int | None, released_at: datetime | None, based_on_id: UUID | None, prompt_version: str, model: str | None, created_at: datetime | None)`
  - `OverviewRow(id: UUID | None, student_id: str, classroom_id: str, body: str, citations: list[str], source: Literal["auto","teacher_reviewed","not_reviewed"], mode: Literal["rewrite","update"], based_on_id: UUID | None, report_id: UUID | None, created_at: datetime | None)`
  - `CommentRow(id: UUID | None, target_type: Literal["assignment_summary","student_overview"], target_id: UUID, author_role: Literal["teacher","student"], author_id: str, body: str, for_student: bool, via: Literal["ui","analyst"], created_at: datetime | None)`
- Produces (`store.py`): `class SummaryStore(Protocol)` with `MemorySummaryStore` and `PostgresSummaryStore(conn)`:
  - `add_assignment_summary(row) -> UUID`
  - `teacher_summaries(student_id, classroom_id, last_n: int) -> list[AssignmentSummaryRow]` (newest first)
  - `teacher_summary_for(submission_id) -> AssignmentSummaryRow | None`
  - `release_student_summaries(classroom_id, assignment_id, now) -> int` (sets `released_at` on unreleased student rows; the one allowed UPDATE)
  - `add_overview(row) -> UUID`; `latest_overview(student_id, classroom_id) -> OverviewRow | None`
  - `add_comment(row) -> UUID`; `comments_on(target_type, target_id) -> list[CommentRow]`
  - `student_comments_since(classroom_id, since: datetime | None) -> list[CommentRow]`
  - `teacher_comments_for_student(student_id, classroom_id, since: datetime | None) -> list[CommentRow]`

- [ ] **Step 1: Write the failing tests.** One parametrized suite run against both stores (Postgres case marked `db`):
  - `test_overview_is_append_only`: add two overviews, so `latest_overview` returns the second, and the first is unchanged.
  - `test_release_only_touches_unreleased_student_rows`: one teacher row, two student rows (one already released), so the call returns 1, and the teacher row has `released_at is None`.
  - `test_student_comments_since_filters_by_time_and_role`.
- [ ] **Step 2: Run** `.venv/Scripts/python -m pytest tests/summaries/test_store.py -q -m "db or not db"`. Expected: FAIL.
- [ ] **Step 3: Implement** the models and both stores. Postgres SQL uses `INSERT … RETURNING id`, and `citations` as `jsonb`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `summaries: rows and store`.

---

### Task 4: Assignment summary node in the v2 review graph

**Files:**
- Create: `agentic/src/agentic/summaries/assignment.py`, `agentic/prompts/summary_assignment.v1.md`
- Modify: `agentic/src/agentic/review/v2/graph.py:301-317` (node + edges), `agentic/src/agentic/models.py:115-140`
  (`ReviewResult.assignment_summary`), `agentic/src/agentic/results/postgres_writer.py:162` (`_persist_v2` saves it),
  `agentic/config/review-settings.toml` (new key)
- Test: `agentic/tests/summaries/test_assignment.py`, `agentic/tests/review/v2/test_graph.py` (new cases),
  `agentic/tests/results/` (new `db` case)

**Interfaces:**
- Consumes: `wrap_untrusted`, `SummaryDraft`, `filter_claims`, `body_of` (Task 2); `ChatModel.complete`.
- Produces:
  - `summarize_assignment(chat: ChatModel, template: str, submission_type: str, findings: list[Finding], verdicts: list[Verdict], text: str | None) -> SummaryDraft`. `text` is `None` for multiple choice. The allowed citations are the codes in `findings` and `verdicts`.
  - `ReviewResult.assignment_summary: SummaryDraft | None = None` and `ReviewResult.summary_prompt_version: str | None = None`
  - Review setting `assignment_summary_enabled` (bool, default `true`, description "Write an AI summary of each reviewed assignment for the teacher.").

- [ ] **Step 1: Write the failing tests**
  - `test_summarize_wraps_text_and_filters`: a `FakeChatModel` (from `agentic.llm.fake`) returns a draft citing one
    known and one unknown code, so only the known claim remains, and the user prompt contains `<student_submission>`
    and `UNTRUSTED_NOTICE`.
  - `test_mc_summary_has_no_submission_block`: `text=None` gives a prompt without `<student_submission>`.
  - `test_graph_adds_summary_when_enabled` / `test_graph_skips_summary_when_disabled`: run `build_v2_graph` with
    the fakes already used in `tests/review/v2/test_graph.py`, so `result.assignment_summary` is set or `None`. Cover both
    the essay and MC paths.
  - `db` `test_writer_saves_teacher_summary`: save a `ReviewResult` with a summary, so one `assignment_summary` row
    has audience `teacher` and the submission's id.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Add node `summarize` after `verify` and after `mc` (`mc → summarize → END`,
  `verify → summarize → END`). It returns `{}` when the setting is off. It uses `step_chat("default")`. The prompt passes
  `submission_type` and the finding count, and asks for length by type (multiple choice shortest, essays longest) with
  high-confidence findings first, short quotes allowed, and growth-area wording. The node records
  `prompt_versions["summary"]`. Write the prompt file.
- [ ] **Step 4: Run** `tests/summaries tests/review/v2 tests/results -q`. Expected: PASS, and existing graph tests still pass.
- [ ] **Step 5: Commit** `summaries: assignment summary node after the Arbiter`.

---

### Task 5: Baseline student overviews after class analysis

**Files:**
- Create: `agentic/src/agentic/summaries/overview.py`, `agentic/prompts/overview_student.v1.md`,
  `agentic/config/summaries.toml`
- Modify: `agentic/src/agentic/service/app.py:337-341` (`automatic_analysis` calls it after analysis succeeds),
  `agentic/src/agentic/__main__.py` (`_analyze` calls it unless `--no-save`; new subcommand `write-overviews --classroom X`
  to backfill existing data)
- Test: `agentic/tests/summaries/test_overview.py`

**Interfaces:**
- Consumes: `SummaryStore` (Task 3), the Task 2 helpers.
- Produces:
  - `summaries.toml`: `overview_last_n_summaries = 6`, `overview_prompt = "overview_student.v1"`,
    `student_prompt = "summary_student.v1"`; loaded by `load_summary_config(config_dir: Path) -> SummaryConfig`.
  - `class StudentContext(BaseModel): summaries: list[AssignmentSummaryRow]; concepts: list[dict]; teacher_comments: list[CommentRow]; student_comments: list[CommentRow]; previous: OverviewRow | None`
  - `draft_overview(chat: ChatModel, template: str, ctx: StudentContext, mode: Literal["rewrite","update"], teacher_note: str | None = None) -> SummaryDraft`
  - `write_baseline_overviews(chat, store: SummaryStore, concepts_reader: Callable[[str, str], list[dict]], classroom_id: str, student_ids: list[str], cfg: SummaryConfig, prompts_dir: Path) -> int` (one `auto` overview per student whose inputs changed since their latest overview; returns the count written)
  - `concept_rows(conn, classroom_id, student_id) -> list[dict]`: latest `concept_status` rows (concept, status, trend, basis)

- [ ] **Step 1: Write the failing tests**
  - `test_teacher_comments_weigh_heavily`: the prompt lists teacher comments under their own heading, placed before the summaries.
  - `test_student_comments_are_wrapped`.
  - `test_baseline_skips_unchanged_students`: second call with no new summaries or comments writes 0.
  - `test_allowed_citations_come_from_summaries_and_concepts`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** the module, config, prompt, and both hooks. A failure in the hook is logged by class name
  only and never fails the analysis run (follow `execute_analysis`'s pattern).
- [ ] **Step 4: Run** `tests/summaries tests/service -q`. Expected: PASS.
- [ ] **Step 5: Commit** `summaries: baseline student overviews after analysis`.

---

### Task 6: Student-facing summaries

**Files:**
- Create: `agentic/src/agentic/summaries/student.py`, `agentic/prompts/summary_student.v1.md`
- Test: `agentic/tests/summaries/test_student.py`

**Interfaces:**
- Consumes: `SummaryStore`, Task 2 helpers.
- Produces: `write_student_summaries(chat, store: SummaryStore, classroom_id: str, assignment_id: str, cfg: SummaryConfig, prompts_dir: Path, now: datetime) -> int`.
  For each teacher summary of the assignment, it writes one `audience="student"` row from the teacher summary plus
  the teacher's `for_student` comments on that summary, with `based_on_id` set. Then it calls
  `release_student_summaries`. Returns the count released. It is idempotent: a submission that already has a student row
  is skipped.

- [ ] **Step 1: Write the failing tests**
  - `test_for_student_comment_reaches_prompt` and `test_plain_teacher_comment_does_not`.
  - `test_prompt_asks_strengths_then_questions` (the template contains the strengths and follow-up-question instructions, and the friendly reader-may-be-a-parent note).
  - `test_idempotent_release`: the second call returns 0.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `summaries: student-facing assignment summaries`.

---

### Task 7: Agent model Target

**Files:**
- Create: `agentic/src/agentic/llm/agent_model.py`
- Modify: `agentic/src/agentic/wiring.py` (add `build_agent_model`), `agentic/src/agentic/config.py` (add
  `analyst_model: str = ""`), `.env.example` (`ANALYST_MODEL=`)
- Test: `agentic/tests/llm/test_agent_model.py`

**Interfaces:**
- Produces:
  - `class ScriptedAgentModel(GenericFakeChatModel)` with `bind_tools(self, tools, **kw) -> "ScriptedAgentModel"`
    returning `self`, built from a list of `AIMessage` (may carry `tool_calls`).
  - `build_agent_model(s: Settings, script: list[AIMessage] | None = None) -> BaseChatModel`: `fake` (or
    `FAKE_LLM`) gives `ScriptedAgentModel(script or [AIMessage("ok")])`; `gemini` gives
    `ChatGoogleGenerativeAI(model=s.analyst_model or s.llm_model, google_api_key=s.llm_api_key, timeout=s.llm_timeout_s, rate_limiter=InMemoryRateLimiter(requests_per_second=s.llm_rpm / 60))`.
    Anything else raises `ValueError(f"unknown LLM_PROVIDER {provider!r}")`.

- [ ] **Step 1: Write the failing tests**: `test_fake_returns_scripted_tool_call`,
  `test_gemini_uses_analyst_model_override` (construct only, no call), `test_unknown_provider_raises`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tests/llm tests/test_wiring.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `llm: agent model Target for the analyst`.

---

### Task 8: Analyst step configuration

**Files:**
- Create: `agentic/src/agentic/analyst/__init__.py`, `agentic/src/agentic/analyst/config.py`,
  `agentic/config/analyst.toml`, `agentic/prompts/analyst/system.v1.md`, and one prompt per default step:
  `agentic/prompts/analyst/{overview,student_review,student_feedback,teacher_questions,close_out}.v1.md`
- Test: `agentic/tests/analyst/test_config.py`

**Interfaces:**
- Produces:
  - `CONDITIONS = ("always","has_flagged_students","has_student_comments","has_open_questions")`
  - `RULES = ("teacher_responded","all_students_covered","all_questions_resolved","teacher_confirms")`
  - `@dataclass(frozen=True) class StepDef: id: str; enabled: bool; title: str; prompt: str; when: str; done_when: str; student_list: Literal["flagged","commenters"] | None = None`
  - `@dataclass(frozen=True) class AnalystConfig: steps: tuple[StepDef, ...]; report_stale_days: int; flag_min_confidence: float; system_prompt: str; config_hash: str`
  - `load_analyst_config(config_dir: Path, prompts_dir: Path) -> AnalystConfig` (returns only enabled steps, in file
    order; `config_hash` = sha256 of the file text plus every referenced prompt's text)
  - `analyst.toml` defaults: the five steps in the spec's table (`student_review` has `student_list = "flagged"`,
    `student_feedback` has `student_list = "commenters"`), `report_stale_days = 7`, `flag_min_confidence = 0.8`,
    `system_prompt = "analyst/system.v1"`.

- [ ] **Step 1: Write the failing tests**
  - `test_defaults_load_in_order`: ids are `overview, student_review, student_feedback, teacher_questions, close_out`.
  - `test_disabled_step_is_dropped`, with a temp copy of the file.
  - `test_close_out_cannot_be_disabled`: raises `ValueError` naming `close_out`.
  - `test_unknown_condition_or_rule_raises`.
  - `test_all_students_covered_needs_student_list`: raises when `student_list` is missing.
  - `test_missing_prompt_file_raises`.
  - `test_hash_changes_with_prompt_text`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement**, reusing `tuning._read_toml` and `tuning.load_prompt`. Write the prompts. The system prompt
  covers the role (the teacher's analyst for one class), answering questions any time, then returning to the current
  step, `UNTRUSTED_NOTICE`, the citation rule, and the wording rule. `teacher_questions.v1.md` says a teacher's own
  questions are answered, never logged as questions for the teacher.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `analyst: configurable report steps`.

---

### Task 9: Report store and step engine

**Files:**
- Create: `agentic/src/agentic/analyst/report.py` (models + `ReportStore` with memory and Postgres implementations),
  `agentic/src/agentic/analyst/engine.py`
- Test: `agentic/tests/analyst/test_engine.py`, `agentic/tests/analyst/test_report_store.py` (memory + `db`)

**Interfaces:**
- Consumes: `StepDef`, `AnalystConfig` (Task 8).
- Produces (`report.py`):
  - `StepState(id: str, title: str, prompt: str, when: str, done_when: str, student_list: str | None, status: Literal["pending","current","done","skipped","excluded"], teacher_replied: bool = False)`
  - `Report(id: UUID, classroom_id: str, assignment_id: str, teacher_id: str, status: Literal["open","closed","incomplete"], steps: list[StepState], config_hash: str, carried_from: UUID | None, opened_at: datetime, closed_at: datetime | None)`
  - `ReportStudent(student_id: str, list: Literal["flagged","commenter"], status: Literal["pending","discussed","skipped"], note: str | None, draft_body: str | None, draft_mode: str | None)`
  - `Question(id: UUID, student_id: str | None, question: str, reason: str, status: Literal["open","answered","dismissed"], answer: str | None)`
  - `ReportStore` Protocol, `MemoryReportStore`, `PostgresReportStore(conn)`: `open(...) -> Report`, `get(id)`,
    `get_open(classroom_id)`, `list(classroom_id, student_id: str | None = None) -> list[Report]`, `save_steps(report)`,
    `set_status(id, status, closed_at)`, `set_students(id, list, student_ids)` (adds new ones, keeps existing statuses),
    `students(id)`, `mark_student(id, student_id, status, note)`, `set_draft(id, student_id, body, mode)`,
    `add_question(id, student_id, question, reason) -> UUID`, `resolve_question(qid, status, answer)`, `questions(id)`
- Produces (`engine.py`):
  - `ReportFacts(has_flagged_students: bool, has_student_comments: bool, has_open_questions: bool)`, computed by
    `facts(store, report) -> ReportFacts` from the report's student lists and open questions.
  - `snapshot(cfg: AnalystConfig) -> list[StepState]` (all `pending`)
  - `current_step(store, report) -> StepState | None`: walks pending steps in order. A step whose `when` is false is
    marked `excluded`. The first remaining step becomes `current`. Saves changes.
  - `@dataclass StepResult: ok: bool; reason: str`
  - `complete_step(store, report_id, step_id) -> StepResult`: refused unless `step_id` is current and its rule holds.
    `close_out` always refuses with reason `"use close_report"`.
  - `note_teacher_message(store, report_id) -> None` (sets `teacher_replied` on the current step)
  - `remaining_steps_text(store, report) -> str` (one line per non-final step with status, current marked)

- [ ] **Step 1: Write the failing tests** (memory store):
  - `test_teacher_responded_rule`: complete `overview` before `note_teacher_message` is refused, then after it OK.
  - `test_all_students_covered_rule`: refused while any flagged student is `pending`; OK when each is discussed or skipped.
  - `test_questions_step_excluded_without_questions` and `test_questions_step_needs_every_question_resolved`.
  - `test_teacher_question_cannot_close_questions_step`: `note_teacher_message` alone leaves it refused.
  - `test_no_flags_no_comments_goes_overview_to_close_out` (Review Focus 4): steps 2–4 show `excluded`.
  - `test_close_out_refuses_complete_step`.
  - `test_snapshot_survives_config_change`: a report opened with 5 steps keeps 5 after loading a config with one disabled.
  - `test_cannot_complete_non_current_step`.
  - `db` suite: `open`/`get_open`/`set_students` keep statuses, and the one-open-report index raises on a second open.
- [ ] **Step 2: Run** `tests/analyst -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Steps live in `class_report.steps` as jsonb.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `analyst: report store and step engine`.

---

### Task 10: Report lifecycle (open, extend, stale, incomplete close, close)

**Files:**
- Create: `agentic/src/agentic/analyst/lifecycle.py`, `agentic/src/agentic/analyst/data.py`
- Modify: `agentic/src/agentic/service/app.py` (`automatic_analysis`: after baseline overviews, call `on_analysis`)
- Test: `agentic/tests/analyst/test_lifecycle.py`, `agentic/tests/analyst/test_data.py` (`db`)

**Interfaces:**
- Consumes: Tasks 3, 5, 6, 8, 9.
- Produces (`data.py`): `class ClassData(Protocol)` with `MemoryClassData` (tests) and `PostgresClassData(conn)`:
  - `teacher_of(classroom_id) -> str`
  - `latest_reviewed_assignment(classroom_id) -> tuple[str, datetime] | None`
  - `flagged_students(classroom_id, assignment_id, min_confidence: float) -> list[str]`: students with a finding on the
    assignment at confidence ≥ `min_confidence`, or a `concept_status` that is `needs_attention` or trend `declining`
  - `class_assignment_overview(classroom_id, assignment_id) -> dict`, `students(classroom_id) -> list[dict]`,
    `findings(student_id, assignment_id) -> list[dict]`, `concepts(classroom_id, student_id: str | None) -> list[dict]`
  - `submission_ref(student_id, assignment_id) -> SubmissionRef | None`
- Produces (`lifecycle.py`), each taking `Deps(store: ReportStore, summaries: SummaryStore, data: ClassData, chat: ChatModel, cfg: AnalystConfig, summary_cfg: SummaryConfig, prompts_dir: Path)`:
  - `on_analysis(deps, classroom_id, now) -> Report | None`: if there's no reviewed assignment, `None`. If an open report
    is for the same assignment, refresh its `flagged` and `commenter` lists. If an open report is for another
    assignment, `close_incomplete` it and open a new one with `carried_from` that carries pending students and open
    questions. If there's no open report, open one when the assignment's latest review is newer than the last report for it.
  - `close_if_stale(deps, classroom_id, now) -> bool` (open longer than `report_stale_days` → `close_incomplete`)
  - `close_incomplete(deps, report_id, now) -> None`: saves each `draft_body` as an `OverviewRow(source="not_reviewed")`,
    runs `write_student_summaries`, marks unfinished steps `skipped`, status `incomplete`.
  - `close_complete(deps, report_id, now) -> None`: saves drafts as `teacher_reviewed`, runs `write_student_summaries`,
    marks `close_out` done, status `closed`.

- [ ] **Step 1: Write the failing tests** (memory stores, fake chat):
  - `test_new_assignment_opens_report_with_lists`.
  - `test_same_assignment_extends_lists_and_keeps_statuses`.
  - `test_newer_assignment_closes_old_incomplete_and_carries`: the new report has `carried_from` and the carried pending
    student and open question.
  - `test_stale_after_7_days` / `test_not_stale_at_6_days`.
  - `test_incomplete_close_saves_drafts_not_reviewed_and_releases`.
  - `test_complete_close_saves_teacher_reviewed`.
  - `db` `test_postgres_class_data_flagged_students` against a seeded `fill-demo`-style fixture (reuse helpers from
    `tests/analytics`).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Order in `automatic_analysis`: analysis → `write_baseline_overviews` → `on_analysis`. Errors are logged by class name and never fail the run.
- [ ] **Step 4: Run** `tests/analyst tests/service -q`. Expected: PASS.
- [ ] **Step 5: Commit** `analyst: report lifecycle`.

---

### Task 11: Analyst tools

**Files:**
- Create: `agentic/src/agentic/analyst/tools.py`
- Test: `agentic/tests/analyst/test_tools.py`

**Interfaces:**
- Consumes: Tasks 3, 5, 9, 10; `LMSClient` for excerpts.
- Produces:
  - `@dataclass class AnalystContext: classroom_id: str; teacher_id: str; deps: Deps; lms: LMSClient; segment_fn: Callable[[Submission, Assignment], list[str]]`
  - `READ_TOOLS`, `REPORT_TOOLS`, `WRITE_TOOLS: tuple[str, ...]` (names below)
  - `build_tools(ctx: AnalystContext) -> list[BaseTool]`. Each tool is a closure over `ctx`, built with
    `langchain_core.tools.StructuredTool.from_function`, and returns JSON-serializable dicts.
  - Read: `get_class_assignment_overview(assignment_id)`, `list_students(filter: Literal["all","flagged","commenters"])`,
    `get_student_overview(student_id)`, `get_assignment_summaries(student_id, last_n=6)`,
    `get_findings(student_id, assignment_id)`, `get_trends(student_id: str | None = None)`,
    `get_student_comments(student_id, since: str | None = None)`, `list_past_reports(student_id: str | None = None)`,
    `get_report(report_id)`, `get_submission_excerpt(student_id, assignment_id, segment: int)`
    (returns `wrap_untrusted("student_submission", segment_text)`; never stored)
  - Report: `get_report_status()`, `complete_step(step_id)`, `mark_student(student_id, status, note)`,
    `log_question(question, reason, student_id=None)`, `resolve_question(question_id, status, answer)`,
    `draft_overview(student_id, mode, teacher_note=None)` (calls `draft_overview` from Task 5 and stores it with `set_draft`)
  - Write (confirmed through an interrupt in Task 12): `save_teacher_comment(target_type, target_id, text, for_student=False)`
    (`via="analyst"`), `save_overviews(student_ids: list[str])` (saves those students' drafts as `teacher_reviewed`),
    `close_report()` (calls `close_complete`; refused unless `close_out` is current)
  - Every tool refuses a `student_id` that is not enrolled in `ctx.classroom_id`.

- [ ] **Step 1: Write the failing tests**
  - `test_tool_names_match_groups`: the names from `build_tools` equal the three tuples combined.
  - `test_excerpt_is_wrapped_and_not_stored`: the result contains `<student_submission>`, and the memory stores have no new rows.
  - `test_other_class_student_refused`.
  - `test_complete_step_returns_engine_reason`.
  - `test_close_report_refused_before_close_out`.
  - `test_past_reports_filter_by_student`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** `segment_fn` defaults to `review.v2.segment.segment`, so excerpt numbers match the finding segments.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `analyst: tools`.

---

### Task 12: Agent assembly and tracing

**Files:**
- Create: `agentic/src/agentic/analyst/agent.py`, `agentic/prompts/analyst/student_reader.v1.md`
- Modify: `agentic/src/agentic/tracing.py` (add `langchain_callbacks`, `configure(..., handler_factory=None)`)
- Test: `agentic/tests/analyst/test_agent.py`, `agentic/tests/test_tracing.py` (new cases)

**Interfaces:**
- Consumes: Tasks 7, 8, 9, 11.
- Produces:
  - `thread_id(teacher_id: str, classroom_id: str) -> str` returning `f"{teacher_id}:{classroom_id}"`
  - `build_analyst(ctx: AnalystContext, model: BaseChatModel, checkpointer) -> CompiledStateGraph`:
    `create_deep_agent(model=model, tools=build_tools(ctx), system_prompt=cfg.system_prompt, subagents=[student_reader], interrupt_on={name: True for name in WRITE_TOOLS}, checkpointer=checkpointer, middleware=[steps_middleware(ctx)])`.
    `student_reader` gets the read tools only, with prompt `analyst/student_reader.v1`, and returns a brief of 150 words or fewer.
  - `steps_middleware(ctx)`: a `langchain.agents.middleware.dynamic_prompt` that appends, every model call, the open
    report's `remaining_steps_text` and the current step's prompt text (or "No open report: answer questions." when
    there is none).
  - `run_config(teacher_id, classroom_id, report: Report | None) -> dict`: `configurable.thread_id`, `callbacks=tracing.langchain_callbacks()`,
    `metadata={"langfuse_session_id": thread_id, "classroom": …, "assignment": …, "report_id": …, "step": …, "config_hash": …}`
  - `tracing.langchain_callbacks() -> list`: `[]` when tracing is off. Otherwise `[handler_factory()]`, where the default
    factory imports `langfuse.langchain.CallbackHandler` lazily. Any error disables tracing and returns `[]`.

- [ ] **Step 1: Write the failing tests** (`ScriptedAgentModel`, `InMemorySaver`, memory stores):
  - `test_report_turn_injects_remaining_steps`: capture the system message the model received; it contains the current step's title.
  - `test_write_tool_interrupts`: a scripted `save_overviews` call stops with one pending interrupt, and nothing is saved yet.
  - `test_resume_approve_saves` / `test_resume_reject_saves_nothing` (decision format per Task 1).
  - `test_free_chat_without_report`.
  - `test_callbacks_receive_model_and_tool_events`: configure tracing with a fake `BaseCallbackHandler` factory that
    records `on_chat_model_start` and `on_tool_start`; one scripted turn with one tool call records both.
  - `test_callbacks_empty_when_off` and `test_callback_factory_error_disables_tracing`.
  - `live` `test_langfuse_trace_appears`: against the local instance, one turn, then flush, then query the Langfuse API for the
    session id; at least one trace.
- [ ] **Step 2: Run** `tests/analyst/test_agent.py tests/test_tracing.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS (the `live` test is deselected).
- [ ] **Step 5: Run the live trace test once by hand.** With Langfuse up and `.env` keys, run
  `.venv/Scripts/python -m pytest tests/analyst/test_agent.py -m live -q`. Expected: PASS.
- [ ] **Step 6: Commit** `analyst: deep agent, step middleware, Langfuse callbacks`.

---

### Task 13: Service endpoints and contract

**Files:**
- Create: `agentic/src/agentic/service/analyst_routes.py`
- Modify: `agentic/src/agentic/service/app.py` (call `register_analyst_routes(app, …)`; Postgres checkpointer
  `PostgresSaver.from_conn_string(s.database_url_local)` with `.setup()` at startup; tests pass an `InMemorySaver`),
  `contracts/agentic-api.yaml`
- Test: `agentic/tests/service/test_analyst_routes.py`

**Interfaces:**
- Consumes: Tasks 10, 12.
- Produces, all behind `service_token`, with `teacher_id` in the JSON body or query, as set by the backend:
  - `POST /classrooms/{cid}/analyst/messages` body `{teacher_id, text}` returns `text/event-stream`. Events:
    `text {delta}`, `tool {name}`, `confirm {id, tool, args}`, `step {steps}`, `error {type}`, `done {}`.
    Before running: `close_if_stale`, then `note_teacher_message` if a report is open.
  - `POST /classrooms/{cid}/analyst/confirmations/{id}` body `{teacher_id, decision: "approve"|"edit"|"reject", args?, message?}`
    returns the same event stream (resumes the interrupt).
  - `GET /classrooms/{cid}/analyst/thread?teacher_id=` returns `{messages: [{role, text, at}], report: {id, assignment_id, steps} | null, pending_confirmation: {id, tool, args} | null}`.
    Runs `close_if_stale` first.
  - `POST /classrooms/{cid}/analyst/reports` body `{teacher_id, assignment_id}` returns 201 `{report_id}`, or 409 if
    a report is already open for that assignment.
  - Errors: **409** when the thread is already streaming (one `threading.Lock` per thread id, non-blocking acquire), and
    **409** when the confirmation id isn't the pending interrupt. **404** for an unknown classroom. **403** when
    `teacher_id` isn't the class's teacher.

- [ ] **Step 1: Write the failing tests** (FastAPI `TestClient`, `ScriptedAgentModel`, memory stores, `InMemorySaver`):
  - `test_message_streams_text_and_done`.
  - `test_write_tool_emits_confirm_then_confirmation_resumes`.
  - `test_double_confirm_gets_409_and_saves_once` (Review Focus 1).
  - `test_concurrent_message_gets_409` (Review Focus 5: hold the lock, then post).
  - `test_thread_get_closes_stale_report` (Review Focus 2).
  - `test_wrong_teacher_403`, `test_missing_token_401`.
  - `test_start_report_201_then_409`.
- [ ] **Step 2: Run** `tests/service/test_analyst_routes.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Use `agent.stream(..., stream_mode=["messages", "updates"])` and map the chunks to events. After
  the stream ends, read `agent.get_state(config)` for pending interrupts and emit `confirm`. Add the four paths and their
  schemas to `contracts/agentic-api.yaml`.
- [ ] **Step 4: Run** the tests and the contract lint:
  `npx --yes @redocly/cli@1 lint contracts/agentic-api.yaml contracts/mock-lms-api.yaml`. Expected: PASS, lint clean.
- [ ] **Step 5: Commit** `service: analyst chat endpoints and contract`.

---

### Task 14: Terminal chat for local testing

**Files:**
- Modify: `agentic/src/agentic/__main__.py` (subcommand `analyst --classroom X [--teacher T]`)
- Test: `agentic/tests/test_cli.py` (new case)

**Interfaces:**
- Consumes: Tasks 10, 12.
- Produces: `python -m agentic analyst --classroom 2.00-control` opens a REPL on the class thread. It prints replies and
  step changes, and asks `approve/edit/reject?` on interrupts. `--teacher` defaults to the class's teacher. Uses the
  Postgres checkpointer.

- [ ] **Step 1: Write the failing test** `test_analyst_cli_one_turn`: feed `"hi\n"` then EOF via monkeypatched stdin with
  `FAKE_LLM=1` and memory deps. Output contains the scripted reply. Exit code 0.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `cli: analyst terminal chat`.

---

### Task 15: Lab scenario (one synthetic student and teacher)

**Files:**
- Create: `agentic_lab/src/agentic_lab/analyst_sim.py`, `agentic_lab/prompts/sim_teacher.v1.md`,
  `agentic_lab/prompts/sim_student.v1.md`, `agentic_lab/data/synthetic/analyst_sim/profiles.toml`
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (subcommand `analyst-sim`)
- Test: `agentic_lab/tests/test_analyst_sim.py`

**Interfaces:**
- Consumes: Tasks 4–13 through `agentic`'s public functions (the lab may import production).
- Produces:
  - `profiles.toml`: `[teacher]` (persona, how they plan reteaching, when they approve) and `[student.<hash prefix>]`
    (persona, plus an optional `engagement_note` such as "bored by the story" for chosen assignments). Growth areas and
    strengths come from the answer key, not the file.
  - `SimTeacher(chat: ChatModel, profile).reply(transcript: list[dict], pending: dict | None) -> TeacherTurn` where
    `TeacherTurn(message: str | None, decision: Literal["approve","edit","reject"] | None)`.
  - `SimStudent(chat, profile).comment(summary_body: str, assignment_id: str) -> str | None`
  - `run_scenario(course: str, student_prefix: str, assignments: int, max_turns: int = 40, live: bool = False) -> Path`:
    for each assignment in order: review the student's submission with `--persist` semantics, analyze, let the sim
    student comment on the released summary of the previous assignment, then drive the report until it closes or
    `max_turns` is hit (then `close_incomplete`). Writes a Markdown transcript to `reports_dir` and returns its path.
  - CLI: `python -m agentic_lab analyst-sim --course 2.00-control --student <prefix> --assignments 3 [--max-turns 40]`

- [ ] **Step 1: Write the failing tests** (fake models, memory stores):
  - `test_scenario_closes_each_report`: 2 assignments, so the transcript has 2 "Report closed" lines.
  - `test_max_turns_closes_incomplete`: a sim teacher that never approves leads to an `incomplete` close.
  - `test_student_comment_reaches_next_overview_prompt`.
- [ ] **Step 2: Run** `cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest tests/test_analyst_sim.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Run it live on 1 assignment, then 3**, against a scratch database (not 5441 or 5442). Read the
  transcript and check that the overviews reflect the sim teacher's plan, that the reports close, and that the
  `engagement_note` comment shows up as context.
- [ ] **Step 6: Commit** `lab: analyst scenario with a synthetic teacher and student`.

---

### Task 16: Docs

**Files:**
- Modify: `CLAUDE.md` (data rules, repo status commands), `agentic/README.md`, `agentic_lab/README.md`

- [ ] **Step 1: Update CLAUDE.md's data-sourcing rules.** Short quotes from student work may be saved in summaries and
  overviews. Full submission text is still fetched at run time and not stored. Student text in prompts is wrapped as
  untrusted. Add `python -m agentic analyst`, `write-overviews` and `python -m agentic_lab analyst-sim` to the command
  block.
- [ ] **Step 2: In `agentic/README.md`**, add a section on summaries and the analyst: `analyst.toml` (how to disable or add
  a step, and which changes need code), endpoints, the checkpointer, and tracing.
- [ ] **Step 3: Full test run** from `agentic/`: `.venv/Scripts/python -m pytest -q -m "db or not db" -rs` with Postgres
  up, then the lab tests. Expected: all pass, **0 skipped**.
- [ ] **Step 4: Run** `graphify update .`
- [ ] **Step 5: Commit** `docs: summaries and class analyst`.
