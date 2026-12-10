# Review Supervisor (Stage 2 slice) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a planner, a critic and an arbiter to the v2 review graph in a new `supervised` profile, and measure
each step's effect on precision and recall.

**Architecture:** Three structured LLM steps through the existing `ChatModel` Target:
- the **planner** filters the grade 3–5 reviewers inside the existing `plan` node (cached per assignment);
- the **critic** and the **arbiter** are new nodes between `merge` and `root_cause`.

Caps and rules live in code. `graded` stays unchanged as the baseline. The lab's `evaluate` reports scores after each
stage, plus a baseline read from the 2026-11-12 flag log.

**Tech Stack:** Python 3.11, LangGraph, pydantic v2, pytest; the existing `FakeChatModel`.

**Spec:** `docs/superpowers/specs/2026-11-17-review-supervisor-design.md`

**Branch:** implement on a new branch `feat/review-supervisor`, cut from `main` after the spec and plan branch
(`docs/review-supervisor-spec`) is merged.

## Global Constraints

- **No new dependencies and no migration.** The saved output keeps its shape. Step changes only turn verdicts into
  `meets` or `not_evident` and remove observations.
- **Reasons** from every step are **12 words or fewer** and never copy student text. The trace and the flag log hold
  codes and reasons only.
- **Production never imports the lab** (`agentic/tests/test_import_rule.py`).
- `graded`, `full` and `lean` behave and hash exactly as before. **`tuning_hash` changes only for a profile that has a
  `supervisor` table.**
- **Models and settings:**
  - planner: `low` reasoning, `planner.v1`;
  - critic: `high`, `critic.v1`, `critic_max_items = 30`;
  - arbiter: `high`, `arbiter.v1`, `arbiter_max_clusters = 15`.
- **Wording:** "growth area" and "support level", never "weakness" or "severity".
- **Tests run from the folder:** `(cd agentic && .venv/Scripts/python -m pytest -q)` and
  `(cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q)`.

## Review Focus

1. **A growth area with no cited segment.** It's kept unchecked by the critic and never clustered. Test in Task 3.
2. **A step reply that names a code it wasn't given, or leaves one out.** Unknown codes are ignored; omitted ones are
   kept (critic) or left unchanged (arbiter). Tests in Tasks 3 and 4.
3. **A submission with no growth areas,** or with only clusters of one. The critic or arbiter is not called (0 calls).
   Tests in Tasks 3, 4 and 5.
4. **A planner reply that skips a reviewer the code requires,** or omits a reviewer. The required one runs; an omitted
   one runs. Test in Task 2.
5. **A long-running service** must not reuse a plan made under different tuning. The cache key includes the tuning
   hash. Test in Task 2.

---

## File Structure

| File | Responsibility |
|---|---|
| `agentic/src/agentic/tuning.py` (modify) | `SupervisorSpec`, read `profiles.<name>.supervisor`, hash it |
| `agentic/config/bands.toml` (modify) | `[profiles.supervised]` = graded reviewers + `supervisor` table |
| `agentic/prompts/planner.v1.md`, `critic.v1.md`, `arbiter.v1.md` (create) | Step prompts |
| `agentic/src/agentic/review/v2/supervisor.py` (create) | Schemas, `concept_line`, `clusters`, `Planner`, `Critic`, `Arbiter` (pure, no graph) |
| `agentic/src/agentic/review/v2/options.py` (modify) | Per-run switches `planner` / `critic` / `arbiter` |
| `agentic/src/agentic/review/v2/graph.py` (modify) | Planner in `plan`; `critic` and `arbiter` nodes; trace |
| `agentic/src/agentic/review/v2/state.py` (modify) | New state keys |
| `agentic/src/agentic/wiring.py` (modify) | Templates, chats for step reasoning levels, fake handlers |
| `agentic/src/agentic/__main__.py` (modify) | `review --no-planner/--no-critic/--no-arbiter` |
| `agentic_lab/src/agentic_lab/eval_v2.py` (modify) | Stage scores, baseline from log, chain flags, step counts |
| `agentic_lab/src/agentic_lab/spot_check.py` (modify) | Log removed flags; `--removed` sampling |
| `agentic_lab/src/agentic_lab/__main__.py` (modify) | `evaluate` flags |

