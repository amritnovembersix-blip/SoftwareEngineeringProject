# Assignment-Scoped Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (Justin chose inline execution, no subagents). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Add a `not_evident` verdict, assignment-targeted review scope, and assignment context for the reviewer, with an evaluation that measures the effect of the context.

**Architecture:**
- The assignment file grows `title`, `prompt` and `targets`.
- A `TargetFilter` Decorator stacks on the standards source.
- `LMSClient.get_assignment` carries the context to the `fetch` node.
- The strategies' prompts and verdict schema change.
- `verify`, the evaluation, the generator and the demo follow.

**Spec:** `docs/superpowers/specs/2026-10-05-assignment-scoped-review-design.md`

**Branch:** `feature/agentic-mvp`

## Global Constraints

- The constraints from `docs/superpowers/plans/2026-10-05-agentic-mvp.md` still apply. In particular: no essay text in reports, logs or errors; the import rule; test-first.
- **Verdicts** are exactly `meets`, `weakness` and `not_evident`. **Severities** are exactly `approaching`, `developing` and `beginning`, ranked `beginning > developing > approaching`.
- **`ASSIGNMENT_CONTEXT`** defaults to on. The CLI flag is `--assignment-context on|off`.
- **The rule text** in spec §4.4 is used verbatim.
- **Test command:** `agentic/.venv/Scripts/python -m pytest agentic/tests -q`

## Review Focus

1. **Assignment file with `targets` but no `prompt`:** the review still scopes to the targets, and the context block is simply omitted. → Task 4 test.
2. **The LLM returns `weakness` with severity `null` or `"severe"`:** dropped with `bad_severity`, never a finding. → Task 3 test.
3. **A target code that isn't in the loaded standards file** (typo): the review runs on the valid ones, and the evaluation lists the bad code as out of scope. → Task 2 test.
4. **Context switched off:** the prompt contains no assignment text at all. → Task 4 test.
5. **A labels file with a code outside the targets:** `generate-essays` exits 2, naming only the codes. → Task 6 test.

### Task 1: Assignment file v2 + `get_assignment`

**Files:**
- Modify: `dataset.py`, `lms/base.py`, `lms/file_client.py`
- Tests: `test_dataset.py`, `lms/test_file_client.py`

**Changes:**
- `AssignmentInfo` gains `id: str = "argument"`, `title: str | None = None`, `prompt: str | None = None`, `targets: list[str] = []`. Targets are stripped, and duplicates removed in order.
- `lms.base.Assignment(id: str, name: str, description: str | None = None)` and `LMSClient.get_assignment(course_id, assignment_id) -> Assignment`.
- `FileLMSClient.get_assignment` returns `id = dataset.assignment_id(v)`, `name = title or id`, `description = prompt`. An unknown course raises `LookupError`.

**Tests:**
- Round-trip of `targets`, `title` and `prompt`.
- A missing file gives `targets == []`.
- `get_assignment` maps title → name and prompt → description.

### Task 2: `TargetFilter` + scope wiring

**Files:**
- Modify: `standards/strand_filter.py` (add `TargetFilter`), `wiring.py`
- Tests: `standards/test_strand_filter.py`, `test_wiring.py`

**Changes:**
- `TargetFilter(inner, codes)`: `at_grade` keeps the codes that are present. `search` widens like `StrandFilter` does. It exposes `.codes`.
- `wiring.build_review_standards(s, version=None, strands=None)` returns `TargetFilter(StrandFilter(source, strands_resolved), targets)` when the assignment has targets, and otherwise the `StrandFilter` alone.
- `Reviewer.targets` gets the target list (empty when there are none).

**Tests:**
- `at_grade` and `search` keep only targets.
- A target code missing from the source is ignored (Review Focus 3).
- With targets present the scope is the targets; without them it's the strands.

### Task 3: Verdicts, severity, `not_evident`

**Files:**
- Modify: `models.py`, `review/strategies.py`, `review/nodes.py` (aggregate), `review/graph.py` (result field)
- Tests: `review/test_full_list.py`, `review/test_aggregate.py`, `review/test_graph.py`

**Changes:**
- `Observation.severity: str | None = None`.
- `Finding.severity: str | None = None`.
- `ReviewResult.not_evident: list[str] = []`.
- `StandardAssessment {standard_code, verdict, severity: str | None = None, evidence}`.
- `StrategyResult` gains `not_evident: list[str]` and `met_codes: list[str] | None` (for RAG: None means every standard without a finding).
- **Full-list guards:**
  - an unknown verdict is dropped as `bad_verdict:<code>`
  - a `weakness` with an invalid severity → `bad_severity:<code>` (Review Focus 2)
  - a `weakness` with no valid evidence → `no_valid_evidence:<code>`
