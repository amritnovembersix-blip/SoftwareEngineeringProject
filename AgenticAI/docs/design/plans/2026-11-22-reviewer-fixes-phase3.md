# Reviewer fixes, Phase 3: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Paragraphs and short answers are no longer judged on Revise and Edit, the reviewer sees full standard
text, and the 2.00 answer key and evaluation match, with "any of" slots where a family would be left empty.

**Architecture:** A per-type exclusion list in the `supervised` profile filters each reviewer's standards in the
graph's `plan` node. New `v6` prompts get a fuller standard line and a `$work` line. In the lab, a new
`key_codes()` decides what the key plants (the writer keeps using `evidenced()`), a `rebuild-key` command rewrites
`expected/`, and the evaluation resolves slots before scoring and finds chain flags through skill families.

**Tech Stack:** Python 3, pydantic, LangGraph, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-22-reviewer-fixes-phase3-design.md`

## Global Constraints

- `graded`, `full`, `lean` unchanged; `GRADED_HASH` in `agentic/tests/test_tuning.py` stays
  `adc1e31be107cbbad47141d0c44e6a90c06ffd7a509420a964ba0c958271a006`.
- Production never imports the lab.
- Concept keys use the conditions-key style: `"6+:W.3.A"`, `"3-5:W.1.C"`, plain `"W.1.C"`; band `6+` is grade 6 and up.
- `supervised` excludes `["6+:W.3.A", "3-5:W.1.C"]` for `paragraph` and `short_answer`; nothing for `essay`.
- `$work` text: essay "This is the student's final revised version."; paragraph and short answer "This is a single
  draft, not a revised piece."
- The essays, `fidelity.jsonl`, `students.jsonl` and `trajectory.jsonl` are never rewritten. No model calls to rebuild the key.

## Review Focus

1. A reviewer whose every standard is excluded (e.g. a grade 6+ writing reviewer on a paragraph if only W.3.A were
   in scope) must not run and must not crash; its standards are `not_evident` by `scope`.
2. An `ExpectedRow` written before this change (no `any_of`) still loads.
3. A slot whose codes are all flagged counts one hit and zero false positives.
4. A planted exact code that is also in a slot: exact wins, the slot is resolved without it.
5. `rebuild-key` on a course with fewer submission rows than roster students writes rows only for existing submissions.

---

### Task 1: Scope by type (production)

**Files:**
- Modify: `agentic/src/agentic/tuning.py` (`Profile`, `load_profile`, `tuning_hash`)
- Modify: `agentic/src/agentic/review/v2/scope.py` (next to `conditions_for`)
- Modify: `agentic/src/agentic/review/v2/graph.py` (`plan` node)
- Test: `agentic/tests/test_tuning.py`, `agentic/tests/review/v2/test_scope.py`, `agentic/tests/review/v2/test_graph_supervised.py`

**Interfaces:**
- Produces: `Profile.exclude_by_type: dict[str, tuple[str, ...]] = {}` (field default via `field(default_factory=dict)`);
  `excluded(code: str, keys: Iterable[str]) -> bool` in `scope.py` (true when the code's band key or plain group key
  is in `keys`); verdicts `Verdict(standard_code=..., verdict="not_evident", reviewer="scope")`.

- [ ] **Step 1: Write the failing tests**

```python
# test_scope.py
from agentic.review.v2.scope import excluded
def test_excluded_matches_band_and_plain_keys():
    keys = ["6+:W.3.A", "3-5:W.1.C"]
    assert excluded("9-10.W.3.A.c", keys) and excluded("4.W.1.C.a", keys)
    assert not excluded("5.W.3.A.a", keys) and not excluded("7.W.1.A.a", keys)
    assert excluded("7.W.1.C.a", ["W.1.C"])

