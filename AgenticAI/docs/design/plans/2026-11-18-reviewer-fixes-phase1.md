# Reviewer Fixes, Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix audit findings R1, R3, R5 and R6 in the `supervised` profile and add the chain-flag grade-offset
metric, then measure the batch against the success bars.

**Architecture:** A grade 6+ search step names the lines that fall short (`short_of`), so only those codes become
growth areas. One grade 3-5 language reviewer files an error at the lowest grade. Conditions become a per-profile
versioned file with grade-band keys. All new behavior is behind new prompt and config versions that only
`supervised` uses, so `graded`, `full` and `lean` keep their outputs and hashes.

**Tech Stack:** Python 3.12, Pydantic, LangGraph, TOML config, pytest. No new dependency, no migration.

**Spec:** `docs/superpowers/specs/2026-11-18-reviewer-fixes-design.md` (from
`docs/evaluations/2026-11-18-v2-reviewer-prompt-audit-findings.md`).

## Global Constraints

- Branch `feat/reviewer-fixes` (off `feat/review-supervisor`, PR #20). Never push or open PRs on the team repo.
- `graded` hash stays `adc1e31be107cbbad47141d0c44e6a90c06ffd7a509420a964ba0c958271a006` (`GRADED_HASH` in
  `agentic/tests/test_tuning.py`).
- `graded`, `full` and `lean` produce the same verdicts and drops as before: prompts `progression.v3`/`v4` and
  `per_standard.v1`-`v3` ignore `short_of`.
- No student text in reasons, drops, traces or logs; reasons are at most 12 words.
- Production (`agentic/`) never imports the lab.
- Test commands (from the repo root, `PY=agentic/.venv/Scripts/python`):
  - production: `(cd agentic && ../$PY -m pytest -q -p no:cacheprovider --deselect tests/results/test_postgres_writer.py::test_reset_removes_verdicts_and_links)`
  - lab: `(cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q -p no:cacheprovider --deselect tests/sim/test_end_to_end.py)`
  - Both deselected tests fail only on a dev database that already holds rows (known).

## Review Focus

1. **`short_of` names a code from another step or group** → ignored with `unknown_line:<code>`; the valid ones still
   apply (Task 1, `test_short_of_unknown_codes_are_dropped_and_the_rest_apply`).
2. **`short_of` empty on a growth verdict under v5** → every code at the step becomes a growth area, drop
   `no_short_of:<group>`; recall is never lost to a bad reply (Task 1, `test_v5_growth_without_short_of_falls_back_to_every_code`).
3. **`short_of` sent to a v3/v4 reviewer** → ignored with no drop, so `graded` is unchanged (Task 1,
   `test_v3_ignores_short_of`).
4. **A conditions key with a bad band** (`"6-8:W.3.A"`) → load fails naming file and key (Task 2,
   `test_conditions_band_key_must_be_3_5_or_6_plus`).
5. **A chain flag equally near a planted code above and below** → counts as below (Task 4,
   `test_chain_offset_tie_counts_as_below`).

---

### Task 1: R1, a failed grade 6+ step flags only the lines named in `short_of`

**Files:**
- Modify: `agentic/src/agentic/review/v2/schemas.py` (`StepJudgment`)
- Modify: `agentic/src/agentic/review/v2/bands.py` (`_Growth`, `BandReviewer.__init__`, `_search_step`, `_search_close`)
- Modify: `agentic/src/agentic/tuning.py` (add `prompt_version`)
- Modify: `agentic/src/agentic/wiring.py` (`demo_fake_chat` search handler)
- Create: `agentic/prompts/progression.v5.md`
- Test: `agentic/tests/review/v2/test_bands.py`, `agentic/tests/test_tuning.py`

**Interfaces:**
- Produces: `StepJudgment.short_of: list[str] = []`; `tuning.prompt_version(ref: str) -> int` (`"progression.v5"` → 5,
  no `.vN` → 0); the prompt file `progression.v5` (Task 3 points `supervised` at it).

- [ ] **Step 1: Write the failing tests** in `test_bands.py`, after the search tests, using `_search`, `_step`,
  `_rounds`, `_summary` and `PROG` (step 7 has `7.W.2.A.a` and `7.W.2.A.b`):

```python
def test_v5_failed_step_flags_only_the_named_lines():
    chat = FakeChatModel({StepOut: _rounds(
        [_step("W.2.A", "growth_area", "developing", short_of=["9-10.W.2.A.a"])],
        [_step("W.2.A", "growth_area", "developing", short_of=["8.W.2.A.a"])],
        [_step("W.2.A", "growth_area", "approaching", short_of=["7.W.2.A.b"])],
        [_step("W.2.A", "meets")])})
    r = _run(_search(chat, prompt="progression.v5"))
    by = {v.standard_code: v for v in r.verdicts}
    assert by["7.W.2.A.b"].verdict == "growth_area"
    a = by["7.W.2.A.a"]
    assert (a.verdict, a.segments, a.notable_strength, a.working_grade) == ("meets", [], False, 6)
    assert "7.W.2.A.a" not in {o.standard_code for o in r.observations}
    assert len(chat.calls) == 4  # a step with any line short is not met: the search goes on down


def test_short_of_unknown_codes_are_dropped_and_the_rest_apply():
    chat = FakeChatModel({StepOut: _rounds(
        [_step("W.2.A", "growth_area", "developing", short_of=["9-10.W.2.A.a", "7.W.2.A.a"])],
        [_step("W.2.A", "meets")])})
    r = _run(_search(chat, prompt="progression.v5"))
    assert {v.standard_code: v.verdict for v in r.verdicts}["9-10.W.2.A.a"] == "growth_area"
    assert "unknown_line:7.W.2.A.a" in [d.reason for d in r.dropped]
```

```python
def test_v5_growth_without_short_of_falls_back_to_every_code():
    chat = FakeChatModel({StepOut: _rounds(
        [_step("W.2.A", "growth_area", "developing")], [_step("W.2.A", "growth_area", "developing")],
        [_step("W.2.A", "growth_area", "developing")], [_step("W.2.A", "meets")])})
    r = _run(_search(chat, prompt="progression.v5"))
    by = {v.standard_code: v for v in r.verdicts}
    assert by["7.W.2.A.a"].verdict == by["7.W.2.A.b"].verdict == "growth_area"
    assert "no_short_of:W.2.A" in [d.reason for d in r.dropped]


def test_v3_ignores_short_of():
    reply = lambda: [_step("W.2.A", "growth_area", "developing", short_of=["7.W.2.A.b"])]
    chat = FakeChatModel({StepOut: _rounds(reply(), reply(), reply(), [_step("W.2.A", "meets")])})
    r = _run(_search(chat, prompt="progression.v3"))
    by = {v.standard_code: v for v in r.verdicts}
    assert by["7.W.2.A.a"].verdict == "growth_area"
    assert not [d for d in r.dropped if d.reason.startswith(("no_short_of", "unknown_line"))]
```

  In `test_tuning.py`:

```python
def test_prompt_version():
    assert prompt_version("progression.v5") == 5 and prompt_version("per_standard.v12") == 12
    assert prompt_version("odd") == 0


def test_progression_v5_asks_for_short_of_and_defines_levels():
    flat = " ".join(load_prompt(PROMPTS, "progression.v5").split())
    assert "short_of" in flat and "one slip" in flat and "repeated pattern" in flat
    assert "Where this skill is often tested (context, not a checklist):" in flat
```

- [ ] **Step 2: Run them and see them fail**

Run: `(cd agentic && ../agentic/.venv/Scripts/python -m pytest -q tests/review/v2/test_bands.py tests/test_tuning.py -k "short_of or v5 or v3_ignores or prompt_version")`
Expected: FAIL (`short_of` unknown field, `prompt_version` not defined, `progression.v5` not found).

- [ ] **Step 3: Implement**
  - `schemas.py`: `StepJudgment.short_of: list[str] = []` with the comment
    `# progression.v5+: codes at this step that fall short (growth_area only)`.
  - `tuning.py`: `prompt_version(ref: str) -> int`; make `check_mode_prompt` use it.
  - `bands.py`:
    - `_Growth` gains `codes: frozenset[str]`, the step's codes that are growth areas.
    - `BandReviewer.__init__` sets `self._lines = self.spec.prompt.startswith("progression.") and prompt_version(self.spec.prompt) >= 5`.
    - In `_search_step`, where the growth step is appended: `step_codes = {r.code for r in p.steps[i][1]}`. Without
      `self._lines`, `codes = step_codes`. With it: drop `unknown_line:<code>` for each code in `j.short_of` not in
      `step_codes`; `codes` is the valid ones; when none are valid, drop `no_short_of:<group>` and use `step_codes`.
    - In `_search_close`, for a step in `grown`: a code in `grown[i].codes` gets today's growth verdict and
      observations; any other code gets `verdict="meets", working_grade=wg, segments=[]` (no strength, no
      observation).
  - `progression.v5.md`: copy `progression.v4.md`, then
    - replace the heading `Conditions worth probing (does the skill hold up when these arise?):` with
      `Where this skill is often tested (context, not a checklist):`;
    - add the reply field `- short_of: with growth_area only, the codes shown for this grade that the work falls short
      of. List only those lines; a line the work meets is not listed. Leave it empty otherwise.`;
    - replace the `support_level` line's levels with: `approaching (one slip, or the skill is mostly right),
      developing (a repeated pattern) or beginning (the skill is mostly absent or wrong where the work needs it)`.
  - `wiring.py` `demo_fake_chat` `search`: on its growth reply set `short_of` to every code shown in that block
    (`re.findall(r"^- (\S+) \(grade", block, re.M)`), so demo output is unchanged and records no drop.

- [ ] **Step 4: Run the tests and see them pass**, then the full production suite (Global Constraints).
  Expected: all pass, including `test_graded_hash_is_unchanged_and_supervisor_changes_it`.

- [ ] **Step 5: Commit**

```bash
git add agentic/src/agentic/review/v2/schemas.py agentic/src/agentic/review/v2/bands.py agentic/src/agentic/tuning.py agentic/src/agentic/wiring.py agentic/prompts/progression.v5.md agentic/tests/review/v2/test_bands.py agentic/tests/test_tuning.py
git commit -m "reviewer: a failed grade 6+ step flags only the lines in short_of (progression.v5)"
```

### Task 2: R5, per-profile conditions with grade-band keys

**Files:**
- Modify: `agentic/src/agentic/tuning.py` (`Profile`, `load_profile`, `load_conditions`, `validate_tuning`)
- Modify: `agentic/src/agentic/review/v2/bands.py` (`_render`)
- Modify: `agentic/src/agentic/wiring.py:327`, `agentic_lab/src/agentic_lab/fill_demo.py:121`
- Create: `agentic/config/conditions.v2.toml`
- Test: `agentic/tests/test_tuning.py`, `agentic/tests/review/v2/test_bands.py`

**Interfaces:**
- Produces: `Profile.conditions: str = "conditions"` (a file stem under `agentic/config`, read from an optional
  profile key `conditions = "conditions.v2"`); `load_conditions(config_dir: Path, name: str = "conditions") -> dict[str, list[str]]`.
  Task 3 sets `conditions = "conditions.v2"` on `supervised`.
- Consumes: nothing from Task 1.

- [ ] **Step 1: Write the failing tests**

```python
# test_tuning.py
def test_profile_conditions_default_and_override(tmp_path):
    assert load_profile(CONFIG, "graded").conditions == "conditions"
    # a profile with conditions = "conditions.v2" loads that name (write a minimal bands.toml in tmp_path)


def test_conditions_v2_keys_are_band_concepts_of_catalog_codes(catalog):
    concepts = {".".join(r.code.split(".")[1:4]) for r in catalog}
    for key, items in load_conditions(CONFIG, "conditions.v2").items():
        band, _, concept = key.rpartition(":")
        assert band in ("", "3-5", "6+") and concept in concepts, key
        assert 3 <= len(items) <= 6
    v2 = load_conditions(CONFIG, "conditions.v2")
    assert "W.3.A" not in v2 and "W.2.A" not in v2 and "W.1.A" not in v2  # these cross grade 6: band keys only


@pytest.mark.parametrize("key", ["6-8:W.3.A", "K:L.1.A"])
def test_conditions_band_key_must_be_3_5_or_6_plus(tmp_path, key):
    (tmp_path / "c.toml").write_text(f'"{key}" = ["a", "b", "c"]\n', encoding="utf-8")
    with pytest.raises(ValueError, match=f"c.toml {key!r}"):
        load_conditions(tmp_path, "c")
```

  Complete the first test with a tmp `bands.toml` holding one profile with `conditions = "conditions.v2"` and one
  reviewer, asserting `.conditions == "conditions.v2"`. In `test_bands.py`, two `_render` tests through a real call:
  a 6+ search reviewer built with `conditions={"6+:W.2.A": ["x1"], "3-5:W.2.A": ["y1"], "W.2.A": ["z1"]}` shows
  `x1` and neither `y1` nor `z1`; a 3-5 `per_standard` reviewer with `{"L.1.A": ["p"]}` shows `p` (plain key fallback).

- [ ] **Step 2: Run them and see them fail.** Expected: `load_conditions()` takes no `name`; `Profile` has no `conditions`.

- [ ] **Step 3: Implement**
  - `load_conditions(config_dir, name="conditions")` reads `<name>.toml`; error messages use that file name; a key
    with a `:` must have band `3-5` or `6+`.
  - `Profile.conditions` from the optional key (must match `conditions(\.v\d+)?`); `validate_tuning` loads
    `profile.conditions`.
  - `tuning_hash` is unchanged: it already hashes the conditions content, so `graded` keeps its hash.
  - `BandReviewer._render`: band is `"6+"` when `self.lo >= 6`, else `"3-5"`; for each group use
    `self._conditions.get(f"{band}:{g}") or self._conditions.get(g)`.
  - `wiring.py` and `fill_demo.py` call `load_conditions(s.config_dir, profile.conditions)` (in `fill_demo`, the
    profile it already loads, or `"conditions"` if it loads none).
  - `conditions.v2.toml`, entries written against each concept's lines (check the line texts in
    `agentic/standards/mls-ela-reviewable-v2.xlsx`, Concept Description and Sub expectation columns):

```toml
# Where each skill is often tested: context for the reviewer, not a checklist. Keys are strand.bigIdea.concept;
# a "3-5:" or "6+:" prefix limits an entry to that band (W.1.A, W.2.A and W.3.A mean different skills below and
# above grade 6). Lookup tries the band key, then the plain key.
"L.1.A" = ["sentences with several clauses", "verbs across a long passage", "pronouns in longer sentences"]
"L.1.B" = ["dialogue and quotations", "titles and proper nouns", "commas in longer sentences", "less common words"]
"3-5:W.2.A" = ["stating an opinion", "giving reasons", "a concluding statement"]
"6+:W.2.A" = ["developing a claim or idea at length", "choosing supporting details", "concluding a piece"]
"6+:W.3.A" = ["a full essay or multi-paragraph piece", "a piece written over several drafts"]
"RL.1.A" = ["claims about a character or theme", "inferences from a passage"]
"RI.1.A" = ["claims about a nonfiction text", "inferences from a passage"]
"R.1.A" = ["answering a question about a passage", "explaining what a text says"]
```

  Adjust wording to the concept's lines where the standards file disagrees; keep 3 to 6 items each (the test checks
  it), so the two-item lines above need one more item from the concept's own lines.

- [ ] **Step 4: Run the new tests, then the production and lab suites.** Expected: all pass; `GRADED_HASH` unchanged.

- [ ] **Step 5: Commit** (`git add` the files above) with message
  `conditions: per-profile file with grade-band keys (conditions.v2)`.

### Task 3: R3 and R6, `per_standard.v4` and the `supervised` profile

**Files:**
- Create: `agentic/prompts/per_standard.v4.md`
- Modify: `agentic/config/bands.toml` (`[profiles.supervised]`)
- Modify: `agentic/tests/test_tuning.py` (`test_supervised_profile_has_graded_reviewers_and_a_supervisor`)
- Modify: `agentic/tests/review/v2/test_graph_supervised.py` (`test_switches_off_gives_the_same_verdicts_as_graded`)
- Modify docs: `agentic/README.md`, `CLAUDE.md` (the v2 `supervised` line), the design doc's status line

**Interfaces:**
- Consumes: `progression.v5` (Task 1), `Profile.conditions` and `conditions.v2` (Task 2).
- Produces: `supervised` reviewers `3-5-language` (grades `[3, 5]`, strands `["L"]`, `per_standard`,
  `per_standard.v4`, reasoning `low`), `3-writing` … `5-reading` on `per_standard.v4`, `6+-writing` and `6+-reading`
  on `progression.v5`; `conditions = "conditions.v2"`; the supervisor table unchanged.

- [ ] **Step 1: Rewrite the supervised profile test** (it now fails against the current `bands.toml`):

```python
def test_supervised_profile_is_the_reviewer_fixes_profile():
    sup = load_profile(CONFIG, "supervised")
    ids = [r.id for r in sup.reviewers]
    assert ids == ["3-5-language", "3-writing", "3-reading", "4-writing", "4-reading", "5-writing", "5-reading",
                   "6+-writing", "6+-reading"]
    lang = sup.reviewers[0]
    assert (lang.grades, lang.strands, lang.mode, lang.prompt) == ((3, 5), ("L",), "per_standard", "per_standard.v4")
    assert {r.prompt for r in sup.reviewers} == {"per_standard.v4", "progression.v5"}
    assert sup.conditions == "conditions.v2"
    assert sup.supervisor == SupervisorSpec(True, True, True, "planner.v1", "critic.v1", "arbiter.v1",
                                            "low", "high", "high", 60, 15)


def test_per_standard_v4_files_errors_at_the_lowest_grade_and_defines_levels():
    flat = " ".join(load_prompt(PROMPTS, "per_standard.v4").split())
    assert "under the lowest grade whose standard describes it" in flat
    assert "one slip" in flat and "repeated pattern" in flat and "mostly absent or wrong" in flat
    assert "Where this skill is often tested (context, not a checklist):" in flat
    assert "the work may well meet it" in flat  # the v3 callout stays
```

  Keep the order of `ids` matching the order you write in `bands.toml`. In `test_graph_supervised.py`, compare
  `sorted(_pairs(graded)) == sorted(_pairs(off))`, since the language reviewers' order changes; if the fake chat's
  verdicts still differ, the difference must be reviewer layout only; say so in the test's docstring.

- [ ] **Step 2: Run them and see them fail.**

- [ ] **Step 3: Implement**
  - `per_standard.v4.md`: copy `per_standard.v3.md`, then
    - the new conditions heading (as in `progression.v5`);
    - after the verdict list, the rule: `When one error falls short of standards at several grades, report it once,
      under the lowest grade whose standard describes it, and mark the others meets. Root cause traces a problem to
      its lowest grade.`;
    - the support levels: `approaching (one slip, or the skill is mostly right), developing (a repeated pattern) or
      beginning (the skill is mostly absent or wrong where the work needs it)`.
  - `bands.toml` `[profiles.supervised]`: the reviewers in **Produces**, `conditions = "conditions.v2"`, and its
    comment updated (reviewer fixes, R1/R3/R5/R6, design doc path).
  - Docs: one paragraph in `agentic/README.md` (supervised profile section) and the `supervised` mention in
    `CLAUDE.md`; mark the design `Status: implemented (Phase 1)` once Task 5 is done.

- [ ] **Step 4: Run the production and lab suites.** Expected: all pass, `GRADED_HASH` unchanged.

- [ ] **Step 5: Commit** with message `supervised: one 3-5 language reviewer, per_standard.v4, progression.v5, conditions.v2`.

### Task 4: Chain-flag grade offsets in the evaluation (lab)

**Files:**
- Modify: `agentic_lab/src/agentic_lab/eval_v2.py` (`ChainFlags`, the chain loop near line 524, the text and
  markdown report lines near 714 and 764)
- Test: `agentic_lab/tests/test_eval_v2.py`

**Interfaces:**
- Produces: `ChainFlags.offsets: dict[str, int]` (keys `below 1`, `below 2`, `below 3+`, `above 1`, `above 2`,
  `above 3+`, only those seen) and `ChainFlags.below_by_strand: dict[str, int]`; a pure function
  `chain_offset(code: str, planted: Iterable[str]) -> int | None` (positive = grade steps below the nearest planted
  code on its concept line; `None` when no planted code shares the line at another grade).
- Consumes: `concept_line`, `grade_of` from `agentic.review.v2.supervisor`; `strand_of` (already imported).

- [ ] **Step 1: Write the failing tests**

```python
from agentic_lab.eval_v2 import chain_offset

def test_chain_offset_counts_grade_steps_below_and_above():
    assert chain_offset("8.W.3.A.c", ["9-10.W.3.A.c"]) == 1
    assert chain_offset("6.W.3.A.c", ["9-10.W.3.A.c"]) == 3
    assert chain_offset("9-10.L.1.A.e", ["5.L.1.A.e"]) == -4
    assert chain_offset("5.L.1.A.e", ["5.L.1.A.c"]) is None  # same grade: not a chain flag


def test_chain_offset_tie_counts_as_below():
    assert chain_offset("7.W.3.A.c", ["6.W.3.A.c", "8.W.3.A.c"]) == 1


def test_report_has_chain_offsets(data):
    r = _run(data, _supervised())
    assert r.chain.offsets == {"below 1": 1} and r.chain.below_by_strand == {"RL": 1}  # 8.RL.1.A vs 9-10.RL.1.A
```

  Grade steps are the order `3, 4, 5, 6, 7, 8, 9-10, 11-12`.

- [ ] **Step 2: Run them and see them fail.**

- [ ] **Step 3: Implement** `chain_offset`, then in the chain loop count each chain code's offset bucket
  (`3+` for 3 or more) and, when below, its strand. Text report: `Chain flags: N (below 1: a, below 2: b, ...); exact
  precision without them P`. Markdown: the same, plus the line `Until R7 (Phase 2), W.1.A, W.2.A and W.3.A chain
  flags across grade 6 may join different skills.`

- [ ] **Step 4: Run the lab suite.** Expected: all pass.

- [ ] **Step 5: Commit** with message `eval: chain flags by grade offset and strand`.

### Task 5: Measure Phase 1 and write the evaluation note

**Files:**
- Create: `agentic_lab/local/reviewer-fixes-run-2026-11-18.sh` (git-ignored, like the earlier run scripts)
- Create: `docs/evaluations/2026-11-18-reviewer-fixes-phase1-2.00-control-wk3.md`

- [ ] **Step 1: Write the run script** from `agentic_lab/local/supervised-run-2026-11-17.sh`: one `evaluate` call,
  `--course 2.00-control --through-week 3 --students 6 --profile supervised --repeat 2 --max-usd 10
  --baseline-log agentic_lab/local/reports/flags-20261112T122056.jsonl`. If `--repeat` and `--baseline-log` can't
  run together, run the by-stage pass once and the `--repeat 2` pass separately (as on 2026-11-17).

- [ ] **Step 2: Start it in the background** and wait for the completion notice (no polling). About 2 hours.

- [ ] **Step 3: Check the success bars** from the report(s):

| Bar | Target |
|---|---|
| Spread | No submission has more than 4 growth areas from one grade 6+ group (count from the flag log) |
| Concept precision | ≥ 0.70 (mean of the repeats) |
| Concept recall | ≥ 0.80 (mean of the repeats) |
| Agreement | ≥ 90% |
| Repeat spread | Reported |

  Also report exact P/R, support-level agreement, language recall by grade, chain offsets and tokens per review,
  next to the 2026-11-17 runs (`evalv2-20261117T184652`, `evalv2-20261117T231339`).

- [ ] **Step 4: Write the evaluation note** (bars met or missed, the by-stage table, chain offsets, what to change
  next) and commit it with the design's status line:

```bash
git add docs/evaluations/2026-11-18-reviewer-fixes-phase1-2.00-control-wk3.md docs/superpowers/specs/2026-11-18-reviewer-fixes-design.md
git commit -m "docs: reviewer fixes phase 1 evaluation"
```