- **`aggregate(observations, standards, met_codes=None)`:**
  - The severity is the highest among its observations.
  - When `met_codes` is given, `met` = exactly those codes; otherwise every standard without a finding (RAG).
- **RAG** observations have `severity=None`.

**Tests:**
- `not_evident` produces neither a finding nor a met standard.
- A `weakness` without severity is dropped.
- A finding's severity is the highest of its observations.
- The graph result carries `not_evident`.

### Task 4: Assignment context in prompts and fetch

**Files:**
- Modify: `config.py` (`assignment_context: bool = True`), `review/prompts.py`, `review/strategies.py` (`run(paragraphs, course_grade, assignment=None)`), `review/nodes.py` (`fetch` stores `assignment_context`), `review/state.py`, `review/graph.py` (`build_graph(..., use_context: bool = True)`), `wiring.py`
- Tests: `review/test_prompts.py` (new), `review/test_graph.py`, `test_config.py`

**Changes:**
- `prompts.assignment_block(assignment) -> str` produces `"Assignment (context only):\nTitle: …\n<prompt>"`. It returns `""` when `assignment` is None or has no description.
- `RULE` holds the spec §4.4 text verbatim.
- The assess, analyze and judge prompts take an `assignment` argument. The system prompt always includes the `not_evident` instruction; the `RULE` and the block are included only when the block is non-empty.

**Tests:**
- Context on: the prompt contains the assignment text and the rule.
- Context off, or no prompt: no assignment text appears (Review Focus 1 and 4).
- `fetch` calls `get_assignment` only when the context is on.

### Task 5: Jev with context; missed-weakness check on `meets` only

**Files:**
- Modify: `review/verify.py`, `review/nodes.py`
- Tests: `review/test_verify.py`

**Changes:**
- `build_request(..., assignment=None)` adds `state["assignment"] = {name, description}` when it is present.
- The `met:` questions cover only `met_standards`, which now holds only the `meets` codes; `aggregate` handles that.

**Tests:**
- The state includes the assignment when given.
- No `met:` question for `not_evident` codes.

### Task 6: Generator uses the assignment prompt; target check

**Files:**
- Modify: `synth/assignment.py`, `synth/generate_essays.py`, `__main__.py`
- Tests: `synth/test_generate.py`

**Changes:**
- `assignment_prompt(info)` returns `info.prompt` when it is present.
- `check_targets(labels, info) -> list[str]` returns the label codes outside the targets (empty when there are no targets).
- The CLI exits 2 with `labels use codes outside the assignment targets: <codes>`.

**Tests:**
- The essay prompt uses the teacher's prompt.
- The check finds bad codes.
- The CLI exits 2 (Review Focus 5).

### Task 7: Evaluation: context comparison, `not_evident` counts, recall by level

**Files:**
- Modify: `eval.py`, `__main__.py` (`--compare-context`, `--assignment-context`)
- Tests: `test_eval.py`, `test_cli.py`

**Changes:**
- `StrategyReport` gains `not_evident: dict[str, int]` and `recall_by_level: dict[str, float | None]`.
- `--compare-context` builds reviewers `{name: ctx on, f"{name}-noctx": ctx off}`.
- `format_report` prints both.

**Tests:**
- `not_evident` counts are aggregated.
- Recall by level comes from labels with levels 1, 2 and 3.
- The CLI `--compare-context` produces run names `full` and `full-noctx`.

### Task 8: Demo + library + docs

**Files:**
- Modify: `demo/app.py`, `demo_view.py`
- Create: `data/synthetic/classroom_1.01.assignment.json` (update), `classroom_1.02`–`1.04.assignment.json`
- Modify: `agentic/README.md`, `CLAUDE.md`, the spec
- Tests: `test_demo_app.py`, a test that every library file loads and every target code exists in `docs/standards/mls-ela-writing-v1.xlsx` at grade 9

**Changes:**
- The demo gets the Assignment expander, a severity badge, the Not-evident list, the context checkbox, and RL/RI checkboxes only when there are no targets.

**Tests:**
- AppTest in fake mode with a targeted assignment shows the "Assignment" expander and has no RL/RI checkboxes.
- The library test.

After all tasks: run the full suite, the SQL suite and the demo browser check, then commit.
