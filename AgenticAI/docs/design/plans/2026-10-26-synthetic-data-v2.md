# Standards Catalog and Synthetic Data v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the v2 standards catalog, the course-folder data format with its production Adapter, and a
deterministic plus LLM generator that produces a two-module, twin-classroom semester of synthetic submissions
with a layered answer key.

**Architecture:** Production (`agentic/`) gains file models for the course-folder format (`coursedata.py`), a
`CourseDirLMSClient` Adapter behind the existing `LMSClient` Target, wiring by `LMS_SOURCE`, a
multiple-choice skip in the service, and a v2 seeder. The lab (`agentic_lab/`) gains the reviewability
builder, skill-family layering, student and trajectory building (`build-course`, no LLM), and the submission
generator with a fidelity checker (`generate-course`). Production never imports the lab.

**Tech Stack:** Python 3.11+, pydantic v2, openpyxl, psycopg 3, FastAPI, pytest; the `ChatModel` Target
(Gemini or another provider) for generation.

**Spec:** `docs/superpowers/specs/2026-10-26-synthetic-data-v2-design.md`

## Global Constraints

- Production never imports `agentic_lab` (`agentic/tests/test_import_rule.py`); `review/`, `service/` and
  `__main__.py` never import Adapter modules directly.
- No submission text in logs, errors, Postgres or reports. Errors name files, fields, ids and hashes only.
  Catch-alls print the exception class only (existing pattern in `__main__.py`).
- Production code never opens anything under `answer_key/` or `skill_families.json`.
- No vendor, model id or key hard-coded. Generation uses `SYNTH_LLM_PROVIDER`, `SYNTH_LLM_MODEL`,
  `SYNTH_LLM_API_KEY`, `SYNTH_LLM_RPM`, each falling back to the matching `LLM_*` value.
- Files are written UTF-8 with `newline="\n"`; JSONL timestamps as `YYYY-MM-DDTHH:MM:SSZ` (the existing `_line`).
- Levels: 0 meets (absent from files), 1 Approaching, 2 Developing, 3 Beginning.
- Default seed 2027. Course `start_date` Monday 2027-01-11; due time 23:59 `America/Chicago`.
- Legacy 1.00–1.02 data and every existing test keep working; `LMS_SOURCE` defaults to `jsonl`.
- LMS assignment ids served by the Adapter are `<file id>@<version>`, e.g. `ela9v2-a05@2.00-control`.

## Review Focus

1. **Windows timezone:** due dates use `zoneinfo("America/Chicago")`, which needs `tzdata` on Windows (already a
   dependency). A test pins the a02 due date in UTC (Task 2).
2. **Unknown course or assignment over HTTP:** a webhook or sweep naming a course or assignment that the
   folder doesn't have must give 422/LookupError, not a 500 or a traceback with paths (Task 3, Task 4).
3. **Partially assigned work:** intervention assignments go to a subset of students. `list_submissions` must
   return only the rows that exist, and the seeder must not invent submissions (Task 3, Task 5).
4. **Interrupted generation:** a re-run after a crash must not duplicate submission rows or fidelity rows, and
   must rewrite `expected/` consistently (Task 10).
5. **Catalog drift:** a family, quirk-pool or target code missing from the reviewable catalog must fail
   `build-course` up front, listing the codes, not halfway through generation (Task 7).

---

### Task 1: Reviewability catalog and `build-standards`

**Files:**
- Create: `agentic_lab/src/agentic_lab/standards_v2.py`
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (add `build-standards`)
- Create: `agentic/standards/reviewability-v2.csv`, `agentic/standards/mls-ela-reviewable-v2.xlsx` (generated)
- Test: `agentic_lab/tests/test_standards_v2.py`

**Interfaces:**
- Consumes: `agentic.standards.loader.read_xlsx`, `normalize_rows`, `StandardRow`.
- Produces:
  - `ReviewabilityRow(code: str, reviewable: bool, reason: str)` (pydantic)
  - `draft_reviewability(rows: list[StandardRow]) -> list[ReviewabilityRow]`
  - `read_reviewability(path: Path) -> dict[str, ReviewabilityRow]`
  - `reviewable_codes(path: Path) -> set[str]` (used by Tasks 7, 8)
  - `build_reviewable_xlsx(source: Path, csv_path: Path, out: Path) -> int` (rows written)
  - Constants `REVIEWABILITY_CSV`, `REVIEWABLE_XLSX` (paths under `agentic/standards/`)

