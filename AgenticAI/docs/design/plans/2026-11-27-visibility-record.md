# Visibility Record Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Justin's reviewed worksheet becomes columns of `agentic/standards/reviewability-v2.csv`. The fault planter
and the answer key read it, so a fault is planted, and keyed, only where its assignment type can show it.

**Architecture:**
- **The reader** is production code: `agentic/src/agentic/standards/visibility.py`. The review will read the same
  file later, and production never imports the lab.
- **A lab command** (`build-visibility`) applies the worksheet to the CSV once. After that, the CSV is the record.
- **`evidenced()`** in `agentic_lab/synth/evidence.py` filters by the record.
- **`key_codes()`** becomes exactly `evidenced()`. `SINGLE_DRAFT_EXCLUDED` and the `AnyOf` fallback go away.

**Tech Stack:** Python 3.11, pydantic, pytest; the existing `agentic` and `agentic_lab` packages.

**Spec:** `docs/superpowers/specs/2026-11-27-visibility-record-design.md`

## Global Constraints

- **Location:** work in `.worktrees/data-rework`, on branch `docs/data-rework`, with this worktree's own
  `agentic/.venv`.
- **Files to leave alone:**
  - the course data under `agentic_lab/data/synthetic/courses/` (submissions and answer keys are step 3);
  - `exclude_by_type` in `agentic/config/bands.toml`;
  - the reviewer prompts.
- **Production never imports the lab** (`agentic/tests/test_import_rule.py`).
- **Two hand-kept lists must not remain.** After this plan, the only visibility lists are the CSV and, until the
  review reads the CSV, `exclude_by_type`.
- **CSV values:**
  - `reviewable` and `plant` are strictly `true` or `false`.
  - The four type columns are `true`, `false` or blank. Blank means false.
  - Rule tags are exactly `assignment`, `depth`, `mastery`, `final_draft` and `course_grade`, space-separated.
- **The new column order:** `code,reviewable,reason,plant,multiple_choice,short_answer,paragraph,essay,rules`.
- **The reason for a dropped row** is `dropped in review 2026-11-27`.
- **Commits:** stage named files only, never `git commit -a` (Justin edits files in this worktree). End every message
  with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **The demo app tests** (`agentic_lab/tests/test_demo_app.py`) can time out after 30 s on a cold environment. Rerun
  them once before treating a timeout as a failure.

## Decision needed before Task 4

**Ruling (accepted by Justin 2026-11-27):** a code tagged `assignment` counts as called for when the assignment's
targets or items include a code of the same **group**, ignoring grade (`group_of`: `5.W.2.A.g` → `W.2.A`).

- **Why:** as the design is written, "the targets or items name the code" means grade 3-5 codes are never planted,
  because grade 9 assignments only target 9-10 codes. Six family codes are tagged `assignment` and would never be
  planted:
  - organization: 3.W.2.A.g, 5.W.2.A.f, 5.W.2.A.g;
  - evidence: 5.W.2.A.e;
  - vocabulary: 5.W.2.A.c;
  - theme: 5.R.2.A.b.
- **The cost:** under the ruling, 5.R.2.A.b is still never planted, because no assignment targets R.2.A. The W.2.A
  codes are planted in essays, which target 9-10.W.2.A.

## Review Focus

1. **Rows that are reviewable but visible in no type.** The 9-10, 6-8 and 11-12 RL.3.C rows and 3.R.1.B.b have every
   type cell blank. The conversion must list them so Justin can check them; they must not vanish silently. (Task 3)
2. **A grade 3-5 code tagged `assignment`, in an essay that targets the grade 9 code of the same group.** It must be
   planted. (Task 4, if the ruling is accepted)
3. **A worksheet code missing from the CSV, or a CSV code missing from the worksheet.** The conversion stops and names
   the code. (Task 3)
4. **A skill family left with no plantable, visible code in essays.** A family that can't be planted anywhere would
   hollow out a profile. A test lists any such family. (Task 4)