# test_tuning.py
def test_exclude_by_type_loads_and_validates(tmp_path):
    base = '[profiles.p]\n[[profiles.p.reviewers]]\nid = "r"\ngrades = [3, 3]\nstrands = ["L"]\nmode = "per_standard"\nprompt = "per_standard.v1"\n'
    (tmp_path / "bands.toml").write_text(base + '[profiles.p.exclude_by_type]\nparagraph = ["6+:W.3.A"]\n', encoding="utf-8")
    assert load_profile(tmp_path, "p").exclude_by_type == {"paragraph": ("6+:W.3.A",)}
    for bad in ('poem = ["W.3.A"]', 'paragraph = ["7:W.3.A"]', 'paragraph = "W.3.A"'):
        (tmp_path / "bands.toml").write_text(base + f"[profiles.p.exclude_by_type]\n{bad}\n", encoding="utf-8")
        with pytest.raises(ValueError, match="exclude_by_type"):
            load_profile(tmp_path, "p")

def test_exclude_by_type_enters_the_hash_only_when_set():  # graded keeps GRADED_HASH (existing test)
    p = load_profile(CONFIG, "graded")
    c = load_conditions(CONFIG)
    assert tuning_hash(p, c, {}) != tuning_hash(replace(p, exclude_by_type={"paragraph": ("6+:W.3.A",)}), c, {})

# test_graph_supervised.py: a paragraph assignment under a profile with exclude_by_type
def test_excluded_standards_are_not_evident_by_scope_and_never_sent(tmp_path, monkeypatch):
    # profile "supervised" after Task 2 excludes 6+:W.3.A on paragraphs; until then, use a tmp bands.toml copy
    # of supervised plus [profiles.supervised.exclude_by_type] paragraph = ["6+:W.3.A", "3-5:W.1.C"]
    ...
    scope = [v for v in res.verdicts if v.reviewer == "scope"]
    assert scope and all(v.verdict == "not_evident" for v in scope)
    assert all(excluded(v.standard_code, ["6+:W.3.A", "3-5:W.1.C"]) for v in scope)
    sent = " ".join(u for _, _, u in chat.prompts)  # the fake chat's recorded user prompts
    assert not any(v.standard_code in sent for v in scope)
```

  The graph test's fixture: the existing `_settings`/`_review` helpers in `test_graph_supervised.py`, with the
  fixture assignment's `submission_type` set to `paragraph` (it is `essay` by default) and a config dir copied to
  `tmp_path` when Task 2 hasn't landed. Review Focus 1: add `test_reviewer_with_every_standard_excluded_does_not_run`
  (exclude every group of one reviewer; assert it is absent from `res.usage` and no error is dropped).

- [ ] **Step 2: Run** `cd agentic && PYTHONPATH=src ../../../agentic/.venv/Scripts/python -m pytest tests/review/v2/test_scope.py tests/test_tuning.py tests/review/v2/test_graph_supervised.py -q -p no:cacheprovider`. Expected: the new tests fail.

- [ ] **Step 3: Implement.**
  - `load_profile`: read `exclude_by_type`; type names in `("essay", "paragraph", "short_answer", "multiple_choice")`;
    each value a list of strings matching `((3-5|6\+):)?[A-Z]+\.\d+\.[A-Z]`; errors say `{where}: exclude_by_type ...`.
  - `tuning_hash`: add `canon["profile"]["exclude_by_type"]` only when non-empty (lists, sorted keys).
  - `plan` node: `drop = profile.exclude_by_type.get(state["assignment"].submission_type, ())`; per band, split
    `mine` into kept and excluded; excluded go to `planned_verdicts` as `not_evident` by `scope`; a band with no
    kept standards isn't built. `refs` still gets every standard (so traces and writers see them).

- [ ] **Step 4: Run** the full production suite:
  `cd agentic && PYTHONPATH=src ../../../agentic/.venv/Scripts/python -m pytest -q -p no:cacheprovider --deselect tests/results/test_postgres_writer.py::test_reset_removes_verdicts_and_links`.
  Expected: all pass.

- [ ] **Step 5: Commit** `supervised: exclude concepts by submission type (scope)`.

### Task 2: `v6` prompts, and `supervised` adopts them with its exclusions

**Files:**
- Create: `agentic/prompts/per_standard.v6.md`, `agentic/prompts/progression.v6.md` (from v5)
- Modify: `agentic/src/agentic/review/v2/bands.py` (the three listing builders, `_render`)
- Modify: `agentic/config/bands.toml` (`[profiles.supervised]`), `agentic/README.md`
- Test: `agentic/tests/review/v2/test_bands.py`, `agentic/tests/test_tuning.py`

**Interfaces:**
- Consumes: `Profile.exclude_by_type` (Task 1).
- Produces: `BandReviewer` renders `work=` always; `self._full = prompt_version(spec.prompt) >= 6` selects the v6
  standard line `- CODE | Concept: <concept> | <description> <sub_expectation>` (grade 6+ lines keep their
  `(grade G)` after the code).

- [ ] **Step 1: Write the failing tests**

```python
# test_bands.py
def test_v6_lines_show_concept_description_and_sub_expectation(...):
    # a per_standard.v6 reviewer and a search progression.v6 reviewer over refs with concept "Revise and Edit",
    # description "Review, revise, and edit writing", sub_expectation "use correct grammar"
    assert "| Concept: Revise and Edit | Review, revise, and edit writing use correct grammar" in user_prompt