- [ ] **Step 1: Write the failing tests**

```python
def test_drops_rf_and_sl_strands(): ...      # rows with strand_code RF/SL are absent from the draft
def test_rule_tags():
    tags = {r.code: r for r in draft_reviewability(rows_from_corpus())}
    assert tags["3.L.1.B.a"].reviewable is False and "legib" in tags["3.L.1.B.a"].reason   # write legibly
    assert tags["3.L.1.B.l"].reviewable is False                                           # alphabetical order
    assert tags["5.W.1.D.b"].reviewable is False                                           # keyboarding
    assert tags["3.L.1.A.e"].reviewable is True                                            # subject/verb agreement
    assert tags["9-10.RI.1.A"].reviewable is True
def test_draft_covers_every_r_rl_ri_w_l_row(): ...   # len == count of those strands in the corpus
def test_build_xlsx_keeps_only_reviewable(tmp_path): ...  # loader.normalize_rows(read_xlsx(out)) codes == reviewable set
def test_build_refuses_csv_missing_codes(tmp_path): ...   # ValueError naming the first missing code
```

- [ ] **Step 2: Run, expect FAIL** — `agentic/.venv/Scripts/python -m pytest agentic_lab/tests/test_standards_v2.py -q` → import error.

- [ ] **Step 3: Implement.** Rules are case-insensitive substring matches on the sub-expectation (else the
  MLS description). Each rule has its own reason string: `legib`, `cursive`, `alphabetiz`/`alphabetical order`,
  `dictionary`/`glossary`/`thesaurus`/`reference materials`/`reference sources`, `keyboard`, `technology`,
  `generate a list`, `take simple notes`/`notes`, `bibliograph`. The first matching rule wins; otherwise
  `reviewable=True, reason=""`. The xlsx keeps the source header and copies whole rows whose normalized code
  is reviewable. CLI: `build-standards [--overwrite]`. It drafts the CSV only if it is absent, or with
  `--overwrite`, then always builds the xlsx from the CSV on disk and prints counts.

- [ ] **Step 4: Run, expect PASS.** Then run `python -m agentic_lab build-standards` and commit both generated files.

- [ ] **Step 5: Commit** — `git commit -m "Standards v2: reviewability draft rules, build-standards, generated catalog"`

- [ ] **Step 6: Human checkpoint (Justin).** Review `reviewability-v2.csv` row by row and edit by hand, then
  rerun `build-standards` (without `--overwrite`) and commit `"Standards v2: hand-reviewed reviewability"`. Tasks 7–8
  read this file, so finish this before Task 7's acceptance test is expected to pass.

---

### Task 2: Course-folder file models (production)

**Files:**
- Create: `agentic/src/agentic/coursedata.py`
- Test: `agentic/tests/test_coursedata.py`, fixture folder `agentic/tests/data/coursedir/` (tiny curriculum: 1 MC +
  1 paragraph + 1 short answer; one course with 2 students; an `answer_key/` with a sentinel file)