5. **Hand edits to the CSV with a typo** (`ture`, an unknown tag). Loading fails, naming the line and code. (Task 2)

---

### Task 1: Curriculum tests follow the edited curriculum

The 7 assignment edits are already in the worktree, uncommitted (a03, a04, a06, a13, a14, a20, a21), and so is the
audit test fix.

**Files:**
- Modify: `agentic_lab/tests/test_curriculum_v2.py` (`TABLE`, `TARGETS`, `test_short_answer_shape`)
- Commit: the 7 files `agentic_lab/data/synthetic/curricula/ela9-v2/assignments/ela9v2-a{03,04,06,13,14,20,21}.json`
  and `agentic_lab/tests/synth/test_audit.py`

- [ ] **Step 1: Run the curriculum tests to see the failures**

  Run: `cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q tests/test_curriculum_v2.py`
  Expected: FAIL in `test_table_matches_spec`, `test_targets_match_spec` and `test_short_answer_shape`.

- [ ] **Step 2: Update the test to the new schedule**

  - **`TABLE`:** a04, a06, a14 and a20 become `"essay"`.
  - **`TARGETS`** (without the `9-10.` prefix):
    - a03 `["RL.2.D", "RL.1.A", "RL.1.B"]`
    - a04 `["RL.2.A", "RL.1.A", "W.2.A"]`
    - a06 `["RL.2.D", "RL.1.D", "RL.1.A", "W.2.A"]`
    - a13 `["RI.2.B", "RI.1.A", "RI.1.B"]`
    - a14 `["RI.2.D", "RI.2.B", "RI.1.A", "W.2.A"]`
    - a20 `["RI.3.B", "RI.1.A", "W.2.A"]`
    - a21 `["RI.1.A", "RI.2.C"]`
  - **`test_short_answer_shape`:** `assert len(a.items) == (4 if a.id in {"ela9v2-a03", "ela9v2-a13"} else 3), a.id`.
  - **The module docstring's "spec §3" comment** gains: `Revised 2026-11-27: four Friday paragraphs became essays and
    two short answers gained a word-meaning question (docs/superpowers/plans/2026-11-25-data-rework.md, step 2).`

- [ ] **Step 3: Run the full lab suite**

  Run: `cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q`
  Expected: all pass, apart from a rerun demo timeout (see Global Constraints).

- [ ] **Step 4: Commit** the test file, the audit test and the 7 assignment files: `curriculum: four essays, two
  vocabulary questions, a21 q3 retagged to RI.2.C`.

### Task 2: The production reader

**Files:**
- Create: `agentic/src/agentic/standards/visibility.py`
- Test: `agentic/tests/standards/test_visibility.py`

**Interfaces:**
- **Produces:**
  - `SUBMISSION_TYPES = ("multiple_choice", "short_answer", "paragraph", "essay")`
  - `RULE_TAGS = frozenset({"assignment", "depth", "mastery", "final_draft", "course_grade"})`
  - `VISIBILITY_COLUMNS = ("plant", *SUBMISSION_TYPES, "rules")`
  - a frozen dataclass `Visibility(code: str, reviewable: bool, plant: bool, types: frozenset[str], rules:
    frozenset[str])`, with the method `shows(submission_type: str) -> bool`
  - `load_visibility(path: Path) -> dict[str, Visibility]`
  - `visible(record: Mapping[str, Visibility], code: str, submission_type: str) -> bool`, False for an unknown code

- [ ] **Step 1: Write the failing tests**

  ```python
  HEADER = "code,reviewable,reason,plant,multiple_choice,short_answer,paragraph,essay,rules\n"

  def test_loads_flags_types_and_tags(tmp_path):
      p = tmp_path / "r.csv"
      p.write_text("﻿" + HEADER + "3.L.1.A.e,true,,false,,true,true,true,mastery depth\n"
                   "9-10.RL.3.D,true,,true,false,false,false,true,course_grade\n", encoding="utf-8")
      rec = load_visibility(p)
      v = rec["3.L.1.A.e"]
      assert v.reviewable and not v.plant and v.types == {"short_answer", "paragraph", "essay"}
      assert v.rules == {"mastery", "depth"} and v.shows("essay") and not v.shows("multiple_choice")
      assert visible(rec, "9-10.RL.3.D", "essay") and not visible(rec, "9-10.RL.3.D", "paragraph")
      assert not visible(rec, "7.RL.9.Z", "essay")

  @pytest.mark.parametrize("row, where", [
      ("3.L.1.A.e,ture,,true,,,,,\n", "reviewable"), ("3.L.1.A.e,true,,true,,yes,,,\n", "short_answer"),
      ("3.L.1.A.e,true,,true,,,,,mastry\n", "mastry")])
  def test_bad_values_name_the_line_and_code(tmp_path, row, where):
      p = tmp_path / "r.csv"
      p.write_text(HEADER + row, encoding="utf-8")
      with pytest.raises(ValueError, match=rf"line 2.*3\.L\.1\.A\.e.*{where}"):
          load_visibility(p)

  def test_old_three_column_file_loads_as_nothing_visible(tmp_path):
      p = tmp_path / "r.csv"
      p.write_text("code,reviewable,reason\n3.L.1.A.a,true,\n", encoding="utf-8")
      v = load_visibility(p)["3.L.1.A.a"]
      assert v.reviewable and v.plant and v.types == frozenset() and v.rules == frozenset()
  ```

  In the old three-column form, a missing `plant` column defaults to `reviewable`.

- [ ] **Step 2: Run them to see the failure**

  Run: `cd agentic && .venv/Scripts/python -m pytest -q tests/standards/test_visibility.py`
  Expected: FAIL (`ModuleNotFoundError: agentic.standards.visibility`).

- [ ] **Step 3: Implement `visibility.py`**

  Read with `csv.DictReader`, using `utf-8-sig`, and strip whitespace. Each error is a `ValueError` worded
  `"{path.name} line {n}: code {code}: {column} {value!r} ..."`, so the bad value or tag
  appears in it.

- [ ] **Step 4: Run the tests and `tests/test_import_rule.py`**

  Expected: PASS.

- [ ] **Step 5: Commit:** `standards: visibility reader for the reviewability record`.

### Task 3: Apply the worksheet to the CSV, and the curriculum check

**Files:**
- Modify: `agentic_lab/src/agentic_lab/standards_v2.py`
  - add `apply_worksheet`;
  - `write_reviewability` writes all nine columns;
  - `ReviewabilityRow` gains `plant: bool = True`, `types: frozenset[str] = frozenset()` and
    `rules: frozenset[str] = frozenset()`.
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (new command `build-visibility --worksheet PATH`)
- Modify (regenerated): `agentic/standards/reviewability-v2.csv` and `agentic/standards/mls-ela-reviewable-v2.xlsx`
- Modify: `agentic/tests/review/v2/test_scope.py:68`. The count `423` becomes the new reviewable count. The comment
  gains `less 80 dropped in Justin's review (2026-11-27)`.