---

### Task 1: Configuration: the `supervised` profile, prompts and switches

**Files:**
- Modify: `agentic/src/agentic/tuning.py` (dataclasses at 17–30, `load_profile` 80–85, `tuning_hash` 137–)
- Modify: `agentic/config/bands.toml` (append)
- Create: `agentic/prompts/planner.v1.md`, `agentic/prompts/critic.v1.md`, `agentic/prompts/arbiter.v1.md`
- Modify: `agentic/src/agentic/review/v2/options.py` (`ResolvedOptions`, `ReviewOptions.resolve`)
- Modify: `agentic/src/agentic/review/v2/graph.py` (`effective_profile`, line 242)
- Modify: `agentic/src/agentic/wiring.py` (`build_v2_chats` 279–294, `build_v2_reviewer` 297–316)
- Test: `agentic/tests/test_tuning.py`, `agentic/tests/review/v2/test_options.py` (add to the existing files)

**Interfaces:**
- Produces:
  - `tuning.SupervisorSpec` (frozen dataclass): `planner: bool, critic: bool, arbiter: bool, planner_prompt: str,
    critic_prompt: str, arbiter_prompt: str, planner_reasoning: str, critic_reasoning: str, arbiter_reasoning: str,
    critic_max_items: int, arbiter_max_clusters: int`.
  - `Profile.supervisor: SupervisorSpec | None = None`.
  - `ReviewOptions.planner / critic / arbiter: bool | None = None`, which become
    `ResolvedOptions.supervisor: SupervisorSpec | None`. That is the profile's spec with the run's switches applied;
    `None` when the profile has none.
  - `effective_profile` returns the profile with `supervisor` replaced by the resolved one.
  - `wiring.build_v2_reviewer` adds the three step prompts to `templates` when the resolved supervisor has them on.

- [ ] **Step 1: Write the failing tests**

```python
def test_supervised_profile_has_graded_reviewers_and_a_supervisor(config_dir):
    sup, graded = load_profile(config_dir, "supervised"), load_profile(config_dir, "graded")
    assert [r.id for r in sup.reviewers] == [r.id for r in graded.reviewers]
    assert sup.supervisor == SupervisorSpec(True, True, True, "planner.v1", "critic.v1", "arbiter.v1",
                                            "low", "high", "high", 30, 15)
    assert graded.supervisor is None

GRADED_HASH = "adc1e31be107cbbad47141d0c44e6a90c06ffd7a509420a964ba0c958271a006"  # main, 2026-11-17

def test_graded_hash_is_unchanged_and_supervisor_changes_it(settings):
    g = load_profile(settings.config_dir, "graded"); c = load_conditions(settings.config_dir)
    t = {r.prompt: load_prompt(settings.prompts_dir, r.prompt) for r in g.reviewers}
    assert tuning_hash(g, c, t) == GRADED_HASH
    assert tuning_hash(dataclasses.replace(g, name="supervised"), c, t) != tuning_hash(
        load_profile(settings.config_dir, "supervised"), c, t)

@pytest.mark.parametrize("line", ['critic_reasoning = "huge"', "critic_max_items = 0", 'planner_prompt = "planner"'])
def test_bad_supervisor_values_are_rejected(tmp_path, line):
    # a bands.toml whose profiles.x.supervisor has a valid table with `line` swapped in
    with pytest.raises(ValueError, match=r"profiles\.x\.supervisor"):
        load_profile(write_bands(tmp_path, line), "x")

def test_run_switches_turn_steps_off(settings):
    r = ReviewOptions(profile="supervised", critic=False).resolve(settings, {})
    assert r.supervisor.critic is False and r.supervisor.planner is True

def test_switches_on_a_profile_without_supervisor_are_an_error(settings):
    with pytest.raises(ValueError, match="no supervisor"):
        ReviewOptions(profile="graded", critic=False).resolve(settings, {})
```