**Interfaces:**
- Produces (pydantic models, `extra="forbid"`):
  - `Module(id, title, strand: Literal["RL","RI"], weeks: tuple[int, int])`
  - `Curriculum(id, grade: int, modules: list[Module], assignments: list[str])`
  - `Choice(key, text, correct: bool = False, misconception: str | None, standard: str | None)`; validator: a
    choice is either `correct` or has both `misconception` and `standard`.
  - `Item(id, standard, prompt: str | None, stem: str | None, choices: list[Choice] = [])`
  - `DueOffset(week: int, day: Literal["mon","tue","wed","thu","fri"])`
  - `AssignmentFile(id, module, week, kind: Literal["regular","intervention"], type: Literal["essay","paragraph","short_answer","multiple_choice"], title, prompt, text_id, due_offset, assigned_to: list[str] | None, targets: list[str] = [], notes: dict[str,str] = {}, items: list[Item] = [])`;
    validator: MC items have exactly one correct choice; `short_answer` and `multiple_choice` need items;
    `essay` and `paragraph` have none.
  - `CourseFile(id, name, grade, subject: Literal["ela"], teacher_id, period, start_date: date, arm: Literal["control","intervention"], curriculum, twin: str | None)`
  - `RosterRow(student_hash)`
  - `InterventionRow(id, week, kind: Literal["class_lesson","small_group","individual"], students: list[str] | Literal["all"], families: list[str], standards: list[str], assignment_id: str | None, description)`
  - `ItemAnswer(item_id, text: str | None = None, choice: str | None = None)`
  - `SubmissionRow(student_hash, submission_id, attempt, assignment_id, course_id, submitted_at: datetime, paragraphs: list[str] | None = None, answers: list[ItemAnswer] | None = None)`;
    validator: exactly one of `paragraphs`/`answers`.
  - `CourseDir(data_dir: Path, version: str)` with `course() -> CourseFile`, `curriculum() -> Curriculum`,
    `assignments() -> list[AssignmentFile]` (curriculum order, then the course's own `assignments/` by id),
    `assignment(file_id) -> AssignmentFile` (LookupError if unknown), `roster() -> list[RosterRow]`,
    `interventions() -> list[InterventionRow]`, `submissions(file_id) -> list[SubmissionRow]` (empty list if no file),
    `text(text_id) -> str`.
  - `due_at(start: date, offset: DueOffset) -> datetime` (UTC-aware)
  - `lms_assignment_id(file_id: str, version: str) -> str` and `file_assignment_id(lms_id: str) -> tuple[str, str]`
    (`"ela9v2-a05@2.00-control"` ⇄ `("ela9v2-a05", "2.00-control")`; ValueError without `@`)
  - Path helpers: `course_path(data_dir, version)`, `curriculum_path(data_dir, curriculum_id)`.
  - Every read goes through `dataset.read_rows`/a JSON helper that never echoes content (reuse the existing
    pattern: raise outside `except`, name file and field).

- [ ] **Step 1: Write failing tests** — includes `test_due_at_a02()`:
  `due_at(date(2027,1,11), DueOffset(week=1, day="fri")) == datetime(2027,1,16,5,59,tzinfo=timezone.utc)`
  (Friday 23:59 CST = Saturday 05:59 UTC); `wed` of week 3 → 2027-01-28 05:59 UTC; MC with two correct
  choices → ValueError naming the file; a submission with both `paragraphs` and `answers` → ValueError;
  `CourseDir` on the fixture never opens `answer_key/` (patch `builtins.open` and `Path.read_text`, assert no path
  contains `answer_key`); the id round trip.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** with `zoneinfo.ZoneInfo("America/Chicago")`.
- [ ] **Step 4: Run, expect PASS** — `(cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_coursedata.py -q)`
- [ ] **Step 5: Commit** — `"Course-folder data models (coursedata.py)"`

---

### Task 3: `LMSClient` Target additions and `CourseDirLMSClient`

**Files:**
- Modify: `agentic/src/agentic/lms/base.py`
- Create: `agentic/src/agentic/lms/coursedir_client.py`
- Modify: `agentic/tests/test_import_rule.py` (add `"agentic.lms.coursedir_client"` to `FORBIDDEN` and
  `"coursedir_client"` to `ADAPTER_MODULES["lms"]`)
- Modify: `contracts/mock-lms-api.yaml` (lab-draft `Submission.answers`, `Assignment.items`; document ids)
- Test: `agentic/tests/lms/test_coursedir_client.py`

**Interfaces:**
- Consumes: Task 2 `CourseDir`, `due_at`, `lms_assignment_id`, `file_assignment_id`.
- Produces:
  - `base.Assignment` gains `submission_type: Literal["essay","paragraph","short_answer","multiple_choice"] = "essay"`,
    `due_at: datetime | None = None`, `items: list[dict] = []` (each item as `Item.model_dump()`).
  - `base.Submission` gains `answers: list[dict] = []` (`{"item_id", "text"}` or `{"item_id", "choice"}`).
  - `CourseDirLMSClient(data_dir: Path, version: str)` implementing `LMSClient`:
    - `get_course(course_id)` → `Course(id, name, subject="ela", grade_level=course.grade)`; LookupError unless
      `course_id == f"classroom_{version}"`.
    - `get_assignment(course_id, assignment_id)` takes the LMS id. LookupError if `@version` doesn't match.
      Returns `name=title`, `description=prompt`, `notes`, `submission_type`, `due_at`, `items`.
    - `get_submission(course_id, assignment_id, user_id)` → the latest attempt; LookupError if none.
    - `list_submissions(course_id, assignment_id=None)` → latest attempt per (assignment, student), sorted, with
      `assignment_id` as the LMS id.
    - `body`: essay/paragraph → `<p>…</p>` per paragraph (html-escaped, as `jsonl_client._submission`);
      short_answer → `<p>{item_id}: {text}</p>` per answer; MC → `""`.

- [ ] **Step 1: Failing tests** — each type's `body`/`answers`; `list_submissions` on an intervention assignment
  with `assigned_to` = 1 of 2 students returns 1 row; unknown course/assignment → LookupError whose message
  contains no path; assignment id without `@` → LookupError; no read under `answer_key/`; MC `items` include
  misconceptions.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Mirror `jsonl_client.py` structure. Contract: add the two fields with
  `description: "Lab draft (SASS v2 data). Shared contract: pending team review."`
- [ ] **Step 4: Run, expect PASS**, plus `tests/test_import_rule.py` and `tests/lms/` all green, and
  `npx --yes @redocly/cli@1 lint contracts/mock-lms-api.yaml`.
- [ ] **Step 5: Commit** — `"CourseDirLMSClient Adapter and additive LMS Target fields"`

---

### Task 4: Wiring by `LMS_SOURCE`, and skipping multiple choice in the service

**Files:**
- Modify: `agentic/src/agentic/config.py` (`lms_source: str = "jsonl"`)
- Modify: `agentic/src/agentic/wiring.py` (`build_lms`, `list_course_ids`)
- Modify: `agentic/src/agentic/service/runs.py` (`SkipReason` + `"unsupported_type"`)
- Modify: `agentic/src/agentic/service/app.py` (`review`, `sweeps`)
- Modify: `contracts/agentic-api.yaml` (skip enum + description line)
- Modify: `.env.example`, `agentic/.env.example` (add `LMS_SOURCE=`)
- Test: `agentic/tests/test_wiring.py`, `agentic/tests/service/test_sweeps.py`, `agentic/tests/service/test_app.py`

**Interfaces:**
- Consumes: Task 3 Adapter.
- Produces:
  - `build_lms(s, version)` returns `CourseDirLMSClient` when `s.lms_source == "coursedir"`, else `JsonlLMSClient`;
    any other value → `ValueError("unknown LMS_SOURCE ...")`.
  - `list_course_ids(s)`: for coursedir, `classroom_<name>` for each folder in `data_dir/courses/` containing `course.json`.
  - `SkipReason` includes `"unsupported_type"`.
  - Service: in `sweeps`, a listed submission whose assignment (`make_lms(...).get_assignment`, cached per
    assignment) has `submission_type == "multiple_choice"` is skipped with `unsupported_type`. In `review` (the
    webhook path), the same check happens before running the reviewer, and the run finishes `succeeded` with
    `skipped_count=1`.
  - Reviews of v2 courses use strands W only (no `classroom_<v>.assignment.json` exists, so
    `resolve_strands` falls back). Document this in `agentic/README.md`. No code change.

- [ ] **Step 1: Failing tests** — `build_lms` per source; `list_course_ids` on the Task 2 fixture; a sweep over the
  fixture course gives 1 skip `unsupported_type` (the MC submission) and refs for the rest (fake reviewer); the
  webhook for the MC submission returns 202 and the run ends `succeeded` with that skip; a webhook for an unknown
  course gives a run `failed` with error class `LookupError` (existing behavior, now asserted for coursedir);
  `LMS_SOURCE` unset keeps the 1.0x tests green.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole production suite: `(cd agentic && ../agentic/.venv/Scripts/python -m pytest -q)` → PASS; lint `contracts/agentic-api.yaml`.
- [ ] **Step 5: Commit** — `"LMS_SOURCE=coursedir wiring; skip multiple choice (unsupported_type)"`

---

### Task 5: Seed v2 courses

**Files:**
- Modify: `agentic/src/agentic/results/seed.py` (add `seed_course`)
- Modify: `agentic/src/agentic/__main__.py` (`seed-demo` dispatches on `LMS_SOURCE`)
- Test: `agentic/tests/results/test_seed_course.py` (marked `db`)

**Interfaces:**
- Consumes: Task 2 `CourseDir`, `due_at`, `lms_assignment_id`.
- Produces: `seed_course(conn, data_dir: Path, version: str) -> dict[str, int]` seeds the course **and its twin**
  (from `course.json` `twin`). It returns `{"classrooms": 2, "students": n, "assignments": m}`.
  - teacher `demo-teacher`; classroom `id = lms_course_id = classroom_<v>`, `name` and `period` from course.json,
    `grade_level` from course.json.
  - student `id = lms_user_id = hash`; enrollment `start_date = course.start_date`.
  - assignment `id = lms_assignment_id = <file id>@<v>`, `title`, `due_at`, `submission_type`
    (`essay|paragraph` → `essay`, `short_answer|multiple_choice` → `quiz`).
  - Upserts as in `seed_demo`; no submissions.

- [ ] **Step 1: Failing test** (db): on the Task 2 fixture plus a twin fixture, counts match, and re-running is
  idempotent (same counts, no errors). An intervention-only assignment is seeded only for its course.
- [ ] **Step 2: Run, expect FAIL** — `pytest tests/results/test_seed_course.py -m db -q`
- [ ] **Step 3: Implement**; `_seed_demo` calls `seed_course` when `s.lms_source == "coursedir"`.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** — `"seed-demo for v2 course folders (both twins)"`

---

### Task 6: Skill families and the layering rule (lab)

**Files:**
- Create: `agentic_lab/data/synthetic/skill_families.json` (the §4.1 lists, `6/7/8.X` expanded to three codes)
- Create: `agentic_lab/src/agentic_lab/synth/families.py`
- Test: `agentic_lab/tests/synth/test_families.py`

**Interfaces:**
- Produces:
  - `SkillFamily(name: str, codes: list[str])`; `load_families(path) -> dict[str, SkillFamily]`
  - `grade_key(code: str) -> int` (`"3.L.1.A.e"` → 3, `"9-10.W.3.A.c"` → 9, `"11-12…"` → 11)
  - `family_levels(family: SkillFamily, secure_through: int, at_grade_level: int, course_grade: int) -> dict[str, int]`:
    grades above `secure_through` up to the course's band, ordered, g₁…gₙ, with level `max(1, round(at × i / n))`.
    Python `round` is banker's rounding, so use `int(x + 0.5)` (the spec example depends on it).
  - `combine(*level_maps: dict[str, int]) -> dict[str, int]` (max per code)

- [ ] **Step 1: Failing tests**

```python
def test_spec_example():   # agreement-like family with one code per grade 3,4,5,6,7,8,9-10
    assert [lv for _, lv in sorted_by_grade(family_levels(fam, 2, 3, 9))] == [1, 1, 1, 2, 2, 3, 3]
def test_secure_through_8_only_9_10(): ...
def test_combine_takes_max(): ...
def test_codes_at_same_grade_share_level(): ...   # 3.L.1.A.e and 3.L.1.A.g both at grade 3's level
```

- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Skill families and layering rule"`

---

### Task 7: Course plan, students, interventions, trajectory (`build-course`)

**Files:**
- Create: `agentic_lab/data/synthetic/plans/ela9-v2.json` (profiles, interventions, course metadata, quirk rule)
- Create: `agentic_lab/src/agentic_lab/answer_key.py` (answer-key models and paths)
- Create: `agentic_lab/src/agentic_lab/synth/students.py`
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (`build-course`)
- Test: `agentic_lab/tests/synth/test_students.py`

**Interfaces:**
- Consumes: Task 1 `reviewable_codes`, Task 2 models, Task 6.
- Produces:
  - Plan model `CoursePlan`: `curriculum`, `version: "2.00"`, `start_date`, `teacher_id`,
    `courses: {"control": {name, period}, "intervention": {name, period}}`,
    `profiles: [{name, count, families: [{family, secure_through, at_grade_level}], quirks: list[int]` (one per
    student, in order), `start_week: int = 1`, `jitter: bool = True`}]`, `interventions: [{id, week, kind,
    profile | "all", families, rate, assignment (optional inline AssignmentFile minus assigned_to)}]`,
    `non_responder: {intervention: "iv2", index: 0}`. Values exactly as spec §4.3–4.4. `jitter` is false for
    "Fluent writer, shallow analysis" and "Regressing".
  - `answer_key.py`: `FamilyEntry`, `StudentKey(student_hash, pair_id, profile, families, quirks: list[{standard, level}], baseline: dict[str,int], start_week, non_responder: bool = False)`,
    `TrajectoryRow(student_hash, week, standard, level)`, `ExpectedRow(student_hash, submission_id, weaknesses: list[{standard, level}])`,
    `FidelityRow(submission_id, missing: list[str], extra: list[str])`, and `answer_key_path(data_dir, version) -> Path`.
  - `students.py`:
    - `build_students(plan, families, reviewable: set[str], seed: int) -> list[StudentKey]` returns the paired
      profiles *without hashes* (`pair_id` p01…p18). Roster order is round-robin over profiles in plan order, so the
      first 6 are one per profile. Jitter: per pair per family `rng.choice([-1, 0, 1])`, clamped 2–8. Quirks:
      `rng.sample` from sorted reviewable W and L codes at grades 3–10 outside the student's family codes.
    - `student_hash(arm: str, pair_id: str, seed: int) -> str` = sha256 hex of `f"{arm}:{pair_id}:{seed}"`.
    - `levels_at(student, week, interventions, families, course_grade) -> dict[str, int]`: profile levels if
      `week >= start_week` (else quirks only). Each intervention covering the student reduces **that family's**
      level map by `floor((week - iv.week) / rate)` for `week > iv.week`, unless the student is the non-responder
      for it; then `combine` with quirks.
    - `build_course(plan, data_dir, seed) -> None` writes, for both arms: `course.json`, `roster.jsonl`,
      `interventions.json` (control: `[]`), the intervention course's `assignments/<i0x>.json` (with `assigned_to`
      hashes), `answer_key/students.jsonl` and `answer_key/trajectory.jsonl` (weeks 1–11, level > 0 only).
  - `validate_codes(plan, families, curriculum_dir, reviewable) -> list[str]` returns every family, target and
    item/distractor code missing from the catalog. `build-course` exits 2 and prints them if non-empty.

- [ ] **Step 1: Failing tests** (build with a fixed plan; `jitter` off where noted)

```python
def test_twins_identical_except_hash(): ...      # families, quirks, baseline equal; hashes differ
def test_first_six_one_per_profile(): ...
def test_iv2_responder_spec_trajectory():        # agreement (2/3) + sentence_boundaries (4/2), iv1 and iv2
    assert [lv("3.L.1.A.e", w) for w in (4, 5)] == [1, 0]
    assert [lv("9-10.W.3.A.c", w) for w in (4, 5, 6, 7, 8)] == [3, 2, 1, 1, 0]