- Modify: `agentic_lab/tests/test_standards_v2.py` (`test_csv_round_trip`'s header assertion becomes the nine-column
  header)
- Test: `agentic_lab/tests/test_standards_v2.py` (new tests) and `agentic_lab/tests/test_curriculum_v2.py`

**Interfaces:**
- **Consumes (Task 2):** `load_visibility`, `visible`, `SUBMISSION_TYPES`, `RULE_TAGS`.
- **Produces:**
  - `apply_worksheet(record: dict[str, ReviewabilityRow], worksheet: list[dict[str, str]]) ->
    tuple[list[ReviewabilityRow], list[str]]`, which returns the new rows in the CSV's order and the codes that are
    reviewable but visible in no type.
  - `WORKSHEET_FIXES`: Justin's decisions, applied after the worksheet.
    - 4.L.1.A.i: `plant=True`, all four types.
    - 6.RL.3.D, 7.RL.3.D, 8.RL.3.D: dropped.
    - 9-10.RL.3.D and 11-12.RL.3.D: tag `course_grade`.
  - **The note phrases mapped to tags** (substring match on the `notes` column):

    | Phrase | Tag |
    |---|---|
    | `standard is assignment dependent` | `assignment` |
    | `determins the expected depth` | `depth` |
    | `demonstrates a mastery of the standard` | `mastery` |
    | `final draft` | `final_draft` |
    | `developed according to the specification` | `final_draft` |

  - **The status column:**
    - `drop`: `reviewable=False`, `plant=False`, reason `dropped in review 2026-11-27`, no types.
    - `change`: `plant=False`.
    - anything else: `plant=reviewable`.
  - **Types:** the `ok_<type>` cell equals `y`. Rows not in the worksheet keep their values, with `plant=False` when
    they aren't reviewable.