def test_v6_work_line_by_submission_type(...):
    # essay -> "This is the student's final revised version."; paragraph -> "This is a single draft, not a revised piece."
def test_v5_prompt_text_is_unchanged(...):
    # render a v5 reviewer for a paragraph: no "Concept:" and no "single draft" in the prompt

# test_tuning.py: test_supervised_profile_is_the_reviewer_fixes_profile now expects
#   {r.prompt for r in sup.reviewers} == {"per_standard.v6", "progression.v6"}
#   sup.exclude_by_type == {"paragraph": ("6+:W.3.A", "3-5:W.1.C"), "short_answer": ("6+:W.3.A", "3-5:W.1.C")}
# and test_per_standard_v6_is_v5_plus_work: the v6 file is v5 plus a "$work" line, nothing removed.
```

- [ ] **Step 2: Run** the three test files. Expected: the new tests fail.

- [ ] **Step 3: Implement.** v6 files: v5 plus a line `$work` right after the `$assignment` block. `_render`
  passes `work=_work_text(assignment)` (empty string when `assignment` is None). `bands.toml`: supervised prompts to
  v6 and add `[profiles.supervised.exclude_by_type]`; update the comment above the profile and the README's
  supervised paragraph (v6 prompts; paragraphs and short answers skip Revise and Edit).

- [ ] **Step 4: Run** the full production suite (Task 1 Step 4). Expected: all pass, `GRADED_HASH` unchanged.

- [ ] **Step 5: Commit** `supervised: v6 prompts with full standard text and the kind of work`.

### Task 3: The key: `key_codes`, slots, `rebuild-key` (lab)

**Files:**
- Modify: `agentic_lab/src/agentic_lab/answer_key.py` (`AnyOf`, `ExpectedRow.any_of`)
- Modify: `agentic_lab/src/agentic_lab/synth/evidence.py` (`key_codes`)
- Modify: `agentic_lab/src/agentic_lab/synth/generate_course.py` (expected rows from `key_codes`; `rebuild_key`)
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (`rebuild-key`)
- Data: `agentic_lab/data/synthetic/courses/2.00-{control,intervention}/answer_key/expected/*.jsonl`
- Test: `agentic_lab/tests/synth/test_evidence.py`, `agentic_lab/tests/synth/test_generate_course.py`, `agentic_lab/tests/test_cli.py`

**Interfaces:**
- Produces: `class AnyOf(_Strict): family: str; codes: list[str]; level: int`; `ExpectedRow.any_of: list[AnyOf] = []`;
  `key_codes(assignment: AssignmentFile, module_strand: str, levels: dict[str, int],
  families: Mapping[str, SkillFamily]) -> tuple[dict[str, int], list[AnyOf]]`;
  `rebuild_key(data_dir: Path, version: str) -> int` (rows written).

- [ ] **Step 1: Write the failing tests**

```python
# test_evidence.py (families from the real data/synthetic/skill_families.json)
def test_key_drops_revise_and_edit_on_paragraphs_and_short_answers():
    levels = {"5.L.1.B.g": 1, "9-10.W.3.A.c": 2, "9-10.RL.1.A": 1}
    for t in ("paragraph", "short_answer"):
        exact, slots = key_codes(_assignment(t), "RL", levels, FAMILIES)
        assert "9-10.W.3.A.c" not in exact and exact["5.L.1.B.g"] == 1 and slots == []
    exact, _ = key_codes(_assignment("essay"), "RL", levels, FAMILIES)
    assert exact["9-10.W.3.A.c"] == 2

def test_empty_family_gets_one_slot_of_its_highest_grade_3_5_codes():
    exact, slots = key_codes(_assignment("paragraph"), "RL", {"9-10.W.3.A.c": 2, "8.W.3.A.c": 1}, FAMILIES)
    by = {s.family: s for s in slots}
    assert by["mechanics"].codes == ["5.L.1.B.g", "5.L.1.B.h"] and by["mechanics"].level == 2
    assert by["agreement"].codes == ["5.L.1.A.c", "5.L.1.A.d"]
    assert exact == {}

def test_old_expected_rows_without_any_of_still_load():  # Review Focus 2
    assert ExpectedRow.model_validate_json('{"student_hash":"h","submission_id":"s","weaknesses":[]}').any_of == []

# test_generate_course.py
def test_rebuild_key_rewrites_expected_only(tmp_course):  # an existing fixture course with written submissions
    # Review Focus 5: rows only for existing submissions; submissions/, fidelity, students, trajectory byte-identical
```

  `_assignment(type)` builds a minimal `AssignmentFile` of that type (copy the shape the existing evidence tests use).

- [ ] **Step 2: Run** `cd agentic_lab && PYTHONPATH="../agentic/src;src" ../../../agentic/.venv/Scripts/python -m pytest tests/synth -q -p no:cacheprovider`. Expected: new tests fail.

- [ ] **Step 3: Implement.**
  - `key_codes`: start from `evidenced(...)`; for `paragraph`/`short_answer` drop codes where
    `excluded(code, ["6+:W.3.A", "3-5:W.1.C"])` (import from `agentic.review.v2.scope`; lab may import production).
    For each family with a code in the evidenced set but none left, take its codes with `grade_key <= 5` that
    `evidenced` would keep, at their highest grade; if any, add `AnyOf(family, sorted(codes), max dropped level)`.
  - Generation keeps calling `evidenced()` for the writer; the expected rows use `key_codes`.
  - `rebuild_key`: load course, plan strands, trajectory and families as `generate_course` does; for every assignment
    with a submissions file, rewrite `expected/<id>.jsonl` from its existing rows; return the count.
  - CLI: `rebuild-key [--version 2.00]` runs it for both arms (`-control`, `-intervention`) and prints counts.

- [ ] **Step 4: Run** the lab suite:
  `cd agentic_lab && PYTHONPATH="../agentic/src;src" ../../../agentic/.venv/Scripts/python -m pytest -q -p no:cacheprovider --deselect tests/sim/test_end_to_end.py`. Expected: all pass.

- [ ] **Step 5: Rebuild the 2.00 keys** with the CLI and check with `git diff --stat`: only `answer_key/expected/`
  files change, for both arms.

- [ ] **Step 6: Commit** code and data: `key: no Revise and Edit on paragraphs and short answers; any-of slots`.

### Task 4: Evaluation: slots and family chain flags (lab)

**Files:**
- Modify: `agentic_lab/src/agentic_lab/eval_v2.py`
- Test: `agentic_lab/tests/test_eval_v2.py`

**Interfaces:**
- Consumes: `ExpectedRow.any_of`, `AnyOf` (Task 3).
- Produces: `resolve_slots(found: set[str], planted: dict[str, int], slots: list[AnyOf]) ->
  tuple[set[str], dict[str, int], int]` (found without the other codes of a hit slot, planted plus one code per slot
  (the first found code, else the first code), slot hits); `chain_offset(code, planted, families)` (nearest planted
  code sharing a family, in grade steps; ties below; None when none); `EvalV2Report.slots: tuple[int, int] | None`
  (hits, slots) printed as `Slots: hit n of m` in text and markdown.

- [ ] **Step 1: Write the failing tests**

```python
def test_slot_hit_by_any_code_counts_once_and_extra_codes_are_not_fp():  # Review Focus 3
    slot = AnyOf(family="mechanics", codes=["5.L.1.B.g", "5.L.1.B.h"], level=2)
    found, planted, hits = resolve_slots({"5.L.1.B.g", "5.L.1.B.h", "3.L.1.A.c"}, {"3.L.1.A.c": 1}, [slot])
    assert hits == 1 and planted == {"3.L.1.A.c": 1, "5.L.1.B.g": 2} and found == {"5.L.1.B.g", "3.L.1.A.c"}

def test_missed_slot_is_one_fn():
    found, planted, hits = resolve_slots(set(), {}, [AnyOf(family="m", codes=["5.L.1.B.g", "5.L.1.B.h"], level=1)])
    assert hits == 0 and planted == {"5.L.1.B.g": 1} and found == set()

def test_exact_plant_wins_over_slot():  # Review Focus 4
    found, planted, hits = resolve_slots({"5.L.1.B.g"}, {"5.L.1.B.g": 1},
                                         [AnyOf(family="m", codes=["5.L.1.B.g", "5.L.1.B.h"], level=2)])
    assert planted == {"5.L.1.B.g": 1, "5.L.1.B.h": 2} and hits == 0

def test_chain_offset_uses_skill_families():
    fams = {"agreement": SkillFamily("agreement", ["4.L.1.A.e", "5.L.1.A.c", "9-10.W.3.A.c"])}
    assert chain_offset("4.L.1.A.e", {"5.L.1.A.c": 1}, fams) == 1
    assert chain_offset("9-10.W.3.A.c", {"5.L.1.A.c": 1}, fams) == -4
    assert chain_offset("4.L.1.B.c", {"5.L.1.A.c": 1}, fams) is None
```

  Update the existing `chain_offset` tests to pass families. Add an end-to-end test on the existing fake-review
  fixture with a slot in the expected file, asserting the report's `slots == (1, 1)` and the text has `Slots: hit 1 of 1`.

- [ ] **Step 2: Run** `tests/test_eval_v2.py`. Expected: new tests fail.

- [ ] **Step 3: Implement.** Resolve slots right after `planted`/`found` are built, and again for each stage's code set
  and in `baseline_from_log`. `baseline_from_log` scores the log's flags against the current key (`expected`
  rows, slots resolved) instead of the log's own `planted`, so an earlier run can be rescored on today's key. The flag
  log records `any_of` next to `planted`. Chain flags: `chain = {c for c in found - planted if chain_offset(c,
  planted, families) is not None}`; drop the "may join different skills" note.

- [ ] **Step 4: Run** the lab suite (Task 3 Step 4). Expected: all pass.

- [ ] **Step 5: Commit** `eval: any-of slots and chain flags by skill family`.

### Task 5: New baseline and evaluation note

**Files:**
- Create: `agentic_lab/local/reviewer-fixes-phase3-run-2026-11-22.sh` (git-ignored)
- Create: `docs/evaluations/2026-11-22-reviewer-fixes-phase3-baseline-2.00-control-wk3.md`
- Modify: `docs/superpowers/specs/2026-11-22-reviewer-fixes-phase3-design.md` (status)

- [ ] **Step 1: Run script** from `reviewer-fixes-run-2026-11-18.sh`: runs A and B by stage with
  `--baseline-log agentic_lab/local/reports/flags-20261119T204306.jsonl` (run E, rescored on the new key), then C
  (week 1, `--repeat 2`). Check the model API answers first; start it in the background; wait for the notice.

- [ ] **Step 2: Write the note:** concept and exact P/R (mean of A and B, spread), agreement, slot hits, unplanted
  flags per grade 6+ group, chain offsets, tokens per review, and run E rescored on the new key. Mark the design
  `Status: implemented`. Commit both.