def test_non_responder_agreement_unchanged(): ...
def test_control_has_no_interventions_and_levels_constant(): ...
def test_regressing_quirks_only_before_week_7(): ...
def test_validate_codes_lists_missing(): ...     # inject a fake code → returned
def test_build_course_is_deterministic(tmp_path): ...  # two runs, identical bytes
```

- [ ] **Step 2–4:** fail → implement → pass. Then run `python -m agentic_lab build-course --plan
  agentic_lab/data/synthetic/plans/ela9-v2.json` (after Task 8 adds the curriculum; until then run against the
  test fixture only).
- [ ] **Step 5: Commit** — `"build-course: twin rosters, interventions, layered trajectories"`

---

### Task 8: Curriculum content (ela9-v2)

**Files:**
- Create: `agentic_lab/data/synthetic/curricula/ela9-v2/curriculum.json`
- Create: `agentic_lab/data/synthetic/curricula/ela9-v2/assignments/ela9v2-a01.json` … `a22.json`
- Create: `agentic_lab/data/synthetic/curricula/ela9-v2/texts/<text_id>.md` (10 texts)
- Test: `agentic_lab/tests/test_curriculum_v2.py`

**Interfaces:**
- Consumes: Task 2 models (each file must validate), Task 1 `reviewable_codes`.
- Produces the content `generate-course` reads. `text_id`s: `most-dangerous-game`, `the-necklace`,
  `gift-of-the-magi`, `monkeys-paw`, `gettysburg-address`, `give-me-liberty`, `aint-i-a-woman`,
  `fourth-of-july-douglass`, `womens-right-to-vote`, `four-freedoms`.

Content rules:
- Ids, weeks, types, texts and targets exactly as spec §3 (targets as `9-10.` codes). The first assignment each
  week is due `wed`, the second `fri`.
- Each text file starts with front matter: `title`, `author`, `year`, `source_url` (Project Gutenberg or another
  public-domain source), and `excerpt: true|false`. The body is a verbatim excerpt of 300–700 words, copied from the
  source and never written from memory. Paragraph-level and essay prompts may name the full work.
- Each multiple-choice assignment has 5 items with 4 choices. The 3 distractors carry a one-line misconception
  and a reviewable standard. At least one distractor per quiz uses a grade 3–5 R code, and one uses a grade 6–8
  code of the module's strand.
- Each short-answer assignment has 3 items with `prompt` and `standard`.
- Prompts are written as a teacher would write them; they never mention standards codes.
- Draft with an LLM if helpful. **Justin reviews all item text before the full generation (Task 11).**

- [ ] **Step 1: Failing test** — loads every file through `CourseDir`-style models and asserts:
  - The `(id, week, type, text_id, day)` table equals the spec §3 table, encoded as a literal in the test.
  - Targets equal §3.
  - Every code is reviewable.
  - MC: 5 items × 4 choices; at least one 3–5 R distractor and one 6–8 distractor per quiz.
  - SA: 3 items.
  - Every text has front matter with a `source_url` and a body of 300–700 words.
- [ ] **Step 2: Run, expect FAIL** (files missing).
- [ ] **Step 3: Write the content.**
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** — `"Curriculum ela9-v2: 22 assignments, 10 public-domain texts"`

---

### Task 9: What each submission evidences, and multiple-choice answers

**Files:**
- Create: `agentic_lab/src/agentic_lab/synth/evidence.py`
- Test: `agentic_lab/tests/synth/test_evidence.py`

**Interfaces:**
- Consumes: Task 2 `AssignmentFile`, `Curriculum`; Task 7 `levels_at`.
- Produces:
  - `evidenced(assignment: AssignmentFile, module_strand: str, levels: dict[str, int]) -> dict[str, int]` (spec §5.1):
    - essay/paragraph: every code with a level, except RL/RI codes at grades 6–10 whose strand ≠ `module_strand`;
    - short_answer: item standards, plus grade 3–5 `R`, plus all `W` and `L` codes;
    - multiple_choice: item standards plus distractor standards.

    Strand comes from the code's second segment.
  - `choose_answers(assignment: AssignmentFile, levels: dict[str, int], rng: random.Random) -> list[ItemAnswer]`
    (spec §5.2). Per item, the candidates are distractors whose standard level ≥ 2, plus those at level 1 that win a
    `rng.random() < 0.5` draw. Pick the candidate with the highest level, ties broken by choice key. With no
    candidates, pick the correct choice.

- [ ] **Step 1: Failing tests** — level 2 → that distractor; level 0 everywhere → all correct; two qualifying
  distractors at levels 2 and 3 → the level-3 one; an RL module essay excludes `9-10.RI.1.A` but keeps
  `5.R.1.A.b` and `3.L.1.A.e`; MC evidences only item and distractor codes.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Evidence rule and multiple-choice answer selection"`

