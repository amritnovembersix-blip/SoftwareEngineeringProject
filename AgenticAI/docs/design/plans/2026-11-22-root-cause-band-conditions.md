# Root cause reads band-keyed conditions: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One conditions lookup, band key first, shared by the reviewers and root cause, so root cause shows and
accepts the `3-5:` and `6+:` conditions `conditions.v3` added.

**Architecture:** A pure helper in `scope.py` returns a code's conditions and the key they came from. `bands.py`'s
`_render` and `root_cause.py`'s listing and `condition` check call it instead of indexing by `group_of`.

**Tech Stack:** Python 3, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-18-reviewer-fixes-design.md`, section "Phase 2".

## Global Constraints

- `conditions.toml` (plain keys only) must render the same prompt text as before; `GRADED_HASH` in
  `agentic/tests/test_tuning.py` stays `adc1e31be107cbbad47141d0c44e6a90c06ffd7a509420a964ba0c958271a006`.
- Band: grade 6 and up (`6`, `7`, `8`, `9-10`, `11-12`) is `6+`; grades 3-5 are `3-5`. A band key wins over the
  plain key.
- Dropped reasons stay short codes; never echo model text.

## Review Focus

1. A 3-5 code and a 6+ code on the same group in one root-cause call (e.g. `5.W.2.A.a` and `8.W.2.A.a`) each show
   their own band's list, as two lines.
2. A reply's `condition` taken from the other band's list is dropped (`unknown_condition`), not accepted.
3. A group with only a plain key keeps working for both bands.
4. A code whose group has no conditions adds no line and accepts no condition.
5. `bands.py` output for a reviewer is unchanged when only plain keys exist.

---

### Task 1: `conditions_for` in `scope.py`, used by the reviewers

**Files:**
- Modify: `agentic/src/agentic/review/v2/scope.py` (next to `group_of`)
- Modify: `agentic/src/agentic/review/v2/bands.py` (`_render` and its caller near line 258)
- Test: `agentic/tests/review/v2/test_scope.py`, `agentic/tests/review/v2/test_bands.py`

**Interfaces:**
- Produces: `conditions_for(conditions: dict[str, list[str]], code: str) -> tuple[str, list[str]] | None`:
  the matched key and its list, or `None` when neither key exists.
- `bands.py` `_render(listing, codes: set[str], segments, assignment)`: takes codes, not groups.

- [ ] **Step 1: Write the failing tests** in `test_scope.py`:

```python
from agentic.review.v2.scope import conditions_for

C = {"6+:W.3.A": ["a full essay"], "3-5:W.2.A": ["opinion"], "L.1.A": ["clauses"]}

def test_conditions_for_prefers_the_band_key_for_the_codes_grade():
    assert conditions_for(C, "9-10.W.3.A.b") == ("6+:W.3.A", ["a full essay"])
    assert conditions_for(C, "4.W.2.A.a") == ("3-5:W.2.A", ["opinion"])

def test_conditions_for_falls_back_to_the_plain_key():
    assert conditions_for(C, "3.L.1.A.c") == ("L.1.A", ["clauses"])
    assert conditions_for(C, "7.L.1.A.a") == ("L.1.A", ["clauses"])

def test_conditions_for_never_uses_the_other_bands_key():
    assert conditions_for(C, "5.W.3.A.a") is None
    assert conditions_for(C, "8.W.2.A.a") is None
```

- [ ] **Step 2: Run** `cd agentic && .venv/Scripts/python -m pytest tests/review/v2/test_scope.py -q`. Expected: ImportError.

- [ ] **Step 3: Implement `conditions_for`** in `scope.py`; band from the code's first segment, lower number of a
  range (`9-10` → 9).

- [ ] **Step 4: Switch `bands.py`'s `_render`** to `conditions_for` per code, one line per matched key, keys sorted,
  label the plain group (`- W.3.A: …`) as today so plain-key output is byte-identical. The caller passes
  `{s.code for s in refs}`.

- [ ] **Step 5: Run** the production suite:
  `cd agentic && .venv/Scripts/python -m pytest -q -p no:cacheprovider --deselect tests/results/test_postgres_writer.py::test_reset_removes_verdicts_and_links`.
  Expected: all pass (existing band-key and plain-key tests in `test_bands.py` cover the reviewer output).

- [ ] **Step 6: Commit** `scope: one band-first conditions lookup, used by the reviewers`.

### Task 2: Root cause uses `conditions_for`

**Files:**
- Modify: `agentic/src/agentic/review/v2/root_cause.py` (`_render`, `_details`)
- Test: `agentic/tests/review/v2/test_root_cause.py`

**Interfaces:**
- Consumes: `conditions_for` from Task 1.

- [ ] **Step 1: Write the failing tests** in `test_root_cause.py` (reuse `_f`, `_ref`, `FakeChatModel`):

```python
BAND = {"3-5:W.2.A": ["opinion with reasons"], "6+:W.2.A": ["developing a claim"], "L.1.A": ["clauses"]}
LO, HI = "5.W.2.A.a", "8.W.2.A.a"

def _band_step(reply):
    chat = FakeChatModel({RootCauseOut: lambda s, u: reply})
    return RootCauseStep(chat, TEMPLATE, BAND), chat

def test_band_keyed_conditions_listed_per_band_and_accepted():
    reply = RootCauseOut(links=[], details=[
        RootDetail(standard_code=HI, condition="developing a claim"),
        RootDetail(standard_code=LO, condition="opinion with reasons")])
    step, chat = _band_step(reply)
    _, details, dropped, _ = step.run([_f(HI, [1]), _f(LO, [1])], SEGMENTS, {c: _ref(c) for c in (LO, HI)})
    (_, _, user), = chat.calls
    assert "- 3-5:W.2.A: opinion with reasons" in user and "- 6+:W.2.A: developing a claim" in user
    assert details[HI].condition == "developing a claim" and details[LO].condition == "opinion with reasons"
    assert dropped == []

def test_other_bands_condition_is_dropped():
    reply = RootCauseOut(links=[], details=[RootDetail(standard_code=HI, condition="opinion with reasons")])
    step, _ = _band_step(reply)
    _, details, dropped, _ = step.run([_f(HI, [1]), _f(LO, [1])], SEGMENTS, {c: _ref(c) for c in (LO, HI)})
    assert details[HI].condition is None and [d.reason for d in dropped] == ["unknown_condition"]
```

- [ ] **Step 2: Run** `cd agentic && .venv/Scripts/python -m pytest tests/review/v2/test_root_cause.py -q`.
  Expected: the two new tests fail; the rest pass.

- [ ] **Step 3: Implement.** `_render`: one line per distinct matched key over the participants' codes, sorted by
  key, labelled with the key (`- 6+:W.2.A: …`; a plain key prints as today). `_details`: a `condition` is valid when
  it is in `conditions_for(self._conditions, code)`'s list.

- [ ] **Step 4: Run** the production suite (command in Task 1 Step 5). Expected: all pass, `GRADED_HASH` unchanged.

- [ ] **Step 5: Commit** `root cause: show and accept band-keyed conditions (phase 2)`, with the design's status line
  updated to "Phase 2 done" in the same commit.
