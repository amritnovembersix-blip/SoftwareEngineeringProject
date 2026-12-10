# One Finding per Problem (Phase A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the supervised arbiter merge one problem filed at several grade 3-5 grades on one concept line, keeping
the highest grade, and measure it on the weeks 1-4 slice.

**Architecture:** A new optional supervisor setting, `arbiter_cross_grade`, relaxes the cluster conflict rule in
`agentic/src/agentic/review/v2/supervisor.py` for grade 3-5 codes at different grades. A deterministic swap makes the
highest grade win. A new prompt version, `arbiter.v2`, adds the two judgment rules. The `supervised` profile turns
both on.

**Tech Stack:** Python 3.11, pydantic, pytest, TOML tuning files under `agentic/config`, prompt files under
`agentic/prompts`.

**Spec:** `docs/superpowers/specs/2026-11-28-one-finding-per-problem-design.md`

## Global Constraints

- **Grade 6+ chains are never merged.** Same-grade siblings at any grade are never merged. A grade 3-5 code and a grade
  6+ code are never merged.
- **When one problem is filed at several grade 3-5 grades on one concept line, the highest grade is its standard.**
- **`arbiter_cross_grade` is optional and defaults to `false`.** With it false, behaviour is exactly today's.
- **The tuning hash includes the setting only when true,** so earlier hashes stay valid (the pattern `tuning_hash`
  uses for `reason_words` and `exclude_by_type`).
- **The arbiter's reply schema (`ArbiterOut`) doesn't change.**
- **No submission text in logs, traces or committed files.** Spot-check files stay under the git-ignored
  `agentic_lab/local/`.
- **Production never imports the lab** (`agentic/tests/test_import_rule.py`).
- **Work on branch `feat/arbiter-cross-grade`,** cut from `docs/data-rework` in the `.worktrees/data-rework`
  worktree, because the measurement needs the regenerated course. Don't push.
- **Commits end with** `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Stage named files only.

## Review Focus

1. **Three grades on one line:** with `3.L.1.A.e`, `4.L.1.A.e` and `5.L.1.A.e` on one segment, all three share a
   cluster. A swap makes `5.L.1.A.e` the standard, absorbing both. (Task 2, test
   `test_swap_with_three_grades_keeps_the_highest`.)
2. **A reply that splits them:** the model lists `3.L.1.A.e` and `4.L.1.A.e` as two separate problems. That is
   accepted unchanged, with no swap and no absorption, because the arbiter judged them different.
   (Task 2, `test_separate_problems_at_two_grades_are_left_alone`.)
3. **Grade 9-10 codes:** the grade check must read `9-10` as grade 9, not fail on the hyphen.
   `9-10.W.3.A.a` with `8.W.3.A.a` stays barred. (Task 2, part of `test_cross_grade_clusters_only_grade_3_5`.)
4. **The setting off:** clusters, absorptions and the tuning hash match today's exactly.
   (Task 1, `test_cross_grade_default_keeps_the_hash`; Task 2, `test_cross_grade_off_matches_today`.)
5. **An absorbed code that was the reply's standard is not double-counted:** after a swap every cluster member still
   appears exactly once, as the problem's standard or absorbed. (Task 2, the swap tests assert the full mapping.)

---

### Task 1: The `arbiter_cross_grade` setting

**Files:**
- Modify: `agentic/src/agentic/tuning.py` (`SupervisorSpec`, `_supervisor`, `tuning_hash`)
- Test: `agentic/tests/test_tuning.py`

**Interfaces:**
- Produces:
  - `SupervisorSpec.arbiter_cross_grade: bool = False`, the last field.
  - `load_profile(...)` reads the optional TOML key `arbiter_cross_grade`.
  - `tuning_hash` adds `"arbiter_cross_grade": true` to the supervisor block only when the value is true.

- [ ] **Step 1: Create the branch**

Run: `git -C C:/Users/Justin/projects/CSCI5030/.worktrees/data-rework switch -c feat/arbiter-cross-grade`
Expected: `Switched to a new branch 'feat/arbiter-cross-grade'`

- [ ] **Step 2: Write the failing tests** in `agentic/tests/test_tuning.py`

```python
def test_cross_grade_is_optional_and_off_by_default(tmp_path):
    cfg, _ = _tuning_copy(tmp_path)
    table = "\n".join(f"{k} = {v}" for k, v in _SUP.items())
    (cfg / "bands.toml").write_text("[profiles.x]\n[[profiles.x.reviewers]]\n" + _lines()
                                    + "[profiles.x.supervisor]\n" + table + "\n", encoding="utf-8")
    assert load_profile(cfg, "x").supervisor.arbiter_cross_grade is False

