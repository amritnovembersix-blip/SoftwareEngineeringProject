# Review Supervisor (Stage 2 slice): Design

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-11-17
**Builds on:** `2026-11-03-review-deep-agent-design.md` (Stage 2). This document narrows that spec to a measured slice
and settles its open question 1 (the harness).
**Baseline:** the 2026-11-12 graded run (`agentic_lab/local/reports/evalv2-20261112T142335.md`, flag log
`flags-20261112T122056.jsonl`; data snapshot `agentic_lab/data/snapshots/2026-11-15-graded-run/`).

## Why

The graded run finds the planted problems but over-flags.

| | Control | Intervention |
|---|---|---|
| Precision / recall, exact standard | 0.34 / 0.72 | 0.32 / 0.75 |
| Precision / recall, concept | 0.41 / 0.75 | 0.39 / 0.77 |

That is below the Stage 2 gate (0.6), so Stage 2 is due. The baseline's errors have three sources.

1. **Reviewers that add noise.** The six grade 3–5 writing and reading reviewers produced 3 true flags and 199 false
   ones (control class).
2. **One problem, several neighbouring standards.** Of the 851 unplanted flags, 225 cite the same segment as a
   planted flag on the same concept and grade, under a sibling sub-item (planted `6.W.3.A.b`, also flagged
   `6.W.3.A.a` and `6.W.3.A.d`). The earlier hand spot-check agrees: 8 of 10 "false" flags were real problems under
   a neighbouring standard.
3. **Flags with no real problem.** In the spot-check, 2 of 10 were truly false (the reviewer misread punctuation that
   is present).

A further 99 unplanted flags are the same concept at other grades (planted `6.W.3.A.b`, also flagged `7.W.3.A.b` up
to `9-10.W.3.A.b`). These are mostly **by design**: the downward search marks every unmet step above the working
grade, and root cause links them. This slice leaves them alone and reports them separately (§7).

## Goals

- Raise precision by attacking sources 1–3, each with its own step, so each step's effect can be measured.
- Keep recall within 0.05 of the baseline.
- Keep the run-to-run agreement (95% on the baseline) at 90% or more.
- Stay within a per-review cost cap (§8).

## Non-goals

- The rest of Stage 2: student history and the expected-range re-check (§5 of the Stage 2 spec), teacher responses,
  quiz corroboration, new migrations.
- Collapsing the progression chain (the other-grade flags above). That's a teacher-view question, left open (§10).
- Changing the answer key or the generated data.
- The class summary.

## Anti-goals

- **Hiding real problems.** A step that raises precision by dropping planted flags fails, even if the number
  improves. Recall is reported before and after each step.
- **Breaking root cause.** Arbitration must never merge two codes on one concept line at different grades.
- **Uncapped cost or loops.** Every LLM step has a hard cap in code.

## Approaches

| Approach | Trade-off | Decision |
|---|---|---|
| **A. `deepagents` harness** (LangChain), as Stage 2 proposed | It works (checked offline 2026-11-17: a model per subagent, skills, no checkpointer, nothing on disk). But it needs multi-turn tool-calling chat in LangChain's model type, so either a new Adapter or bypassing our `ChatModel` Target (losing the rate limiter, token accounting, `--max-usd` and the fake LLM). It upgrades `google-genai` 2.28 → 3.4 and `langchain-core` 1.6 → 1.8, adds file tools to every agent, and its free-form tool calls are likely to vary more from run to run. | Not now |
| **B. Our own LangGraph supervisor** | New LLM steps (planner, critic, arbiter) as nodes in the existing v2 graph, each one structured call through `ChatModel.complete`, with conditional edges and caps in code. Less free-roaming than a deep agent, but uses what we have and is easy to measure. | **Chosen (Justin, 2026-11-17)** |
| C. Code-only dedupe (no new LLM steps) | Cheapest. Can't tell which sibling standard fits the problem, or whether a flag is real. | Rejected: sources 2 and 3 need judgment |