- [ ] **Step 1: Write the failing tests**

  ```python
  WS = Path(__file__).resolve().parents[2] / "docs/reviews/2026-11-25-standards-by-assignment-type-reviewed.csv"

  def _apply():
      rows = list(csv.DictReader(WS.open(encoding="utf-8-sig")))
      return apply_worksheet(read_reviewability(REVIEWABILITY_CSV), rows)

  def test_worksheet_applies_drops_changes_types_and_tags():
      rows, nowhere = _apply()
      by = {r.code: r for r in rows}
      dropped = [r for r in rows if r.reason == "dropped in review 2026-11-27"]
      assert len(dropped) == 80 and all(not r.reviewable and not r.plant for r in dropped)
      assert {c for c, r in by.items() if r.reviewable and not r.plant} == {"3.L.1.A.e", "5.L.1.B.g"}
      assert by["4.L.1.A.i"].plant and by["4.L.1.A.i"].types == set(SUBMISSION_TYPES)
      assert not by["7.RL.3.D"].reviewable and by["9-10.RL.3.D"].rules >= {"course_grade"}
      assert by["9-10.RL.1.A"].types == set(SUBMISSION_TYPES) and "depth" in by["9-10.RL.1.A"].rules
      assert by["9-10.RL.1.B"].types == {"multiple_choice", "short_answer"}
      assert "final_draft" in by["5.W.1.B.b"].rules and by["5.W.1.B.b"].types == {"essay"}
      assert "9-10.RL.3.C" in nowhere and "3.R.1.B.b" in nowhere

  def test_worksheet_code_missing_from_record_is_an_error():
      rows = list(csv.DictReader(WS.open(encoding="utf-8-sig"))) + [{"code": "9-10.RL.9.Z", "status": "x"}]
      with pytest.raises(ValueError, match=r"9-10\.RL\.9\.Z"):
          apply_worksheet(read_reviewability(REVIEWABILITY_CSV), rows)
  ```

  The 80 dropped rows are the worksheet's 77 drops plus 3 RL.3.D. In `test_curriculum_v2.py`,
  `test_every_code_is_reviewable` becomes `test_every_code_is_visible_in_its_type`. For every target, item standard
  and choice standard: `assert visible(record, code, a.type)`, collecting failures as `(a.id, code)` and asserting the
  list is empty. A second test copies a21 with q3 back on `9-10.RI.3.A` and asserts that code is reported.

- [ ] **Step 2: Run them to see the failure**

  Expected: FAIL (`ImportError: apply_worksheet`). The visibility test fails on the old CSV.

- [ ] **Step 3: Implement `apply_worksheet`, the nine-column `write_reviewability`, and `build-visibility`**

  - **The command:** applies the worksheet, writes the CSV, rebuilds the xlsx (as `build-standards` does), then
    prints the dropped count, the `change` count and each nowhere-visible code on its own line.
  - **`read_reviewability`:** reads the new columns through `load_visibility`, so there is one parser.