- [ ] **Step 2: Run them; expect them to fail** (`load_profile` has no `supervisor`).

  `(cd agentic && .venv/Scripts/python -m pytest -q tests/test_tuning.py tests/review/v2/test_options.py)`

- [ ] **Step 3: Implement**
  - **`load_profile`** reads `profiles[name].get("supervisor")`. It validates the reasoning levels with
    `check_reasoning`, requires the `max_*` values to be ints ≥ 1, and checks that the prompt refs match `name.vN`.
  - **`tuning_hash`** adds `"supervisor": dataclasses.asdict(spec)` to `canon["profile"]` only when the spec is not
    `None`.
  - **`bands.toml`:** append `[profiles.supervised]` with the 11 graded reviewers copied exactly, plus the
    `[profiles.supervised.supervisor]` table from spec §6.
  - **`build_v2_chats`** also adds `chat_key(None, level)` for each enabled step whose level differs from
    `s.llm_reasoning`.
  - **`--profile` choices:** extend them to include `supervised` in `agentic/src/agentic/__main__.py` (review) and in
    `agentic_lab/src/agentic_lab/__main__.py` (evaluate).

- [ ] **Step 4: Write the three prompts.** Each one states the job, the input layout, the reply schema (field names as
  in Tasks 2–4), and these rules:
  - **reasons:** 12 words or fewer, never copy the student's words;
  - **planner:** decides from the assignment only;
  - **critic:** drop only when the cited segments don't show the problem; `met` only when they show the standard met;
  - **arbiter:** choose only from the cluster's members; two separate problems stay separate.

- [ ] **Step 5: Run the tests and the full production suite; expect them to pass.** Then commit:
  `git commit -m "supervised profile: supervisor settings, prompts, run switches"`.

---

### Task 2: Planner

**Files:**
- Create: `agentic/src/agentic/review/v2/supervisor.py`
- Test: `agentic/tests/review/v2/test_supervisor_planner.py`

**Interfaces:**
- Consumes: `ReviewerSpec`, `Assignment` (fields `submission_type`, `title`, `prompt`, `targets`, `reading_strand`),
  `ChatModel`, `Usage`.
- Produces:
  - `class PlanChoice(BaseModel): reviewer: str; action: Literal["run", "skip"]; reason: str`
  - `class PlannerOut(BaseModel): choices: list[PlanChoice]`
  - `class Planner`, constructed as `__init__(self, chat: ChatModel, template: str, tuning_hash: str)`
  - `Planner.plan(self, assignment: Assignment, candidates: list[tuple[ReviewerSpec, int, int]]) -> PlanDecision`
  - `@dataclass PlanDecision: run: list[str]; skipped: dict[str, str]; usage: Usage | None; cached: bool`
    (`skipped` maps reviewer → reason; `usage` is `None` on a cache hit)

- [ ] **Step 1: Write the failing tests** (`FakeChatModel` scripted per test)