## 1. Graph

Today's v2 graph (`agentic/src/agentic/review/v2/graph.py`):
`fetch → segment → plan → band×N → merge → root_cause → aggregate → verify`

The supervised graph adds three steps:

```
fetch → segment → plan (+ planner*) ─► band×(planned) → merge → critic → arbiter → root_cause → aggregate → verify
                  (* inside the plan node, where reviewers are built; cached per assignment)
```

- All three steps are on only in a new **`supervised`** profile (§6). `graded`, `full` and `lean` are unchanged, so the
  baseline stays reproducible.
- Each step can be switched off on its own (§6), so a run can measure one step at a time.
- Multiple choice is untouched (`fetch → mc`).

## 2. Planner (source 1)

**Job:** choose which grade 3–5 reviewers run on an assignment.

- **Input:** the assignment's type, title, prompt, `targets` (the curriculum's, passed through `Assignment.targets`),
  `reading_strand`, and the list of candidate reviewers
  with each one's strand and a one-line description of what its standards cover. **No student work:** the
  decision is about what the assignment exercises, so every student gets the same plan.
- **Output (schema):** for each candidate reviewer, `run` or `skip`, with a reason of 12 words or fewer.
- **Cached per assignment** for the length of a process (in memory, keyed by assignment ID plus the profile's
  tuning hash). One call per assignment, not per submission, which also keeps students in one class comparable.
- **Rules in code, not the prompt:**
  - Grade 6+ reviewers always run (they carry the working grade and root cause).
  - A reviewer whose strand covers one of the assignment's `targets` always runs. An `RL` or `RI` target also
    keeps the grade 3–5 `R` reviewers (Justin, 2026-11-17): they look for the lower-grade reading roots that root
    cause traces. So on a reading assignment the planner decides only about the grade 3–5 writing reviewers.
  - A plan with no usable reply runs everything, is not cached (the next submission asks again), and is recorded
    as `invalid: planner` in the trace.
  - Language (`L`) reviewers always run on written work: every response exercises grammar and mechanics.
  - So in practice the planner decides about the grade 3–5 writing (`W`) and reading (`R`) reviewers.
- **A skipped reviewer's standards** become `not_evident`, with reviewer `planner` and the skip reason in the
  trace. They aren't sent to an LLM.
- **Model:** the default chat model, `low` reasoning.

## 3. Critic (source 3)

**Job:** check each growth area against its cited evidence.

- **Input:** for each growth area after `merge`: the standard's code and full text, the reviewer's support level and
  reason, and the cited segments' text. Every segment is shown numbered, so the critic can see context.
- **Output (schema):** for each growth area, `keep` or `drop`, plus a reason of 12 words or fewer. On `drop`, it
  also gives `met` or `not_shown`.
- **Effect of `drop`:** the verdict becomes `meets` (`met`) or `not_evident` (`not_shown`); its observations are
  removed; the change is recorded in the trace (`critic: dropped, <reason>`).
  - This is an override, which the Stage 2 spec (D7) ruled out for *history* surprises. Here it's a check of
    evidence against text, with no history involved, so D7 doesn't apply. The trace keeps every decision, so
    a teacher-facing audit is possible later.
- **One call per submission** covering all its growth areas, up to `critic_max_items` (default 60), grade 6+
  growth areas first. Beyond that cap, the extra growth areas are kept unchecked and the trace records
  `capped: critic`.
- **Each item stands alone:** a malformed item (a drop with no outcome, or no reason) is kept unchecked; an outcome
  on a keep is ignored. Only a call that fails twice makes the step `invalid`.
- **Model:** the default chat model, `high` reasoning (the strong tier).
- **Blind:** no history, no other reviewers' verdicts, no answer key.

## 4. Arbiter (source 2)

**Job:** one problem → one standard.