- [ ] **Step 4: Run the command on the real files**

  Run: `agentic/.venv/Scripts/python -m agentic_lab build-visibility --worksheet docs/reviews/2026-11-25-standards-by-assignment-type-reviewed.csv`
  Expected: `80 dropped, 2 not planted`, and a nowhere-visible list that includes the RL.3.C rows and 3.R.1.B.b.

- [ ] **Step 5: Update test_scope's count, then run both suites**

  Expected: all pass. Any other failure that comes from a dropped code is fixed by checking it against the worksheet,
  never by un-dropping.

- [ ] **Step 6: Commit** `standards_v2.py`, `__main__.py`, the CSV, the xlsx and the three test files:
  `standards: apply Justin's review to the reviewability record`.

### Task 4: The planter and the key read the record

**Files:**
- Modify: `agentic_lab/src/agentic_lab/synth/evidence.py`
  - `evidenced` and `key_codes` change;
  - `SINGLE_DRAFT_EXCLUDED` is removed.
- Modify: `agentic_lab/src/agentic_lab/synth/generate_course.py`
  - load the record once per run;
  - pass it to `evidenced` and `key_codes`;
  - mark `mastery` anchors in `_family_behavior`.
- Modify: `agentic_lab/src/agentic_lab/synth/audit.py:115` (pass the record)
- Test: `agentic_lab/tests/synth/test_evidence.py` and `agentic_lab/tests/synth/test_generate_course.py:231`

**Interfaces:**
- **Consumes:** `Visibility`, `visible` and `load_visibility` (Task 2), and the regenerated CSV (Task 3).
- **Produces:**
  - `evidenced(assignment, module_strand, levels, *, vis: Mapping[str, Visibility] | None) -> dict[str, int]`.
    `vis=None` skips the record filter; it exists only for tests of the module and item rules.
  - `key_codes(assignment, module_strand, levels, *, vis) -> dict[str, int]`, equal to `evidenced`. The two callers
    write `any_of=[]`.
  - `build_writer_prompt(..., mastery: frozenset[str] = frozenset())`.

- [ ] **Step 1: Write the failing tests** (in `test_evidence.py`, with a small in-memory record built from
  `Visibility`)

  ```python
  def test_record_drops_unplantable_invisible_and_uncalled_codes():
      vis = {c: Visibility(c, True, True, frozenset({"paragraph", "essay"}), frozenset()) for c in
             ("9-10.RL.1.A", "4.L.1.A.i")}
      vis["3.L.1.A.e"] = Visibility("3.L.1.A.e", True, False, frozenset({"paragraph"}), frozenset())  # change
      vis["9-10.W.3.A.c"] = Visibility("9-10.W.3.A.c", True, True, frozenset({"essay"}), frozenset())
      vis["5.W.2.A.g"] = Visibility("5.W.2.A.g", True, True, frozenset({"essay"}), frozenset({"assignment"}))
      vis["9-10.RL.3.D"] = Visibility("9-10.RL.3.D", True, True, frozenset({"essay"}), frozenset({"course_grade"}))
      levels = {c: 1 for c in vis}
      para = _asg("paragraph")
      assert set(evidenced(para, "RL", levels, vis=vis)) == {"9-10.RL.1.A", "4.L.1.A.i"}
      essay = _asg("essay").model_copy(update={"targets": ["9-10.RL.1.A", "9-10.W.2.A"]})
      assert set(evidenced(essay, "RL", levels, vis=vis)) == {"9-10.RL.1.A", "4.L.1.A.i", "9-10.W.3.A.c", "5.W.2.A.g"}
      bare = _asg("essay").model_copy(update={"targets": ["9-10.RL.1.A"]})
      assert "5.W.2.A.g" not in evidenced(bare, "RL", levels, vis=vis)  # W.2.A not called for

  def test_key_is_exactly_what_was_written():
      vis = load_visibility(REVIEWABILITY_CSV)
      levels = {c: 1 for c in vis if vis[c].plant}
      for t in ("paragraph", "short_answer", "essay"):
          a = _asg(t)
          assert key_codes(a, "RL", levels, vis=vis) == evidenced(a, "RL", levels, vis=vis)

  def test_every_family_keeps_a_plantable_essay_code():
      vis = load_visibility(REVIEWABILITY_CSV)
      essay = _asg("essay").model_copy(update={"targets": ["9-10.W.2.A", "9-10.RL.1.A", "9-10.RL.1.D"]})
      for name, fam in FAMILIES.items():
          assert evidenced(essay, "RL", {c: 1 for c in fam.codes}, vis=vis), name

  def test_record_hides_everything_exclude_by_type_excludes():
      sup = load_profile(PACKAGE_ROOT / "config", "supervised")
      vis = load_visibility(REVIEWABILITY_CSV)
      for t, keys in sup.exclude_by_type.items():
          assert [c for c, v in vis.items() if v.shows(t) and excluded(c, keys)] == [], t
  ```

  - **What these replace:** `test_key_exclusions_match_the_supervised_profile` and the `AnyOf` slot tests
    (`test_a_slot_never_holds_an_excluded_code` and its neighbours around lines 237-271) are deleted.
  - **Existing `evidenced` tests** pass `vis=None`.
  - **`test_expected_for_rl_paragraph_matches_evidenced`** asserts `want == evidenced(..., vis=record)` and that the
    row's `any_of == []`.
  - **The writer prompt:** a test calls `build_writer_prompt` with `mastery={"3.L.1.A.c"}` for the
    sentence_boundaries family, whose grade 3-5 anchor is 3.L.1.A.c. It asserts the anchor line ends with
    `Make these mistakes plain, not borderline.`; without `mastery`, the line doesn't.

