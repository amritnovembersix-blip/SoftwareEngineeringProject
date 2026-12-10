# Agentic Framework v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the single grade-level review with a v2 pipeline:
- typed routing (multiple choice by lookup; written work by grade-band reviewers);
- grade 6+ progressions;
- a root-cause step;
- strengths, saving of every verdict (migration V7), tunable config and teacher/admin settings;
- rate limits suited to free-tier testing;
- single-review runs and evaluation hooks.

**Architecture:** A new package, `agentic/review/v2/`, holds the LangGraph graph and its steps. Its building
blocks are:
- `BandReviewer` (one class; mode `per_standard` or `progression`) over a `BandScope` Decorator on
  `StandardsSource`;
- the `mc_lookup` and `root_cause` steps;
- the reused Jev `verify`.

Tuning lives in versioned TOML and prompt files under `agentic/config/` and `agentic/prompts/`. Teacher/admin
settings are TOML defaults plus Postgres overrides behind a `SettingsStore` Target. `review_one(...)` with
`ReviewOptions` is the single entry point used by the CLI, the service and the lab. The MVP pipeline stays
behind `REVIEW_PIPELINE=mvp`.

**Tech Stack:** Python 3.11+ (`tomllib`), LangGraph (`Send` fan-out), pydantic v2, psycopg 3, Flyway SQL,
FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-10-28-agentic-framework-v2-design.md`

**Prerequisite:** branch from (or after merging) `claude/synthetic-data-v2-a60736`. This plan uses its
`coursedata.py`, `CourseDirLMSClient`, the `Assignment.submission_type`/`items` fields,
`mls-ela-reviewable-v2.xlsx` and the v2 slice fixture data.

## Global Constraints

- Production never imports `agentic_lab`. `review/` and `service/` never import Adapter modules
  (`test_import_rule.py`). Add new Adapters (`settings/postgres_store.py`) to its lists.
- **No submission text** in Postgres, logs, error messages, run records or reports. The trace (which may echo
  submission text) lives only in memory and in a `--json` file the user asks for. Catch-alls print the exception
  class only.
- Limits:
  - observation `reason`: 1–12 words;
  - `finding.summary`, `strength_note` and link `rationale`: 1–40 words.

  Over-long model text is rejected and the entry dropped, never truncated mid-word into the database.
- Verdict codes: `meets | growth_area | not_evident`. Support levels: `approaching | developing | beginning`. The
  user-facing words live only in `display_label`. v2 code never uses "weakness" or "severity".
- Every standard belongs to exactly one reviewer in a profile, for any course grade from 3 to 12.
- Settings tiers:
  - `.env`: `REVIEW_PIPELINE` (`mvp|v2`, default `v2` from Task 9 on), `BANDS_PROFILE` (`full|lean`, default
    `full`), `LLM_TPM` and `LLM_RPD` (blank means unlimited);
  - tuning: `agentic/config/*.toml` and `agentic/prompts/*.v<N>.md`;
  - teacher/admin: `review-settings.toml` plus Postgres overrides.
- SASS never scores. Counts of evidence are allowed; no percent-correct anywhere.
- Every MVP test keeps passing unchanged.

## Review Focus

1. **Courses below grade 6** (grades 3–5): no progression reviewers, and no reviewer is called with zero
   standards (Task 6, Task 9).
2. **v2 pipeline on legacy 1.0x data**: no `submission_type` (defaults to `essay`) and no `reading_strand`
   (both RL and RI progressions). It must run end to end (Task 9).
3. **Malformed reviewer replies**: the same code twice, or `meets` and `growth_area` for the same code. Keep the
   first, record a `Dropped` for the rest. Never write two verdict rows for one standard (Task 6).
4. **A stale settings override**: an override row whose key is no longer in `review-settings.toml` is ignored
   when computing effective settings, and is still shown in history (Task 12).
5. **A prompt larger than the tokens-per-minute budget**: the limiter must not deadlock. It waits for a full
   empty window, then proceeds (Task 3).

---

### Task 1: Tuning config (`bands.toml`, `conditions.toml`, `pricing.toml`, prompt files)

**Files:**
- Create: `agentic/config/bands.toml`, `agentic/config/conditions.toml`, `agentic/config/pricing.toml`
- Create: `agentic/prompts/per_standard.v1.md`, `agentic/prompts/progression.v1.md`, `agentic/prompts/root_cause.v1.md`
- Create: `agentic/src/agentic/tuning.py`
- Modify: `agentic/src/agentic/config.py` (fields `review_pipeline: str = "mvp"`, `bands_profile: str = "full"`,
  `llm_tpm: int | None = None`, `llm_rpd: int | None = None`, `config_dir`, `prompts_dir`; validate pipeline
  `mvp|v2` and profile names at load); `.env.example`, `agentic/.env.example`
- Test: `agentic/tests/test_tuning.py`

**Interfaces:**
- Produces:
  - `ReviewerSpec(id: str, grades: tuple[int, int | Literal["course"]], strands: list[str], mode: Literal["per_standard","progression"], prompt: str, model: str | None)`.
    `prompt` is `"<name>.v<N>"`.
  - `Profile(name: str, reviewers: list[ReviewerSpec])`, `load_profile(config_dir, name) -> Profile`.
  - `load_conditions(config_dir) -> dict[str, list[str]]` (concept code without grade, e.g. `"L.1.A"` → list).
  - `load_pricing(config_dir) -> dict[str, tuple[float, float]]` (model id → USD per 1M input/output tokens).
  - `load_prompt(prompts_dir, ref: str) -> str` (FileNotFoundError naming `ref`).
  - `tuning_hash(profile, conditions, prompt_texts: dict[str, str]) -> str` (sha256 hex of canonical JSON).
  - `plan_reviewers(profile, course_grade: int) -> list[tuple[ReviewerSpec, int, int]]`: resolves `"course"` to the
    course grade's band upper bound (9 → 10; 11 → 12), drops reviewers whose range starts above the course grade,
    and caps 3–5 ranges at the course grade.
- Profiles:
  - `full`: `3-5-language` (L), `3-5-writing` (W), `3-5-reading` (R), all `[3, 5]`, `per_standard`;
    `6+-writing` (W) and `6+-reading` (RL, RI), both `[6, "course"]`, `progression`.
  - `lean`: `3-5-all` (L, W, R; `[3, 5]`; `per_standard`) and `6+-all` (W, RL, RI; `[6, "course"]`; `progression`).
- `conditions.toml`: at least `L.1.A`, `L.1.B`, `W.3.A`, `W.2.A`, `RL.1.A`, `RI.1.A`, `R.1.A`, with 3–6 conditions each
  (e.g. `"L.1.A" = ["intervening phrase", "compound subject", "tense shift", "pronoun far from antecedent"]`).
- Prompt templates use `string.Template` (`$standards`, `$segments`, `$assignment`, `$conditions`).
  - Standards lines are `- CODE | text`.
  - Progression groups are a `## GROUP` header followed by `- CODE (grade G) | sub-expectation`.
  - Segments are `[S1] text`.
  - Fakes and tests rely on these formats.

- [ ] **Step 1: Failing tests:**
  - Both profiles load.
  - Coverage, for each course grade 3–12 and both profiles: run `plan_reviewers`, then assign every reviewable
    code from `mls-ela-reviewable-v2.xlsx` with grade_min ≤ the course band to the reviewer whose range and
    strands contain it. Each code lands in **exactly one** reviewer.
  - `plan_reviewers(full, 4)` has no progression reviewers, and `3-5-*` is capped at 4.
  - `plan_reviewers(full, 11)` gives `6+-*` an upper bound of 12.
  - Every `conditions.toml` key is the concept of some catalog code.
  - A missing prompt file raises an error naming it.
  - `tuning_hash` changes when a prompt's text changes.
  - An invalid `REVIEW_PIPELINE` fails at `Settings.load`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Write prompt v1 texts in the MVP voice: judge against the standard, cite segments,
  12-word reasons, never quote the student. The progression prompt asks for the highest grade whose
  sub-expectation the work meets, judging the differences between grades' wording.
- [ ] **Step 4: Run, expect PASS** — `(cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tuning.py -q)`.
- [ ] **Step 5: Commit** — `"v2 tuning config: band profiles, conditions, pricing, prompt files"`

---

### Task 2: Standards for bands and progressions

**Files:**
- Modify: `agentic/src/agentic/models.py` (`StandardRef` + `strand: str = ""`, `sub_expectation: str | None = None`)
- Modify: `agentic/src/agentic/standards/repository.py` and `agentic/src/agentic/standards/fake.py` (fill the new fields;
  add `in_range`)
- Modify: `agentic/src/agentic/review/strategies.py` (`StandardsSource` Protocol + `in_range`) and
  `standards/strand_filter.py` (pass-through `in_range`)
- Create: `agentic/src/agentic/review/v2/__init__.py`, `agentic/src/agentic/review/v2/scope.py`
- Modify: `agentic/src/agentic/config.py` (default `standards_file` → `mls-ela-reviewable-v2.xlsx`)
- Test: `agentic/tests/review/v2/test_scope.py`, `agentic/tests/standards/test_repository.py` (db, extend)

**Interfaces:**
- Produces:
  - `StandardsSource.in_range(lo: int, hi: int) -> list[StandardRef]`: standards whose `grade_min >= lo` and
    `grade_max <= hi`, ordered by code. The Postgres SQL is
    `SELECT ... FROM standard WHERE grade_min >= %s AND grade_max <= %s`.
  - `BandScope(source: StandardsSource, lo: int, hi: int, strands: list[str])` with `standards() -> list[StandardRef]`
    (a Decorator: filters `in_range` by strand, taken from the code's second segment).
  - `Progression(group: str, steps: list[tuple[int, list[StandardRef]]])`; `progressions(refs) -> list[Progression]`:
    - groups by `strand.bigIdea.concept` (the code minus the grade prefix, first three segments);
    - steps are ordered by grade, keyed by `grade_min`;
    - consecutive grades whose normalized sub-expectation texts (whitespace collapsed, lower-cased) are
      identical merge into one step keyed by the lowest grade.
  - `in_memory_v2_standards(xlsx: Path) -> InMemoryStandards`: built with `loader.read_xlsx` +
    `normalize_rows` and a fake embedder. Used when `FAKE_LLM=1` with `REVIEW_PIPELINE=v2`, so no database is
    needed.

- [ ] **Step 1: Failing tests:**
  - `BandScope(src, 3, 5, ["L"])` returns only grade 3–5 L codes.
  - `progressions` on 7/8/9-10 `RI.1.A` gives one group, `RI.1.A`, with 3 steps.
  - On a fixture where 7 and 8 have identical text, 7 and 8 merge into one step keyed 7.
  - `9-10.W.2.A` and `6.W.2.A.a/b/c` share group `W.2.A`.
  - The repository `in_range` (db) matches.
- [ ] **Step 2–4:** fail → implement → pass; run the whole production suite (the MVP is unaffected).
- [ ] **Step 5: Commit** — `"Standards: in_range, BandScope, progressions; v2 catalog default"`

---

### Task 3: `ChatModel` usage, and limits on tokens per minute, requests per day and 429s

**Files:**
- Modify: `agentic/src/agentic/llm/base.py`, `agentic/src/agentic/llm/gemini.py`, `agentic/src/agentic/llm/fake.py`,
  `agentic/src/agentic/llm/ratelimit.py`, `agentic/src/agentic/wiring.py` (`_shared_limiter` carries tpm and rpd)
- Test: `agentic/tests/llm/test_ratelimit.py`, `agentic/tests/llm/test_gemini.py`, `agentic/tests/llm/test_fake.py`

**Interfaces:**
- Produces:
  - `Usage(input_tokens: int, output_tokens: int, estimated: bool)` (pydantic, in `llm/base.py`).
  - `ChatModel.complete(system, user, schema) -> tuple[T, Usage]`. `structured()` stays: it calls `complete` and
    drops the usage. Gemini reads `response.usage_metadata`. The fake estimates `len(text) // 4`.
  - `DailyQuotaExceeded(Exception)` (in `llm/base.py`; message: `"daily request budget reached"`).
  - `RateLimiter(rpm, tpm=None, rpd=None, clock, sleep, today=...)`:
    - `acquire(estimated_tokens: int = 0)` waits for an RPM slot and enough of the token budget (a sliding
      60-second window). A single estimate larger than `tpm` waits until the window is empty, then proceeds.
      It raises `DailyQuotaExceeded` *before* waiting once `rpd` calls have been made on the current date.
    - `record(actual_tokens, estimated_tokens)` corrects the window.
  - In Gemini, a 429 is retryable (existing `call_with_retries`). It honors a `Retry-After` hint when the error
    carries one; otherwise the existing backoff applies.

- [ ] **Step 1: Failing tests** (fake clock):
  - With tpm 1000, two 600-token calls: the second waits about 60 s.
  - A 5000-token call with tpm 1000 proceeds after the window clears, with no deadlock.
  - With rpd 2, the third call raises `DailyQuotaExceeded`, and the next day it resets.
  - A Gemini mock with `usage_metadata` returns that `Usage`.
  - A 429 then success makes 2 calls.
  - `structured` still returns just the model.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"ChatModel usage; tokens/minute and daily limits; 429 backoff"`

---

### Task 4: v2 models and `ReviewOptions`

**Files:**
- Modify: `agentic/src/agentic/models.py`, `agentic/src/agentic/lms/base.py` (`Assignment.reading_strand`),
  `agentic/src/agentic/lms/coursedir_client.py` (fill it from the curriculum module's strand)
- Create: `agentic/src/agentic/review/v2/options.py`
- Test: `agentic/tests/test_models.py`, `agentic/tests/lms/test_coursedir_client.py`, `agentic/tests/review/v2/test_options.py`

**Interfaces:**
- Produces (in `models.py`):
  - `Verdict(standard_code, verdict: Literal["meets","growth_area","not_evident"], support_level: Literal["approaching","developing","beginning"] | None, working_grade: int | None, notable_strength: bool = False, strength_note: str | None, segments: list[int] = [], confidence: float | None, reviewer: str)`.
    Validators:
    - `support_level` is required if and only if the verdict is `growth_area`;
    - `strength_note` has 1–40 words and only when `notable_strength`.
  - `FindingLink(finding_code: str, root_code: str, rationale: str)` (rationale 1–40 words).
  - `Finding` gains `support_level`, `confidence`, `condition`, `pattern: Literal["consistent","occasional"] | None`,
    `skill_state: Literal["missing","misapplied"] | None`.
  - `Observation` gains `level: Literal["sentence","paragraph","item","answer"] = "paragraph"`.
  - `ReviewResult` gains `pipeline: Literal["mvp","v2"] = "mvp"`, `submission_type: str = "essay"`,
    `verdicts: list[Verdict] = []`, `links: list[FindingLink] = []`, `usage: dict[str, Usage] = {}`,
    `prompt_versions: dict[str, str] = {}`, `settings_hash: str | None`, `tuning_hash: str | None`.
  - `Assignment.reading_strand: Literal["RL","RI"] | None = None`.
- `ReviewOptions(pipeline: str | None = None, profile: str | None = None, prompt_versions: dict[str, str] = {}, root_cause: bool | None = None, verify: bool | None = None, settings_override: dict = {})`,
  plus `resolve(s: Settings, defaults: dict) -> ResolvedOptions`. `ResolvedOptions` has concrete values: pipeline,
  profile, prompts per reviewer, root_cause, verify and the effective settings dict.

- [ ] **Step 1: Failing tests:**
  - The validators (growth area without a support level → error; a 41-word note → error).
  - A ReviewResult with all-default fields stays backward compatible: the MVP `Reviewer` builds it unchanged.
  - Coursedir gives a02 `reading_strand == "RL"` and a12 `"RI"`; the JSONL Adapter gives `None`.
  - `resolve` precedence: option > settings default.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"v2 models, Assignment.reading_strand, ReviewOptions"`

---

### Task 5: Teacher/admin setting defaults (`review-settings.toml`)

**Files:**
- Create: `agentic/config/review-settings.toml`, `agentic/src/agentic/settings/__init__.py`, `agentic/src/agentic/settings/base.py`
- Test: `agentic/tests/settings/test_settings_base.py`

**Interfaces:**
- Produces:
  - `SettingDef(key, type: Literal["int","bool","str"], default, min: int | None, max: int | None, choices: list | None, description, scope: Literal["system","classroom"] = "system", available: bool = True)`.
  - `load_defs(config_dir) -> dict[str, SettingDef]`.
  - `validate(defn, value) -> value` (ValueError naming the key and the rule; `available=false` with a non-default
    value → ValueError "not available").
  - `OverrideRow(key, value, changed_by, changed_at)`.
  - `SettingsStore` Protocol: `overrides() -> list[OverrideRow]` and `append(key, value, changed_by) -> OverrideRow`.
  - `InMemorySettingsStore`.
  - `effective(defs, rows) -> dict` (the latest row per key wins; keys not in `defs` are ignored).
  - `settings_hash(effective: dict) -> str` (sha256 of canonical JSON).
- Keys exactly as spec §3: `mc_finding_min_picks` (int, 2, 1–10), `root_cause_enabled` (bool, true),
  `notable_strengths_enabled` (bool, true), `extension_check_enabled` (bool, false, `available = false`).

- [ ] **Step 1: Failing tests:** defaults load; 0 and 11 are rejected for picks; `extension_check_enabled=true`
  → "not available"; the latest override wins; an unknown key in the rows is ignored (Review Focus 4); the hash
  is stable across dict ordering.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Teacher/admin settings: TOML defaults, validation, effective values"`

---

### Task 6: `BandReviewer`

**Files:**
- Create: `agentic/src/agentic/review/v2/schemas.py`, `agentic/src/agentic/review/v2/bands.py`
- Test: `agentic/tests/review/v2/test_bands.py`

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces:
  - Schemas: `SegmentEvidence(segment: int, reason: str)`;
    `StandardJudgment(standard_code, verdict, support_level: str | None, evidence: list[SegmentEvidence] = [], notable_strength: bool = False, strength_note: str | None)`;
    `PerStandardOut(judgments: list[StandardJudgment])`;
    `ProgressionJudgment(group, working_grade: int | None, support_level: str | None, evidence: list[SegmentEvidence] = [], notable_strength: bool = False, strength_note: str | None)`;
    `ProgressionOut(progressions: list[ProgressionJudgment])`.
  - `BandResult(reviewer_id, verdicts: list[Verdict], observations: list[Observation], dropped: list[Dropped], usage: Usage, calls: int, prompt_version: str, standards_count: int, raw: dict)`.
    `raw` is the parsed reply, for the trace only.
  - `BandReviewer(spec: ReviewerSpec, lo: int, hi: int, scope: BandScope, chat: ChatModel, template: str)` with
    `review(segments: list[str], segment_level: Literal["paragraph","answer"], assignment: Assignment | None, notable_strengths: bool) -> BandResult`.
    - Zero standards → returns an empty `BandResult` with no call (Review Focus 1).
    - **Per standard:**
      - 2 retries on an exception or invalid schema, then re-raise.
      - Codes missing from the reply get one follow-up call listing only them; any still missing get no verdict
        plus `Dropped(stage=f"band:{id}", reason="unjudged")`.
      - Unknown codes and duplicate codes after the first are dropped (Review Focus 3).
      - `growth_area` without a support level is dropped.
      - Reasons over 12 words are dropped.
      - Segment numbers out of range are dropped.
    - **Progression:**
      - `working_grade` is `None` (none met) or a step key in that group; anything else is dropped.
      - Derived per-standard verdicts: steps ≤ the working grade are `meets`; steps above it are `growth_area`
        with the progression's support level. Every code inside a merged step gets the step's verdict.
      - `working_grade` is set on every derived row.
      - A notable strength is attached to the highest met step's codes.
    - When `notable_strengths` is false, strength flags are stripped.
    - Observations are made for each growth-area evidence item (`level = segment_level`, `severity` = support
      level for aggregate reuse).

- [ ] **Step 1: Failing tests** (FakeChatModel scripted per schema):
  - Per standard: missing codes trigger one follow-up; a duplicate is dropped; an invalid schema twice then valid
    makes 3 calls; invalid three times raises.
  - Progression: in a grade-9 course, working grade 7 gives steps 6–7 `meets` and steps 8 and 9-10 `growth_area`;
    working grade 5 is dropped; `None` means all steps are growth areas.
  - Zero standards → no call.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"BandReviewer: per-standard and progression modes with guards"`

---

### Task 7: `mc_lookup`

**Files:**
- Create: `agentic/src/agentic/review/v2/mc.py`
- Test: `agentic/tests/review/v2/test_mc.py`

**Interfaces:**
- Produces: `mc_lookup(assignment: Assignment, answers: list[dict], min_picks: int) -> tuple[list[Verdict], list[Observation], list[Finding]]`:
  - A distractor pick gives an `Observation(level="item", paragraph=item index (1-based), standard_code=distractor standard, reason=misconception trimmed to 12 words at a word boundary)`.
  - Per standard touched by items or distractors:
    - `picks` = observations on it; `items` = the number of items whose own standard or any of whose
      distractors carries it.
    - Verdict: `growth_area` if `picks >= min_picks`; `meets` if picks == 0 and the item's own standard was
      answered correctly; otherwise `not_evident` (a single pick stays an observation only).
    - The support level comes from `picks / items`: ≥ 2/3 Beginning, ≥ 1/3 Developing, otherwise Approaching.
    - Confidence = `min(1.0, 0.5 + 0.1 * items) if picks == 0 else min(1.0, picks / items + 0.1 * (items - 1))`.
      This is a deterministic rule; record it in the docstring.
  - One finding per growth area: summary from its misconceptions (≤ 40 words), observation_count = picks.
  - No chat calls, and `reviewer = "mc-lookup"`.

- [ ] **Step 1: Failing tests:**
  - 1 pick → observation and `not_evident`, no finding.
  - 2 picks on 3 items → finding, Beginning (2/3).
  - `min_picks=3` with the same picks → no finding.
  - All correct → `meets`.
  - The reason is ≤ 12 words.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Multiple choice by distractor lookup (no LLM)"`

---

### Task 8: `root_cause`

**Files:**
- Create: `agentic/src/agentic/review/v2/root_cause.py` (+ schemas in `schemas.py`)
- Test: `agentic/tests/review/v2/test_root_cause.py`

**Interfaces:**
- Produces:
  - `RootLink(finding_code, root_code, rationale)` and
    `RootDetail(standard_code, condition: str | None, pattern: str | None, skill_state: str | None)`;
    `RootCauseOut(links: list[RootLink], details: list[RootDetail])`.
  - `needs_root_cause(findings: list[Finding], verdicts: list[Verdict]) -> bool`: true if some growth-area finding
    at grade ≥ 6 and some at grades 3–5 share at least one cited segment.
  - `RootCauseStep(chat, template, conditions: dict[str, list[str]])` with
    `run(findings, segments, standards: dict[str, StandardRef]) -> tuple[list[FindingLink], dict[str, RootDetail], list[Dropped], Usage]`.
    - It drops links whose ends aren't both findings, or that share no segment, or whose rationale is over 40 words.
    - It drops a condition not in its concept's vocabulary (the field is left null and a `Dropped` recorded).
    - An exception gives empty results plus `Dropped(stage="root_cause", reason=<class name>)`. It never raises.

- [ ] **Step 1: Failing tests:** no shared segment → `needs_root_cause` is false; an invented link is dropped; a
  condition outside the vocabulary is nulled; a chat exception gives no links and one Dropped.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Root-cause linking step"`

---

### Task 9: v2 graph, `review_one`, wiring, fakes and the service

**Files:**
- Create: `agentic/src/agentic/review/v2/state.py`, `agentic/src/agentic/review/v2/segment.py`,
  `agentic/src/agentic/review/v2/graph.py`, `agentic/src/agentic/review/v2/run.py`
- Modify: `agentic/src/agentic/wiring.py` (`build_reviewer` dispatch, `demo_fake_chat` v2 handlers,
  `build_course_reviewer`), `agentic/src/agentic/service/app.py` (multiple choice is skipped only when
  `pipeline == "mvp"`), `agentic/src/agentic/config.py` (`review_pipeline` default → `"v2"`)
- Test: `agentic/tests/review/v2/test_graph.py`, `agentic/tests/service/test_sweeps.py` (extend)

**Interfaces:**
- Consumes: Tasks 1–8; `review.verify.verify` (reused).
- Produces:
  - `segment(submission, assignment) -> tuple[list[str], Literal["paragraph","answer"]]`:
    - essay/paragraph → `html_to_paragraphs(body)`;
    - short answer → one segment per answer, formatted `"{item_id}: {item prompt} — answer: {text}"`.
  - `build_v2_graph(lms, standards: StandardsSource, chat, decision, conditions, templates, options: ResolvedOptions)`.
    The nodes are `fetch → route` → (`mc` | `segment → plan → bands (Send per reviewer) → merge → root_cause → aggregate → verify`) `→ END`.
    - `merge` concatenates verdicts and observations. A code judged by two reviewers is a configuration bug:
      raise `ValueError` naming the code.
    - `aggregate` reuses `nodes.aggregate` for findings from growth-area observations, and copies the support
      level onto findings.
    - `verify` passes findings plus notable strengths (as `MetStandard`) to `verify()`. It maps `p_correct` →
      finding/verdict confidence and `p_met` → strength confidence.
  - `ReviewerV2` with the same `run(ref) -> ReviewResult` / `stream(ref)` as `Reviewer`. The result fills
    `pipeline="v2"`, verdicts, links, usage, prompt_versions, `tuning_hash`, `settings_hash`, `submission_type`, and
    `trace = {"reviewers": {id: {prompt, standards_count, tokens, seconds, reply}}}`.
  - `review_one(s: Settings, course_id, assignment_id, user_id, options: ReviewOptions, store: SettingsStore | None = None, conn=None) -> ReviewResult`.
    It resolves the submission ref through the LMS, resolves options against the effective settings (the store
    when given, else the TOML defaults), builds the graph and runs it.
  - `wiring.build_reviewer(...)` returns `ReviewerV2` when the pipeline is `v2`. The fake chat answers
    `PerStandardOut` (first listed code `growth_area`/`developing` citing S1, the rest `meets`), `ProgressionOut`
    (each group's working grade = the lowest step), and `RootCauseOut` (empty).

- [ ] **Step 1: Failing tests** (fakes, no DB):
  - A grade-9 essay on the full profile runs 5 band calls; lean runs 2.
  - Multiple choice makes 0 chat calls and gives verdicts.
  - Short answer gives one segment per answer.
  - A grade-4 course runs only the `3-5-*` reviewers (Review Focus 1).
  - A JSONL 1.0x essay runs with RL and RI progressions (Review Focus 2).
  - A duplicate assignment of a code across reviewers raises.
  - With `root_cause=False` there is no root-cause call.
  - The trace has an entry per reviewer.
  - A coursedir sweep under `REVIEW_PIPELINE=v2` reviews MC instead of skipping it, while `mvp` still skips.
- [ ] **Step 2–4:** fail → implement → pass; full production suite.
- [ ] **Step 5: Commit** — `"v2 review graph, review_one, wiring and fakes"`

---

### Task 10: Migration V7

**Files:**
- Create: `db/migrations/V7__review_v2.sql`
- Modify: `db/tests/verify_schema.sql`

**Interfaces:**
- Produces exactly spec §2:
  - `verdict` (with checks: `support_level` iff growth_area; strength_note word count via `word_count()` 1–40 iff
    notable_strength; index `(standard_id, verdict)`);
  - `finding` columns with value checks;
  - `finding_link` plus a trigger `finding_link_same_submission`;
  - `observation.level` check widened (drop and re-add the constraint by name);
  - `submission` columns;
  - `review_setting_override` (append-only by convention, with a comment);
  - `display_label(kind, code, label, PRIMARY KEY (kind, code))`, seeded with the spec's 7 rows.
- `verify_schema.sql`: each new check rejects a bad row; the trigger rejects a cross-submission link; the labels
  are present.

- [ ] **Step 1:** Write the `verify_schema.sql` additions first (they fail on V6).
- [ ] **Step 2:** Run (Docker): `docker compose up --exit-code-from flyway flyway`, then the `verify_schema.sql` command from
  CLAUDE.md. Expect FAIL before V7.
- [ ] **Step 3:** Write V7.
- [ ] **Step 4:** Rerun → PASS. (If Docker is unavailable in the executing session, stop and hand this step to
  Justin with the commands; don't skip it.)
- [ ] **Step 5: Commit** — `"Migration V7: verdicts, finding detail, links, settings overrides, display labels"`

---

### Task 11: `PostgresResultsWriter` for v2, and a compatibility test

**Files:**
- Modify: `agentic/src/agentic/results/postgres_writer.py`, `agentic/src/agentic/results/reset.py` (delete `verdict` and
  `finding_link` rows too)
- Test: `agentic/tests/results/test_postgres_writer.py` (db, extend), `agentic/tests/results/test_backend_compat.py` (db)

**Interfaces:**
- `save(result, trigger)`: when `result.pipeline == "v2"`, in the same transaction it also writes:
  - `verdict` rows (`standard_id` looked up by code; unknown codes raise before any write);
  - the finding columns;
  - `finding_link` (by finding standard code within this submission);
  - observation `level`;
  - the `submission` columns (`usage` serialized without anything from the trace).

  MVP results are written exactly as before. **The trace is never read by the writer.**
- Compatibility test: run the team backend's current findings query (copied verbatim into the test from
  `Backend/app/routers/findings.py` at team `main`, with the source commit in a comment) against a v2-saved
  submission. It returns only growth-area findings, never strength rows, and returns the same columns.

- [ ] **Step 1–4:** failing db tests (rows written; a failed save leaves no rows; reset removes the new tables;
  the compatibility query) → implement → pass with `-m db`.
- [ ] **Step 5: Commit** — `"Persist v2 results; reset covers new tables; backend compatibility test"`

---

### Task 12: Settings API, Postgres override store, `paused` runs

**Files:**
- Create: `agentic/src/agentic/settings/postgres_store.py` (an Adapter; add it to `test_import_rule.py`)
- Modify: `agentic/src/agentic/service/app.py`, `agentic/src/agentic/service/runs.py`, `agentic/src/agentic/wiring.py`
  (`build_settings_store`), `contracts/agentic-api.yaml`
- Test: `agentic/tests/service/test_settings_api.py`, `agentic/tests/settings/test_postgres_store.py` (db),
  `agentic/tests/service/test_sweeps.py` (extend)

**Interfaces:**
- `PostgresSettingsStore(conn)` implements `SettingsStore` against `review_setting_override`.
  `build_settings_store(s)` returns an `InMemorySettingsStore` when `FAKE_LLM=1`, else Postgres.
- Endpoints, bearer auth: `GET /settings`, `PUT /settings/{key}` (`{value, changed_by}`; 404 for an unknown key,
  422 for an invalid value with `details.fields`), `GET /settings/{key}/history`. Shapes as spec §3.
- Each review in the service calls `review_one` with the store, so it takes a snapshot at its start.
- `Run` gains `paused: Literal["daily_quota"] | None = None`. When `DailyQuotaExceeded` escapes a review, that
  review's run (webhook) or the sweep stops claiming further refs. The run finishes `status="succeeded"`,
  `paused="daily_quota"`, with counts as completed. Submissions not reviewed are simply unreviewed (nothing is
  claimed in Postgres).
- Contract: the settings paths and schemas, plus `Run.paused`. Lint with redocly.

- [ ] **Step 1: Failing tests:**
  - GET lists 4 keys with source `default`.
  - PUT `mc_finding_min_picks=3` → GET shows `override`; history has 1 row.
  - PUT 0 → 422; PUT for an unknown key → 404; PUT `extension_check_enabled=true` → 422.
  - A sweep whose fake chat raises `DailyQuotaExceeded` on the 2nd submission ends with `paused="daily_quota"`
    and `completed_count=1`.
  - A settings change mid-sweep doesn't change an already-started review's `settings_hash`.
- [ ] **Step 2–4:** fail → implement → pass; lint the contract.
- [ ] **Step 5: Commit** — `"Settings API with Postgres overrides; runs pause on daily quota"`

---

### Task 13: Single-review CLI

**Files:**
- Modify: `agentic/src/agentic/__main__.py`, `agentic/README.md`
- Test: `agentic/tests/test_cli.py` (extend)

**Interfaces:**
- `review` accepts either the legacy positional `student` (1.0x; unchanged) or
  `--course <v> --assignment <file id> --student <hash prefix>` (v2 data). Flags: `--pipeline`, `--profile`,
  `--prompt <reviewer>=<version>` (repeatable), `--no-root-cause`, `--no-verify`, `--persist`, `--json <path>`.
  - It resolves the hash prefix against the course roster: an ambiguous or unknown prefix → exit 2 naming the
    prefix.
  - It calls `review_one`. It prints a summary: verdict counts by reviewer, findings with support level and root
    links, strengths, tokens and calls.
  - `--json` writes `result.model_dump_json(indent=2)` including the trace.
  - `--persist` saves through the writer. Without it nothing touches Postgres (with `FAKE_LLM=1` and no
    `--persist`, no DB connection is opened).

- [ ] **Step 1: Failing tests:**
  - `review --course 2.00-control --assignment ela9v2-a02 --student <prefix> --json out.json` under `FAKE_LLM=1`
    writes a JSON file with `pipeline == "v2"`, a trace entry per reviewer, and nothing persisted (the writer is
    monkeypatched to assert it isn't called).
  - `--prompt 3-5-language=v2` with a missing file → exit 2 naming it.
  - `--prompt` with an existing v2 file changes `tuning_hash`.
  - The legacy `review <student>` output is unchanged.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"review: single v2 runs with options and --json"`

---

### Task 14: Evaluation hooks (lab)

**Files:**
- Create: `agentic_lab/src/agentic_lab/eval_v2.py`
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (`evaluate --course` routes to v2 evaluation;
  `--classroom` keeps the MVP path)
- Test: `agentic_lab/tests/test_eval_v2.py`

**Interfaces:**
- `evaluate_course(s, version, through_week: int | None, options: ReviewOptions, repeat: int = 1, students: int | None) -> EvalV2Report`
  reviews each released submission through `review_one` (no persisting) and compares against
  `answer_key/expected/`. It reports:
  - `growth`: precision and recall, exact and concept (`concept_of`), by reviewer and by submission type;
  - `support_confusion`: planned level × `support_level` counts;
  - `working_grade`: exact and within-1 rates against the answer key grade (the highest grade whose family
    level is 0, from `trajectory.jsonl` + `skill_families.json`);
  - `links_family_consistent`: the share of links whose two codes are in one family;
  - `strength_contradictions`: strengths on planted growth codes;
  - `unplanted_confirmed`: growth codes not planted but listed in the generator's `fidelity.jsonl` `extra`;
  - `cost`: calls, tokens, and USD via `pricing.toml`;
  - `agreement` (repeat > 1): per-standard verdict agreement across runs.

  Fidelity-failed submissions are excluded from the headline numbers and counted separately. JSON plus Markdown
  reports go to `reports_dir`, with codes and counts only.

- [ ] **Step 1: Failing tests** (`FAKE_LLM=1`, a small coursedir fixture with an answer key): each metric is
  computed on hand-made results; `repeat=2` with deterministic fakes gives agreement 1.0; the fidelity-failed
  submission is excluded.
- [ ] **Step 2–4:** fail → implement → pass; full lab suite.
- [ ] **Step 5: Commit** — `"evaluate --course: v2 metrics, cost, repeat agreement"`

---

### Task 15: Docs, class diagram, RFC, live smoke test

**Files:**
- Modify: `docs/sass_agentic_class_diagram.puml` (`BandReviewer`, `BandScope`, `RootCauseStep`, `McLookup`, `Verdict`,
  `FindingLink`, `ReviewOptions`, `SettingsStore` + Adapters, `ReviewerV2`), `agentic/README.md` (pipeline,
  profiles, settings API, single runs, limits), `docs/rfcs/2026-10-26-data-v2-team-impact.md` ("Framework v2"
  section per spec §7), `CLAUDE.md` (pipeline commands)
- Test: `agentic/tests/test_live.py` (a `live` test: one v2-slice submission through `review_one` with real keys;
  assert `pipeline == "v2"`, at least one verdict per planned reviewer, and usage recorded)

- [ ] **Step 1:** Write the docs, diagram and RFC section.
- [ ] **Step 2:** Run the live test (needs keys): `(cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_live.py -m live -k v2 -q)`.
  Expected PASS. If no keys are available in the executing session, leave it for Justin and say so.
- [ ] **Step 3:** Run both full suites, plus `-m db` where Docker is available.
- [ ] **Step 4: Commit** — `"Framework v2 docs, class diagram, RFC section, live smoke test"`