```python
def test_planner_can_skip_only_grade_3_to_5_writing_and_reading():
    # model says skip for every candidate
    d = planner(skip_all).plan(assignment(targets=[]), graded_candidates(course_grade=9))
    assert set(d.skipped) == {"3-writing", "4-writing", "5-writing", "3-reading", "4-reading", "5-reading"}
    assert {"3-language", "4-language", "5-language", "6+-writing", "6+-reading"} <= set(d.run)

def test_a_target_strand_forces_its_reviewers_to_run():
    d = planner(skip_all).plan(assignment(targets=["4.W.1.A.a"]), graded_candidates(9))
    assert {"3-writing", "4-writing", "5-writing"} <= set(d.run)

def test_omitted_or_unknown_reviewers_default_to_run():
    d = planner(reply([PlanChoice(reviewer="nope", action="skip", reason="x")])).plan(assignment(), graded_candidates(9))
    assert d.skipped == {}

def test_one_call_per_assignment_and_tuning_hash():
    chat = fake(skip_all); p = Planner(chat, "T", "hash-a")
    p.plan(assignment(id="a1"), c); p.plan(assignment(id="a1"), c)
    assert len(chat.calls) == 1 and p.plan(assignment(id="a1"), c).cached
    Planner(chat, "T", "hash-b").plan(assignment(id="a1"), c)  # new tuning: its own cache
    assert len(chat.calls) == 2

def test_prompt_holds_assignment_not_student_work():
    chat = fake(skip_all); Planner(chat, "T", "h").plan(assignment(prompt="Describe Rainsford"), c)
    assert "Describe Rainsford" in chat.calls[0][2]

def test_long_reason_is_cut_to_12_words():
    ...  # a 20-word reason is stored as its first 12 words
```

- [ ] **Step 2: Run them; expect them to fail** (import error).

- [ ] **Step 3: Implement `Planner`** in `supervisor.py`.
  - **Who can be skipped:** only reviewers whose strands are all in `{"W", "R"}` and whose grades are below 6, and
    none of whose strands appear as a target's strand. The target strand is a code's second dot part.
  - **Cache:** a class-level dict keyed `(tuning_hash, assignment.id)`.
  - **Calls:** one `chat.complete(system, user, PlannerOut)` call. A validation error is retried once; then everything
    runs (`skipped={}`).
  - **Input:** each candidate is listed with its id, grades and strands.

- [ ] **Step 4: Run the tests; expect them to pass.** Commit: `git commit -m "supervisor: planner"`.

---

### Task 3: Critic

**Files:**
- Modify: `agentic/src/agentic/review/v2/supervisor.py`
- Test: `agentic/tests/review/v2/test_supervisor_critic.py`

**Interfaces:**
- Consumes: `Verdict`, `Observation`, `StandardRef`, `ChatModel`.
- Produces:
  - `class CriticCall(BaseModel): standard: str; action: Literal["keep", "drop"]; outcome: Literal["met", "not_shown"] | None = None; reason: str`
  - `class CriticOut(BaseModel): calls: list[CriticCall]`
  - `class Critic`, constructed as `__init__(self, chat: ChatModel, template: str, max_items: int)`
  - `Critic.run(self, verdicts: list[Verdict], observations: list[Observation], segments: list[str], refs: dict[str, StandardRef]) -> StepResult`
  - `@dataclass StepResult: verdicts: list[Verdict]; observations: list[Observation]; changes: list[dict]; usage: Usage | None; capped: bool; invalid: bool`
    - Each `changes` item is `{"standard", "step", "action", "reason"}`, plus `"into"` for the arbiter. Codes and
      reasons only.
    - The arbiter reuses this type.

- [ ] **Step 1: Write the failing tests**

```python
def test_drop_met_becomes_meets_and_removes_observations():
    r = critic(reply([CriticCall(standard="3.L.1.A.e", action="drop", outcome="met", reason="Verbs agree.")])).run(...)
    v = by_code(r.verdicts)["3.L.1.A.e"]
    assert v.verdict == "meets" and v.support_level is None and v.segments == []
    assert all(o.standard_code != "3.L.1.A.e" for o in r.observations)
    assert r.changes == [{"standard": "3.L.1.A.e", "step": "critic", "action": "dropped:met", "reason": "Verbs agree."}]

def test_drop_not_shown_becomes_not_evident(): ...
def test_keep_and_omitted_and_unknown_codes_leave_verdicts_unchanged(): ...
def test_growth_area_without_segments_is_not_sent():          # Review Focus 1
    chat = fake(keep_all); critic_with(chat).run([growth("x", segments=[])], ...)
    assert chat.calls == []
def test_no_growth_areas_means_no_call(): ...                 # Review Focus 3
def test_cap_keeps_the_rest_unchecked():                     # 31 growth areas, max_items=30
    r = Critic(chat, "T", 30).run(...); assert r.capped and len(sent_codes(chat)) == 30
def test_invalid_reply_twice_keeps_everything():             # drop with no outcome -> invalid
    r = ...; assert r.invalid and r.verdicts == inputs
def test_prompt_shows_standard_text_reason_level_and_numbered_segments(): ...
```