- **Clusters (code):** after the critic, growth areas are grouped into clusters by overlapping cited segments.
  - Two growth areas on **one concept line at different grades** (the same `strand.bigIdea.concept`, e.g.
    `7.W.3.A.b` and `9-10.W.3.A.b`) are never clustered together. That's the progression chain, which belongs to
    root cause.
  - Two **siblings on one concept line at the same grade** (e.g. `6.W.3.A.b` and `6.W.3.A.c`) aren't clustered
    together either. They're separate skills. Added 2026-11-17 after the first measuring run: 66 of the arbiter's
    73 absorbed planted codes were siblings, often with a vague reason ("broad revision needed").
  - A growth area with no cited segment isn't clustered.
  - A cluster of one is left alone. If there are no clusters of two or more, the arbiter isn't called.
- **Input:** for each cluster, the cited segments' text plus each member's code, full standard text, support level
  and reason.
- **Output (schema):** for each cluster, a list of **distinct problems**. Each problem has the one standard it
  belongs to, and the members it absorbs, with a reason of 12 words or fewer. Two real, separate problems in one
  segment stay as two problems.
- **Rules in code:**
  - Every member must end up either chosen or absorbed. Each cluster is checked on its own: valid clusters apply,
    and only the invalid ones are asked again once; a cluster still invalid is left unchanged and the trace records
    `arbiter: invalid`.
  - The chosen standard must be a member of the cluster: the arbiter can't introduce a new code.
  - An absorbed growth area becomes `not_evident`, with its observations removed. The trace records
    `arbiter: absorbed into <code>`.
- **One call per submission** covering all its clusters, up to `arbiter_max_clusters` (default 15).
- **Model:** the default chat model, `high` reasoning.
- **Blind**, as the critic is.

**Why after the critic:** the critic removes flags with no real problem first, so the arbiter doesn't spend effort
choosing among false ones.

## 5. What doesn't change

- **Targets and Adapters:** `ChatModel`, `LMSClient`, `ResultsWriter` and `StandardsSource` stay as they are. The new
  steps call `ChatModel.complete(system, user, schema)`.
- **Saved output:** the same tables and columns, with no migration.
  - The steps only change verdicts to `meets` or `not_evident` and remove observations, so `ReviewResult` keeps its
    shape.
  - `submission.prompt_versions` records `planner`, `critic` and `arbiter`.
  - `submission.usage` records their tokens.
- **Root cause, aggregate and Jev verify** run as today, on the cleaned verdicts.
- **Privacy:** the critic and arbiter see segment text in memory only, as the reviewers do today. Their reasons are
  12 words or fewer and never copy student text. The trace is in memory (and `--json`), as today.

## 6. Configuration

- **`bands.toml`:** a new `[profiles.supervised]`, which copies `graded`'s reviewers and adds:

  ```toml
  [profiles.supervised.supervisor]
  planner = true
  critic = true
  arbiter = true
  planner_prompt = "planner.v1"
  critic_prompt = "critic.v1"
  arbiter_prompt = "arbiter.v1"
  critic_reasoning = "high"
  arbiter_reasoning = "high"
  planner_reasoning = "low"
  critic_max_items = 60
  arbiter_max_clusters = 15
  ```
- **Prompts:** `agentic/prompts/planner.v1.md`, `critic.v1.md` and `arbiter.v1.md`. They are versioned and part of
  `tuning_hash`.
- **Per-run switches:** `evaluate` and `review` accept `--no-planner`, `--no-critic` and `--no-arbiter`, so one step
  can be measured at a time.
- **Fake LLM:** `FAKE_LLM=1` gives deterministic planner, critic and arbiter replies (run everything, keep
  everything, absorb nothing), so the tests and the free demo work.

## 7. Evaluation (lab)

`evaluate --course ... --profile supervised` reports what it reports today, plus:

- **Precision and recall at each stage:** after the reviewers (planner applied), after the critic, and after the
  arbiter. These come from the trace, in the same run, so each step's effect is visible without extra calls.