---

### Task 10: `generate-course` (writing, fidelity check, expected labels)

**Files:**
- Create: `agentic_lab/src/agentic_lab/synth/generate_course.py`
- Modify: `agentic_lab/src/agentic_lab/config.py` (`synth_settings`)
- Modify: `agentic_lab/src/agentic_lab/wiring.py` (`build_synth_chat` with fakes for the new schemas)
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (`generate-course`)
- Modify: `.env.example` (`SYNTH_LLM_*` names, blank)
- Test: `agentic_lab/tests/synth/test_generate_course.py`

**Interfaces:**
- Consumes: Tasks 2, 6, 7, 9; `agentic.standards.loader` (read the v2 xlsx for sub-expectation text).
- Produces:
  - Schemas: `ParagraphOut(paragraphs: list[str], min 1, max 1)`, `EssayOut2(paragraphs: list[str], min 4)`,
    `ShortAnswerOut(answers: list[{item_id, text}])` (the ids must equal the item ids, or the attempt counts as failed),
    `FamilyCheck(name, present: bool)`, `FidelityOut(checks: list[FamilyCheck], extra_severe: list[str])`.
  - `synth_settings(s: Settings) -> Settings` copies `SYNTH_LLM_PROVIDER/MODEL/API_KEY/RPM` (read from the same
    `.env`/environment as `Settings.load`) onto `llm_*` when set.
  - `build_writer_prompt(student_levels, families, quirks, assignment, text, standards) -> tuple[str, str]`.
    Per active family, describe: secure-through grade; grades at Approaching ("slips in harder sentences"); grades at
    Developing/Beginning ("frequent/pervasive in grade-level writing"). Anchor with the sub-expectation text of the
    lowest weak grade 3–5 member and the 9–10 member. List quirks by sub-expectation. Same voice rules as the MVP
    `build_prompt` (never mention standards or label flaws).
  - `build_checker_prompt(...)` gives the submission and, per family and quirk, the intended behavior and severity.
  - `generate_course(chat, data_dir, version, seed, through_week: int | None, students: int | None, overwrite: bool, progress) -> GenerateCourseReport(written, skipped, failed_fidelity, mc)`:
    - For assignments due by `through_week`, in order, for roster students 1..K who are assigned:
      - MC: `choose_answers` (rng seeded by `(seed, submission_id)`).
      - Written: up to 3 attempts of writer then checker. Pass = every check present and no `extra_severe` code
        outside the student's planned codes at level 3.
    - `submitted_at` = due − uniform(1, 48) hours (seeded); `submission_id = sub-<arm>-<file id>-<hash[:8]>`.
    - Resume: skip submission ids already in the file (append mode, flush per row), as the MVP generator does.
    - After each assignment, rewrite `expected/<file id>.jsonl` from `evidenced(levels_at(week))` for every written
      row. Rewrite `fidelity.jsonl` as the union keyed by submission id (no duplicates).
    - `--overwrite` writes to a temp file and replaces (MVP pattern).
  - CLI: `generate-course --arm control|intervention|both --through-week N --students K --seed S --overwrite`.
    The catch-all prints the class name only.