- [ ] **Step 2: Run them; expect them to fail.**

- [ ] **Step 3: Implement `Critic`.**
  - **Which growth areas are sent:** those with `segments`, in input order, up to `max_items`.
  - **The call:** one `CriticOut` call. A `drop` without an `outcome` makes the reply invalid; it's retried once, then
    `invalid=True` and nothing changes.
  - **What a drop changes:** `verdict`, `support_level=None`, `working_grade=None`, `segments=[]` and
    `confidence=None`. The notable strength stays as it was.
  - **Reasons** are cut to 12 words.

- [ ] **Step 4: Run the tests; expect them to pass.** Commit: `git commit -m "supervisor: critic"`.

---

### Task 4: Clusters and arbiter

**Files:**
- Modify: `agentic/src/agentic/review/v2/supervisor.py`
- Test: `agentic/tests/review/v2/test_supervisor_arbiter.py`

**Interfaces:**
- Produces:
  - `concept_line(code: str) -> str` (`"9-10.W.3.A.b"` → `"W.3.A"`, `"3.L.1.A.e"` → `"L.1.A"`)
  - `grade_of(code: str) -> str` (the first dot part)
  - `clusters(verdicts: list[Verdict]) -> list[list[str]]`
  - `class Problem(BaseModel): standard: str; absorbs: list[str] = []; reason: str`
  - `class ClusterCall(BaseModel): cluster: int; problems: list[Problem]`
  - `class ArbiterOut(BaseModel): clusters: list[ClusterCall]`
  - `class Arbiter`, constructed as `__init__(self, chat: ChatModel, template: str, max_clusters: int)`
  - `Arbiter.run(self, verdicts, observations, segments, refs) -> StepResult` (the same signature as `Critic.run`)

- [ ] **Step 1: Write the failing tests**

```python
def test_clusters_join_overlapping_segments_but_never_one_line_across_grades():
    vs = [growth("6.W.3.A.b", [2]), growth("6.W.3.A.a", [2, 3]), growth("7.W.3.A.b", [2]),
          growth("3.L.1.A.e", [3]), growth("5.L.1.B.c", [9])]
    assert sorted(map(sorted, clusters(vs))) == [["3.L.1.A.e", "6.W.3.A.a", "6.W.3.A.b"]]
    # 7.W.3.A.b shares line W.3.A with 6.W.3.A.* at another grade, so it joins no cluster with them;
    # 5.L.1.B.c and 7.W.3.A.b end in clusters of one, which are dropped

def test_absorbed_members_become_not_evident_and_lose_observations(): ...
def test_two_problems_in_one_cluster_both_stay(): ...
def test_every_member_must_be_chosen_or_absorbed_else_retry_then_unchanged():   # Review Focus 2
    r = arbiter(reply_missing_a_member, reply_missing_a_member).run(...)
    assert r.invalid and r.verdicts == inputs
def test_chosen_standard_outside_the_cluster_is_invalid(): ...
def test_member_in_two_problems_is_invalid(): ...
def test_no_cluster_of_two_means_no_call(): ...                                  # Review Focus 3
def test_cap_leaves_extra_clusters_unchanged(): ...                              # max_clusters=15
```

- [ ] **Step 2: Run them; expect them to fail.**