def test_cross_grade_default_keeps_the_hash():
    from agentic.tuning import _supervisor_canon
    spec = load_profile(CONFIG, "supervised").supervisor
    off = dataclasses.replace(spec, arbiter_cross_grade=False)
    on = dataclasses.replace(spec, arbiter_cross_grade=True)
    assert "arbiter_cross_grade" not in _supervisor_canon(off)  # false adds nothing: old hashes stay valid
    assert _supervisor_canon(on)["arbiter_cross_grade"] is True
```

Add `("arbiter_cross_grade", '"yes"')` to the parametrize list of `test_bad_supervisor_values_are_rejected`.

- [ ] **Step 3: Run them to verify they fail**

Run: `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tuning.py -q -k "cross_grade or bad_supervisor"`
Expected: FAIL. `SupervisorSpec` has no `arbiter_cross_grade`, and `_supervisor_canon` can't be imported.

- [ ] **Step 4: Implement**

- **`SupervisorSpec`:** add `arbiter_cross_grade: bool = False` as the last field.
- **`_supervisor`:** the required keys are the fields without a default. The `missing` check skips
  `arbiter_cross_grade`, and the bool check covers it when present. The spec is built with `d.get(k, default)` for it.
- **`_supervisor_canon(spec) -> dict`:** `asdict(spec)` minus `arbiter_cross_grade` when it is false.
- **`tuning_hash`:** uses `_supervisor_canon`.

- [ ] **Step 5: Run the tuning tests**

Run: `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tuning.py -q`
Expected: all pass. `test_supervised_*`'s `SupervisorSpec(...)` equality still holds, because the new field defaults
to false.

- [ ] **Step 6: Commit**

```bash
git add agentic/src/agentic/tuning.py agentic/tests/test_tuning.py
git commit -m "tuning: optional arbiter_cross_grade supervisor setting (off by default)"
```

---

### Task 2: Clusters across grades 3-5, and the highest grade wins

**Files:**
- Modify: `agentic/src/agentic/review/v2/supervisor.py` (`_conflict`, `clusters`, `Arbiter.__init__`, `Arbiter.run`,
  `_cluster_absorptions`)
- Modify: `agentic/src/agentic/review/v2/graph.py:255` (pass the setting)
- Test: `agentic/tests/review/v2/test_supervisor_arbiter.py`, `agentic/tests/review/v2/test_graph_supervised.py`

**Interfaces:**
- Consumes: `SupervisorSpec.arbiter_cross_grade` (Task 1).
- Produces:
  - `clusters(verdicts: list[Verdict], cross_grade: bool = False) -> list[list[str]]`
  - `Arbiter(chat, template, max_clusters, cross_grade: bool = False)`
  - `_cluster_absorptions(call, members, cross_grade: bool = False) -> dict[str, tuple[str, str]] | None`
  - a helper `_grade_num(code: str) -> int`, the lowest grade of the code's grade prefix (`9-10` → 9)

- [ ] **Step 1: Write the failing tests** in `test_supervisor_arbiter.py`

```python
def test_cross_grade_clusters_only_grade_3_5():
    on = lambda vs: clusters(vs, cross_grade=True)
    assert on([_growth("3.L.1.A.e", [1]), _growth("4.L.1.A.e", [1])]) == [["3.L.1.A.e", "4.L.1.A.e"]]
    assert on([_growth("4.L.1.A.e", [1]), _growth("4.L.1.A.i", [1])]) == []          # siblings
    assert on([_growth("8.RL.1.A", [1]), _growth("9-10.RL.1.A", [1])]) == []         # 6+ chain
    assert on([_growth("5.W.3.A.a", [1]), _growth("6.W.3.A.a", [1])]) == []          # 3-5 with 6+
    assert on([_growth("8.W.3.A.a", [1]), _growth("9-10.W.3.A.a", [1])]) == []

def test_cross_grade_off_matches_today():
    vs = [_growth("3.L.1.A.e", [1]), _growth("4.L.1.A.e", [1])]
    assert clusters(vs) == [] and clusters(vs, cross_grade=False) == []

def test_swap_makes_the_highest_grade_the_standard():
    vs = [_growth("3.L.1.A.e", [1]), _growth("4.L.1.A.e", [1])]
    reply = ArbiterOut(clusters=[ClusterCall(cluster=1, problems=[
        Problem(standard="3.L.1.A.e", absorbs=["4.L.1.A.e"], reason="agreement errors")])])
    out = Arbiter(_chat(reply), TEMPLATE, 15, cross_grade=True).run(vs, [], SEGMENTS, {c: _ref(c) for c in _by(vs)})
    assert _by(out.verdicts)["4.L.1.A.e"].verdict == "growth_area"
    assert _by(out.verdicts)["3.L.1.A.e"].verdict == "not_evident"
    assert [(c["standard"], c["into"]) for c in out.changes] == [("3.L.1.A.e", "4.L.1.A.e")]