- [ ] **Step 1: Failing tests** (FakeChatModel with handlers for the new schemas):
  - Writes MC rows without chat calls.
  - A checker that fails twice then passes makes 3 writer calls and no fidelity row.
  - A checker that always fails makes 3 calls and writes one fidelity row with the missing family names.
  - Resume after a simulated crash (raise inside the handler on the 3rd student, then rerun) leaves no duplicate
    rows in submissions or fidelity.
  - `expected/` for an RL paragraph matches `evidenced`.
  - `--students 2 --through-week 1` writes only a01/a02 for 2 students.
  - A short-answer response with a wrong item id counts as a failed attempt.
- [ ] **Step 2–4:** fail → implement → pass; run the full lab suite.
- [ ] **Step 5: Commit** — `"generate-course: writer and fidelity checker, MC by rule, expected labels"`

---

### Task 11: Slice, docs, and full generation

**Files:**
- Create (generated): `agentic_lab/data/synthetic/courses/2.00-control/**`, `courses/2.00-intervention/**`
- Modify: `agentic_lab/data/synthetic/README.md`, `agentic_lab/README.md`, `agentic/README.md` (LMS_SOURCE, v2 layout,
  W-only strands for v2 until the agentic spec), `CLAUDE.md` (the v1 file has no R; v2 commands)