- [ ] **Step 2: Run them to see the failure**

  Expected: FAIL (`TypeError: unexpected keyword argument 'vis'`).

- [ ] **Step 3: Implement**

  - **In `evidenced`,** after today's module and item rules, a code is kept when all of these hold:
    - `vis is None`, or all of:
      - `vis[code].plant`;
      - `vis[code].shows(assignment.type)`;
      - `"course_grade" not in vis[code].rules`;
      - if `"assignment"` is in its rules, some target or item standard shares its `group_of`.
  - **`generate_course`** loads `load_visibility(REVIEWABILITY_CSV)` once and passes it to both call sites and to
    `audit`. It passes the record's `mastery`-tagged codes to `build_writer_prompt`. `audit` loads it the same way.

- [ ] **Step 4: Run both suites**

  Run: `(cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q)` and
  `(cd agentic && .venv/Scripts/python -m pytest -q)`
  Expected: all pass (a demo timeout is rerun once).

- [ ] **Step 5: Commit:** `synth: plant and key only what the record says each type can show`.

### Task 5: Docs and the plan log

**Files:**
- Modify: `CLAUDE.md`. In the "Single-paragraph work" bullet, the sentence naming `SINGLE_DRAFT_EXCLUDED` becomes:
  `The answer key and the writer read agentic/standards/reviewability-v2.csv (plant and per-type columns, Justin's
  2026-11-27 review); the review's exclude_by_type must exclude nothing the record shows, which a test checks.`
  **Change only that sentence:** the main checkout has uncommitted edits to `CLAUDE.md`.
- Modify: `agentic_lab/README.md`. Add one line for `build-visibility` next to `build-standards`, and the same line
  in CLAUDE.md's lab command list.
- Modify: `docs/superpowers/plans/2026-11-25-data-rework.md`. Log entry: `2026-11-27: visibility record built
  (plan 2026-11-27-visibility-record.md); planting and the key read it. Step 3 regenerates the submissions.`

- [ ] **Step 1: Make the three edits.**

- [ ] **Step 2: Run `graphify update .`** from the worktree root, if graphify is available there. If it isn't, note
  that in the final message.

- [ ] **Step 3: Commit:** `docs: visibility record in CLAUDE.md, the lab README and the data-rework plan`.