def test_swap_on_one_line_keeps_other_absorptions():
    # 3.L.1.B.b sits on another line; it stays absorbed, now under 4.L.1.A.e
    ...  # members 3.L.1.A.e, 4.L.1.A.e, 3.L.1.B.b on segment 1; reply: standard 3.L.1.A.e absorbs the other two
    # expected changes: {("3.L.1.A.e", "4.L.1.A.e"), ("3.L.1.B.b", "4.L.1.A.e")}

def test_swap_with_three_grades_keeps_the_highest():
    # members 3/4/5.L.1.A.e; reply: standard 4.L.1.A.e absorbs 3 and 5
    # expected: 5.L.1.A.e growth_area; changes {("3.L.1.A.e", "5.L.1.A.e"), ("4.L.1.A.e", "5.L.1.A.e")}

def test_separate_problems_at_two_grades_are_left_alone():
    # reply lists 3.L.1.A.e and 4.L.1.A.e as two problems, no absorbs: both stay growth_area, changes == []
```

Write the three elided bodies in the same style as the first swap test, with the members and expectations given in
their comments.

In `test_graph_supervised.py`, add `test_graph_passes_cross_grade_to_the_arbiter`. Using the file's existing fake
wiring, build the graph with a supervised profile whose `arbiter_cross_grade=True`, and assert that the `Arbiter` it
constructs has the setting on. A `monkeypatch` on `supervisor.Arbiter` that records its kwargs is enough.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/review/v2/test_supervisor_arbiter.py tests/review/v2/test_graph_supervised.py -q`
Expected: FAIL with `TypeError: clusters() got an unexpected keyword argument 'cross_grade'` (and the same for
`Arbiter`).

- [ ] **Step 3: Implement**

- **`_conflict(a, b, cross_grade)`:** two codes on one concept line conflict unless `cross_grade` is on, both are
  grade 3-5 (`3 <= _grade_num <= 5`), and their grades differ. Count conflicts per pair inside the merged set, not by
  `len(lines) != len(set(lines))`.
- **`clusters`:** passes `cross_grade` through.
- **`_cluster_absorptions`, when `cross_grade` is on,** after the existing validity check, for each problem:
  - take its standard plus its absorbs on each concept line, where every code is grade 3-5;
  - if the highest-grade code there isn't the standard, it becomes the standard, and the old standard joins
    `absorbs`;
  - every absorbed code maps to the final standard. The reason is unchanged.
  - Only the problem's own concept line takes part. Codes on other lines keep their place, absorbed under the final
    standard.
- **`Arbiter`:** stores `cross_grade` and passes it to `clusters` and `_cluster_absorptions`.
- **`graph.py`:** passes `sup.arbiter_cross_grade` as `Arbiter(..., cross_grade=...)`.
- **Docstrings:** update the module docstring line and `_conflict`'s to say grade 3-5 cross-grade codes may cluster
  when the setting is on.

- [ ] **Step 4: Run the review tests**

Run: `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/review -q`
Expected: all pass, including every existing `test_supervisor_arbiter.py` test unchanged.

- [ ] **Step 5: Commit**

```bash
git add agentic/src/agentic/review/v2/supervisor.py agentic/src/agentic/review/v2/graph.py agentic/tests/review/v2/test_supervisor_arbiter.py agentic/tests/review/v2/test_graph_supervised.py
git commit -m "arbiter: optionally cluster one grade 3-5 concept line across grades; highest grade wins"
```

---

### Task 3: `arbiter.v2` and the `supervised` profile

**Files:**
- Create: `agentic/prompts/arbiter.v2.md`
- Modify: `agentic/config/bands.toml` (the `supervised` comment and `[profiles.supervised.supervisor]`)
- Modify: `agentic/README.md` (the arbiter paragraph near line 116 and the prompt list near line 120)
- Test: `agentic/tests/test_tuning.py`

**Interfaces:**
- Consumes: Task 1's setting, and Task 2's behaviour.
- Produces: `supervised` loads with `arbiter_prompt = "arbiter.v2"` and `arbiter_cross_grade = true`.

- [ ] **Step 1: Write the failing tests**

- **Change the expectation:** in the existing supervised-profile test, the expected spec becomes
  `SupervisorSpec(True, True, True, "planner.v1", "critic.v1", "arbiter.v2", "low", "high", "high", 60, 15, True)`.
- **Add this test:**