- [ ] **Step 3: Implement.**
  - **`clusters`:** union-find over growth areas that have segments. Join two when their segments overlap, unless
    `concept_line` is equal and `grade_of` differs. A union that would put two such codes in one cluster is refused,
    so check the whole component before merging it. Return the components of size ≥ 2, in code order.
  - **`Arbiter.run`:** number the clusters from 1 and send up to `max_clusters` of them. The rule checks are:
    - every member appears exactly once, as a `standard` or in an `absorbs` list;
    - every code is a member of its cluster.
    A failing reply is retried once, then `invalid=True` and nothing changes.
  - **An absorbed member** becomes `not_evident`, the same as a critic `not_shown` drop. Its change entry is
    `{"standard", "step": "arbiter", "action": "absorbed", "into": <chosen>, "reason"}`.

- [ ] **Step 4: Run the tests; expect them to pass.** Commit: `git commit -m "supervisor: clusters and arbiter"`.

---

### Task 5: Graph wiring, trace and fake handlers

**Files:**
- Modify: `agentic/src/agentic/review/v2/graph.py` (`build_v2_graph` 85–239)
- Modify: `agentic/src/agentic/review/v2/state.py`
- Modify: `agentic/src/agentic/wiring.py` (`demo_fake_chat` 47–122, `build_v2_reviewer`)
- Modify: `agentic/src/agentic/__main__.py` (review arguments around line 360)
- Test: `agentic/tests/review/v2/test_graph_supervised.py`

**Interfaces:**
- Consumes: `Planner`, `Critic`, `Arbiter` and `StepResult` (Tasks 2–4); `options.supervisor` (Task 1).
- Produces:
  - **`build_v2_graph(..., tuning_hash: str = "")`:** the new keyword is passed by `build_v2_reviewer` and used for
    the planner cache.
  - **The trace** gains, codes only:
    - `trace["stages"] = {"reviewers": [...growth codes after merge], "critic": [...], "arbiter": [...]}` (a stage
      appears only if its step ran);
    - `trace["supervisor"] = {"planner": {"run": [...], "skipped": {...}, "cached": bool}, "changes": [...], "capped": [...], "invalid": [...]}`.
  - **Usage, models and prompts:** `usage`, `models` and `prompt_versions` gain the keys `planner`, `critic` and
    `arbiter` when the step called a model. `models[k]` is `model_label` of the chat used, so `--max-usd` prices them.
  - **A skipped reviewer's standards** become `Verdict(verdict="not_evident", reviewer="planner")` and are added to
    `standards`.

- [ ] **Step 1: Write the failing tests** (fake chat with `demo_fake_chat` plus scripted step handlers, the
  in-memory LMS and standards as in the existing graph tests)

```python
def test_switches_off_gives_the_same_verdicts_as_graded():
    a = review(profile="graded"); b = review(profile="supervised", planner=False, critic=False, arbiter=False)
    assert [(v.standard_code, v.verdict) for v in a.verdicts] == [(v.standard_code, v.verdict) for v in b.verdicts]
    assert "supervisor" not in b.trace and "stages" not in b.trace

def test_skipped_reviewer_standards_are_not_evident_and_never_sent(): ...
def test_critic_then_arbiter_order_and_stages_in_trace(): ...
def test_usage_models_prompt_versions_record_the_steps(): ...
def test_multiple_choice_is_untouched(): ...
def test_trace_holds_no_segment_text():
    res = review(profile="supervised"); text = json.dumps(res.trace["supervisor"]) + json.dumps(res.trace["stages"])
    assert not any(seg[:30] in text for seg in SEGMENTS)
def test_review_cli_accepts_no_critic(capsys): ...   # `python -m agentic review --course ... --no-critic --json out`
```

- [ ] **Step 2: Run them; expect them to fail.**