- **The planner's effect** is the baseline (scored from the 2026-11-12 flag log with `--baseline-log`) against the
  "after the reviewers" stage. A skipped reviewer never runs, so a supervised run can't score "before the planner"
  itself. To support this, the trace records the growth-area codes after each stage (codes only, no text).
- **Planted flags lost** at each stage, by step. This is the anti-goal check.
- **Step counts:** reviewers skipped (by reviewer), critic drops (`met` and `not_shown`), absorptions, caps hit, and
  invalid replies.
- **Chain flags reported separately:** an unplanted growth area on the same concept line as a planted one, at
  another grade, is reported as a *chain* flag. Precision is shown with and without them, so the number reflects
  the design choice openly.
- **Cost** per review by step.
- **Flag log:** each flag also records the step that last changed it, so `spot-check` can sample drops and
  absorptions as well as kept flags.

### The measuring run

1. **Same slice as the baseline:** control class, weeks 1–3, the same 6 students (36 reviews; `--students 6` picks
   the same students as the baseline), `--profile supervised`. The baseline numbers for that slice come from the 2026-11-12 flag log and answer key at no cost.
   That run already used `--persist`, so this run doesn't persist.
2. **Run-to-run agreement:** week 1, `--repeat 2` (24 reviews).
3. **Spot-check** 15 drops and absorptions by hand, to confirm that what the steps removed was really wrong.

That's about 60 reviews: roughly $6 at the cost cap, and about 1½ hours at 10 calls a minute.

## 8. Success, and what happens next

**Success** means all of:
- concept precision **0.6 or higher** on the slice (the Stage 2 gate);
- concept recall **within 0.05** of the baseline slice;
- agreement over 2 runs **90% or higher**;
- cost **$0.15 per review or less** (*my call:* about twice today's $0.082, leaving room for two strong calls).

**Then:**
- **If it succeeds:** run the targeted case-study review (the iv2 and iv3 students and their twins, all weeks) on
  `supervised`, and update the team snapshot.
- **If it falls short:** the per-stage numbers show which step fell short. Tune that step's prompt (each step has
  its own version), or decide whether the rest of Stage 2 (history re-check) is needed.

## 9. Tests (TDD, fake chat)

- **Planner:** the code rules hold whatever the model says (6+ and `L` always run; a target's strand runs); skipped
  standards become `not_evident`; the cache gives one call per assignment.
- **Critic:** `drop` changes the verdict and removes its observations; the cap is applied; an invalid reply keeps
  everything.
- **Arbiter:** the clustering never puts two codes on one concept line together (any grade); every member is chosen or absorbed; an
  unknown code is rejected; an invalid reply is retried once, then the cluster is left unchanged.
- **Graph:** with all three switches off, `supervised` gives the same verdicts as `graded` (fake chat). `graded` is
  unchanged.
- **Evaluate:** per-stage precision and recall from a trace, chain flags, and the new flag-log field.
- **Privacy:** no segment text in the trace's step reasons or in the flag log.

## 10. Open questions

1. **The progression chain in the teacher view: decided (Justin, 2026-11-17).** The saved data stays as it is:
   one growth area per unmet step. The Frontend groups a submission's steps on one concept line and shows a
   single line, for example "W.3.A: working at grade 6".
   - **Where the grade comes from:** `verdict.working_grade` on the chain's verdicts. A null working grade on an
     unmet chain means the student is below grade 6.
   - **The lower-grade root:** `finding_link` names it, when root cause found one.
   - This needs a note to the team; it doesn't block this slice.
2. **The cost cap** of $0.15 per review is my call. Justin can change it before the measuring run.

## 11. Left to the builder

- Each step's prompt wording, within the schema and rules above.
- How the fake chat model produces replies for the three steps.
- Where the planner's cache lives (a dict on the graph's closure is enough).
- How a cluster's segment text is shown (numbered, as the reviewers see it).