- Test: `agentic_lab/tests/test_real_data.py` (extend: the committed v2 slice validates; the answer-key paths are never
  under a folder production reads)

- [ ] **Step 1:** `python -m agentic_lab build-course --plan agentic_lab/data/synthetic/plans/ela9-v2.json`
- [ ] **Step 2: Slice:** `python -m agentic_lab generate-course --arm both --through-week 3 --students 6` with the
  real synth model. Expected: the report prints a fidelity pass rate. If it is below 80%, stop and report to Justin
  before continuing (prompt tuning is a judgment call).
- [ ] **Step 3: Smoke the reviewer on the slice:**
  - `LMS_SOURCE=coursedir DATA_DIR=../agentic_lab/data/synthetic FAKE_LLM=1 python -m agentic seed-demo --classroom 2.00-control`
    (Postgres up) → prints 2 classrooms.
  - A `/sweeps` call for `classroom_2.00-control` under `FAKE_LLM=1` succeeds, with MC skipped as `unsupported_type`.
- [ ] **Step 4:** Extend `test_real_data.py`; write the docs; run both suites.
- [ ] **Step 5: Commit** — `"v2 slice: weeks 1-3, 6 students, both twins; docs"`
- [ ] **Step 6: Human checkpoint:** Justin reviews 3–4 slice submissions against their answer key, plus all Task 8
  item text.
- [ ] **Step 7: Full:** `generate-course --arm both` (all weeks, 18 students). Run it in the background; it is
  resumable. Commit `"v2 full: 11 weeks, 18 students, both twins"` with the fidelity rate in the message body.