- [ ] **Step 3: Implement.**
  - **In `plan`,** when `options.supervisor and options.supervisor.planner`: build a `Planner` on
    `chats.get(chat_key(None, planner_reasoning), chat)`. Keep the run reviewers, and turn the skipped reviewers'
    scoped standards into planner `not_evident` verdicts, held in a new state key `planned_verdicts`.
  - **`merge`** prepends `planned_verdicts`.
  - **New nodes:** `critic` and `arbiter`, each a no-op returning `{}` when its switch is off or the supervisor is
    `None`. Edges: `merge → critic → arbiter → root_cause`.
  - **`demo_fake_chat`** gains handlers: `PlannerOut` (run all), `CriticOut` (keep all) and `ArbiterOut` (each
    member its own problem).
  - **CLI:** `review` gains `--no-planner`, `--no-critic` and `--no-arbiter`, which map to `ReviewOptions`.

- [ ] **Step 4: Run the new tests and the whole production suite; expect them to pass.** Commit:
  `git commit -m "v2 graph: planner, critic and arbiter in the supervised profile"`.

---

### Task 6: Evaluation: stages, baseline, chain flags, step counts

**Files:**
- Modify: `agentic_lab/src/agentic_lab/eval_v2.py`
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (evaluate arguments 430–450, the call at about line 93)
- Test: `agentic_lab/tests/test_eval_v2.py`

**Interfaces:**
- Consumes: `trace["stages"]` and `trace["supervisor"]` (Task 5); `read_log` (`spot_check.py`); `_Tally`;
  `concept_of`.
- Produces:
  - `EvalV2Report.stages: dict[str, GrowthBlock] = {}` (keys `reviewers`, `critic`, `arbiter`, in that order)
  - `EvalV2Report.stage_planted_lost: dict[str, int] = {}` (planted codes present at the previous stage and gone
    at this one)
  - `EvalV2Report.baseline: GrowthBlock | None = None`
  - `EvalV2Report.chain: ChainFlags | None = None`, where
    `class ChainFlags(BaseModel): count: int; exact_without: Scores`
  - `EvalV2Report.steps: StepCounts | None = None`, where
    `class StepCounts(BaseModel): skipped: dict[str, int]; dropped_met: int; dropped_not_shown: int; absorbed: int; capped: dict[str, int]; invalid: dict[str, int]`
  - `baseline_from_log(log: Path, assignments: set[str], students: set[str]) -> GrowthBlock`
  - `evaluate_course(..., baseline_log: Path | None = None)`
  - **CLI:** `evaluate --course ... [--no-planner] [--no-critic] [--no-arbiter] [--baseline-log PATH]`

- [ ] **Step 1: Write the failing tests**

```python
def test_stage_scores_come_from_the_trace(fake_review_with_stages):
    r = evaluate_course(...)
    assert list(r.stages) == ["reviewers", "critic", "arbiter"]
    assert r.stages["arbiter"].exact.precision >= r.stages["reviewers"].exact.precision

def test_planted_lost_counts_planted_codes_removed_by_a_step(): ...
def test_chain_flag_is_unplanted_same_line_other_grade_than_a_planted_code():
    # planted 6.W.3.A.b; reported 6.W.3.A.b, 9-10.W.3.A.b, 6.W.3.A.a -> chain count 1; exact_without excludes it
def test_baseline_from_log_scores_only_the_given_assignments_and_students(tmp_path): ...
def test_step_counts_sum_the_supervisor_trace(): ...
def test_markdown_has_stage_and_baseline_tables(): ...
```

- [ ] **Step 2: Run them; expect them to fail.**

- [ ] **Step 3: Implement.**
  - **Stage scores** reuse `_Tally.add(f"stage:{name}", set(codes), set(planted))` for each stage in the first run's
    trace.
  - **The chain test** uses `concept_line` and `grade_of` from `agentic.review.v2.supervisor`. That's allowed:
    the lab may import production.
  - **`baseline_from_log`** reads the rows whose `assignment` and `student` are in the given sets and whose
    `planted` isn't `None`, and tallies their `flags[].standard` against `planted`.
  - **`format_report` and `format_report_markdown`** add a "By stage" table (stage, exact P/R, concept P/R,
    planted lost), with the baseline row first when present, then the chain line and the step counts.