```python
def test_arbiter_v2_is_v1_plus_the_cross_grade_rules():
    v1 = " ".join(load_prompt(PROMPTS, "arbiter.v1").split())
    v2 = " ".join(load_prompt(PROMPTS, "arbiter.v2").split())
    assert "$segments" in v2 and "$clusters" in v2
    assert "the same error" in v2 and "highest grade" in v2
    assert all(rule in v2 for rule in ("Use only codes from that cluster.", "Never quote or copy the student's words."))
    assert len(v2) > len(v1)
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tuning.py -q -k "supervised or arbiter_v2"`
Expected: FAIL (no `arbiter.v2`; the spec still says `arbiter.v1`).

- [ ] **Step 3: Write `arbiter.v2.md`**

Copy `arbiter.v1.md` and add two lines to its `Rules:` list, in your own words within this meaning:

- Codes at different grades are one problem only when both standards' texts describe the same error. A shared concept
  is not enough, because grade 3-5 concepts hold different skills at different grades.
- When one problem is filed at several grades, its `standard` is the highest grade.

- [ ] **Step 4: Switch the profile**

- **In `[profiles.supervised.supervisor]`:** set `arbiter_prompt = "arbiter.v2"` and add `arbiter_cross_grade = true`.
- **Comment:** add a line to the `supervised` comment block: "arbiter.v2 + arbiter_cross_grade (2026-11-28): one
  grade 3-5 problem filed at several grades is merged, highest grade kept (docs/superpowers/specs/2026-11-28-one-finding-per-problem-design.md)."
- **README:** update the paragraph near line 116 to match, and add `arbiter.v2` to the prompt list.

- [ ] **Step 5: Run both suites**

Run: `cd agentic && ../agentic/.venv/Scripts/python -m pytest -q`
Expected: all pass. If a test pins the supervised tuning hash, update it, and mention it in the commit message.

Run: `cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q`
Expected: pass, apart from the known 6 demo-app timeouts that also fail on `main`.

- [ ] **Step 6: Commit**

```bash
git add agentic/prompts/arbiter.v2.md agentic/config/bands.toml agentic/README.md agentic/tests/test_tuning.py
git commit -m "supervised: arbiter.v2 with cross-grade merging on"
```

---

### Task 4: Measure on the weeks 1-4 slice

**Files:**
- Modify: `docs/superpowers/plans/2026-11-25-data-rework.md` (step 3b result)
- Modify: `docs/superpowers/specs/2026-11-28-one-finding-per-problem-design.md` (status line and a §6 result)

**Interfaces:**
- Consumes: Tasks 1-3, Postgres `sass-agentic-postgres-1` on port 5432 with the 343 standards.

- [ ] **Step 1: Set up the run**

- **The `.env`:** copy it from the main checkout into the worktree root (it is git-ignored).
- **The database:** confirm `sass-agentic-postgres-1` is up.
- **The environment:** `LLM_PROVIDER=anthropic LLM_MODEL=claude-haiku-5-5 LLM_API_KEY=$ANTHROPIC_API_KEY LLM_RPM=50`,
  read from `.env` without printing it.

- [ ] **Step 2: Run both classes in the background**

Run: `agentic_lab evaluate --course <c> --through-week 4 --students 6 --profile supervised` for `2.00-control`, then
`2.00-intervention`. Write logs to `agentic_lab/local/arbiter-cross-grade-<c>-<date>.log`.
Expected: 48 reviewed per class, 0 errors. About 30 minutes per class.

- [ ] **Step 3: Compare with the baseline**

Compare against `evalv2-20261128T160307` (control) and `evalv2-20261128T163158` (intervention):

- **Overall and by stage:** precision and recall.
- **Arbiter effect:** its precision gain, critic stage to arbiter stage. The baseline's was +0.08 control, +0.04
  intervention.
- **Real faults lost at the arbiter:** `stage_planted_lost`. The baseline's was 7 and 6.
- **Extra flags:** grade 3-5 extras on a concept line with a planted code at another grade (the baseline had 36
  and 39). Use the scratchpad split script from 2026-11-28.
- **Absorptions:** split into cross-grade and other, from the flag log's `removed` entries.

Accept when the arbiter's precision gain beats the baseline's and its lost faults are within 2 per class of it.

- [ ] **Step 4: Make the spot-check**

Run: `agentic_lab spot-check --log <control flag log> --removed --n 15 --out agentic_lab/local/reports/spot-check-<date>-absorbed.md`
Expected: 15 absorptions for Justin to mark "same problem" or not.

- [ ] **Step 5: Record the results, delete the `.env` copy, and commit**

- **Data-rework plan:** add the results table under step 3b.
- **Design:** set its status to "Phase A measured" and add the result to §6.

```bash
rm .env
git add docs/superpowers/plans/2026-11-25-data-rework.md docs/superpowers/specs/2026-11-28-one-finding-per-problem-design.md
git commit -m "eval: arbiter cross-grade on weeks 1-4, both classes"
```