- [ ] **Step 4: Run the lab tests; expect them to pass.** Commit:
  `git commit -m "evaluate: scores by stage, baseline from a flag log, chain flags, step counts"`.

---

### Task 7: Flag log and spot-check of removed flags

**Files:**
- Modify: `agentic_lab/src/agentic_lab/spot_check.py` (`FlagLog.__call__`, `sample`, `render`)
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (the `spot-check` arguments)
- Test: `agentic_lab/tests/test_spot_check.py`

**Interfaces:**
- Produces:
  - **Each log row gains** `removed: [{"standard", "step", "action", "into"?, "reason", "segments"}]`, built from
    `trace["supervisor"]["changes"]`. `segments` comes from the verdict as it was *before* the step, so the
    supervisor change entries in Task 5 must also record `segments`.
  - `sample(rows, n, seed, removed: bool = False)`: with `removed=True`, it samples from `removed`, round-robin by
    `step`.
  - **CLI:** `spot-check --removed`.
  - **The rendered file** for removed items asks "Was removing it right?", with the answers
    `Right to remove` / `Wrong: it was a real problem here` / `Unsure`.

- [ ] **Step 1: Write the failing tests:**
  - `test_log_records_removed_flags_with_step_and_reason`;
  - `test_sample_removed_round_robins_by_step`;
  - `test_removed_file_shows_cited_segment_and_into_standard`;
  - `test_log_still_has_no_essay_text`.

- [ ] **Step 2: Run them; expect them to fail.**
- [ ] **Step 3: Implement.** Also add `"segments"` to the Task 5 change entries, with a test in
  `test_graph_supervised.py`.
- [ ] **Step 4: Run the lab and production tests; expect them to pass.** Commit:
  `git commit -m "spot-check: log and sample flags the supervisor removed"`.

---

### Task 8: Docs

**Files:**
- Modify: `agentic/README.md` (the profile table and the step descriptions)
- Modify: `agentic_lab/README.md` (the `evaluate` and `spot-check` flags)
- Modify: `CLAUDE.md` (the agentic command list: `--profile supervised`, `--no-critic`, `--baseline-log`)
- Modify: `docs/sass_agentic_class_diagram.puml` (`Planner`, `Critic` and `Arbiter` in the ELA review subgraph)

- [ ] **Step 1: Update the files.**
- [ ] **Step 2: Commit:** `git commit -m "docs: supervised profile"`.

---

### Task 9: The measuring run (paid: needs Justin's go-ahead at the time)

**Prerequisites:** Tasks 1–8 merged; Gemini credits available; Docker running (`sass-real` on 5439, for `--persist`
only; this run doesn't persist).

- [ ] **Step 1: The slice, with the baseline from the 2026-11-12 log.**

```bash
PY=agentic/.venv/Scripts/python
BANDS_PROFILE=supervised LLM_REASONING=low $PY -m agentic_lab evaluate --course 2.00-control --through-week 3 \
  --students 6 --profile supervised --max-usd 6 \
  --baseline-log agentic_lab/local/reports/flags-20261112T122056.jsonl
```

  **Expected:** 36 reviewed, a "By stage" table with a baseline row, step counts, and cost per review.

- [ ] **Step 2: Run-to-run agreement.**

  `$PY -m agentic_lab evaluate --course 2.00-control --through-week 1 --students 6 --profile supervised --repeat 2 --max-usd 3`

- [ ] **Step 3: Hand-check what was removed.** Run `$PY -m agentic_lab spot-check --removed --n 15`; Justin marks the
  items.
- [ ] **Step 4: Write it up.** Write `docs/evaluations/2026-11-XX-supervised-2.00-control-wk3.md` against the spec §8
  success bar: concept precision ≥ 0.6, concept recall within 0.05 of the baseline, agreement ≥ 90%, ≤ $0.15 per
  review. Then commit.
