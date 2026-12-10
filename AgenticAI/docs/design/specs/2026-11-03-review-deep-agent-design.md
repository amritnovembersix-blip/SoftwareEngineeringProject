# Review Deep Agent (Stage 2): Design

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-11-03
**Depends on:** Stage 1 (`docs/superpowers/plans/2026-11-03-review-stage-1.md`) and its baseline rerun
**Builds on:** `2026-10-28-agentic-framework-v2-design.md` (v2 framework); baseline
`docs/evaluations/2026-11-03-baseline-2.00-control-wk3-lean.md`

## Why

The v2 baseline (2.00-control, weeks 1–3, lean profile) found the planted skill families (recall 0.90). But most of
what it flagged was not planted:

- family precision was 0.30;
- exact-standard precision was 0.11 for the 3-5 reviewer and 0.24 for the 6+ reviewer.

The v2 graph is still a fixed pipeline, very like the MVP, which only proved an agentic pipeline could be built.
Stage 1 fixes the largest structural causes inside the current graph. Stage 2 replaces the fixed pipeline with a
**deep agent** that:

- plans each review;
- launches blind subagents;
- checks their results against the student's history and the teacher's past responses;
- re-checks surprises;
- chooses cheaper or stronger models.

**Decision gate:** build Stage 2 only after Stage 1's rerun.
- **Family precision still well below 0.6:** build it, since its self-review and re-checks are the next lever.
- **Stage 1 reaches it:** build only §5 (the history re-check), as a step in the current graph, and move on to the
  class summary and trends. Justin decides at the gate.

## Decisions from discussion (2026-11-03)

| # | Decision |
|---|---|
| D1 | A **fully agentic deep agent** directs the review: it plans, delegates to subagents, reviews their results and retries. |
| D2 | **Skills** steer the agent: model choice, the 6+ downward search, the evidence bar, multiple choice. **Tools** enforce the hard rules (validation, caps, privacy). A skill is advice; anything that must always hold lives in a tool. |
| D3 | **Subagents are bound to model tiers.** Choosing a subagent chooses cheap or strong, so the agent can't send hard work to a weak model by accident. |
| D4 | Grades 3–5 are reviewed **per grade and strand**: up to 9 subagents (L, W and R at 3, 4 and 5). This is already done in Stage 1 as reviewers; Stage 2 turns them into subagents. |
| D5 | Grade 6+ uses a **downward search**: judge the course grade, then step down until the standard is met or grade 6 is reached. Stage 1 builds it as code; in Stage 2 the agent runs it, with a skill and a tool. |
| D6 | The **student profile** (past verdicts, findings and teacher responses; never student text) goes **only to the main agent**. Subagents are blind to it. |
| D7 | A result outside the expected range triggers an **independent re-check, never an override**. A confirmed surprise is kept and **flagged in the findings** as a change from history. |
| D8 | **Teacher responses** (AGREE / DISAGREE / DISMISS and the reason) are part of the profile. A new finding like one the teacher dismissed is re-checked. |
| D9 | **Multiple choice:** concept-level counting comes in Stage 1. In Stage 2 the agent also uses quiz results to **corroborate** written-work findings (raising confidence) and to **target** a re-check of written work on a weak concept. Pooling across quizzes is left to the trends work. |
| D10 | **Run state** is an in-memory ledger. Only the final verdicts, findings and flags are saved. |

## Non-goals
- Scoring. The no-scoring rule (spec v2 A9) still applies: counts of evidence only, never a quiz score or percent.
- Class summary and trends (the next spec); cross-subject strengths; self-hosted models.
- Persisting the agent's conversation, scratch space or trace. Only `--json` and the lab's saved runs keep the trace,
  as today.

## 1. Architecture

```
review_one ─► ReviewAgent (main deep agent, cheap/mid model)
                │  skills: planning, model-choice, progression-search, evidence-bar, multiple-choice, recheck
                │  tools (main only): get_student_history, get_teacher_responses, get_quiz_signals,
                │                     launch_subagent, recheck, record_decision, finish
                ├─► subagent "grade-3-language"  (cheap)  ─┐
                ├─► subagent "grade-4-writing"   (cheap)   │ each: sees the standards slice + the segments only;
                ├─► ... up to 9 grade×strand subagents     │ tool: record_judgments (validated)
                ├─► subagent "progression-step"  (strong) ─┤ one step of the 6+ downward search per call
                ├─► subagent "critic"            (strong) ─┤ checks growth areas against the cited evidence
                └─► Jev verify (existing)                  ┘
                ▼
            Ledger (in-memory run state) ─► ReviewResult (as today + flags) ─► ResultsWriter
```

- **Harness:** a deep-agent harness that supports named subagents with their own model and tools, skills
  (instruction files loaded on demand), and in-memory state only. LangChain `deepagents` on LangGraph is the first
  candidate. **Open question 1:** confirm that the installed version supports a model per subagent, skills, and
  running with no checkpointer before committing to it. The fallback is our own LangGraph supervisor with the same
  tools and skills.
- **Main agent model:** a cheap or mid model. It plans and arbitrates, and does not judge standards itself.
- **Targets and Adapters are unchanged.** ChatModel, LMSClient, ResultsWriter and StandardsSource stay as they are.
  New: `StudentHistory` (a Target) with a Postgres Adapter and an in-memory fake.

## 2. Subagents
| Subagent | Model tier | Input | Output (via `record_judgments`) |
|---|---|---|---|
| `grade-{g}-{strand}` (g in 3–5; strand L, W or R) | cheap by default; the agent may escalate to strong | that grade and strand's standards, the segments, the assignment context | per-standard verdicts (as `PerStandardOut` today) |
| `progression-step` | strong | one grade's sub-expectations for a set of concept groups, plus the segments | met / growth area (support level) / not evident per group, for that grade |
| `critic` | strong | a set of growth areas with their cited segments and the standard text | keep / doubt per growth area, with a reason of 12 words or fewer |

- **`record_judgments`** runs today's `BandReviewer` guards: known codes, no duplicates, reasons of 12 words or
  fewer, segments in range, support level only on growth areas, a strength note of 1–40 words. It returns the
  rejected entries to the subagent so it can fix them. A result is accepted only through this tool.
- **Blindness:** subagents have no history, quiz or teacher tools. That is enforced by their tool lists.

## 3. The main agent's loop (guided by skills, bounded by caps)
1. **Plan:** read the assignment type and the segments, and the student's history (`get_student_history`). Choose
   which grade×strand subagents to launch. A strand the assignment doesn't exercise may be skipped, and the skip is
   recorded as `not_evident` with a reason.
2. **Delegate grades 3–5:** launch the chosen subagents.
3. **Downward search at 6+:** call `progression-step` for the course grade. For the groups still unmet, call it for
   the next grade down, until a group is met or grade 6 is reached. Only steps checked and unmet become growth
   areas; the first met step is the working grade.
4. **Check:**
   - Compare each result with the **expected range** from history: a new growth area on a long-met concept, a
     working grade jump of more than one, a strength against a steady growth area, flip-flopping, or a growth area
     like a dismissed one (D8).
   - Run the critic on all growth areas, or on a sample by policy.
   - Use quiz signals to corroborate (D9).
5. **Re-check** each surprise or doubt with a fresh subagent call, on a strong model if the first was cheap.
   - Agree: keep the result and **flag** it (§6).
   - Disagree: resolve it and record that it happened.
6. **Finish:** the ledger becomes a `ReviewResult`.

**Hard caps** (code, not skills; configurable in `review-settings.toml`):
- subagent calls per review (default 20);
- re-checks per review (default 5);
- retries per subagent (2);
- the existing tokens-per-minute and daily limiters, plus a per-review token budget.

When a cap is hit the agent must finish with what it has, and the result records `capped: <cap>`.

## 4. Ledger (run state)
- **Contents:** for each standard or group, the candidate results from each attempt, re-check requests and results,
  the expected range, and the final decision with a reason (12 words or fewer).
- **Plan:** the agent's plan as a list of steps.
- **Lifetime:** in memory for the run only. It is never checkpointed or logged. The final decisions map onto today's
  `Verdict` / `Finding` / `FindingLink`; the rest goes only to the in-memory trace.

## 5. Student profile (`StudentHistory` Target)
- **Built from saved rows only:**
  - per concept, the last N verdicts, support levels and working grades, with assignment dates;
  - a stability count, e.g. "growth area in 4 of the last 5";
  - teacher responses on past findings (kind and reason);
  - optionally, the class pattern on the same assignment, for a student's first assignment.
- **Read-only.** The Postgres Adapter reads `verdict`, `finding`, `teacher_response` and `submission`; the fake is
  used in tests and the lab.
- **Cold start:** with no history, the agent relies on the critic and Jev only.
- **This piece alone** (expected-range check plus independent re-check) can run as a step in the current graph if
  the decision gate says only §5.

## 6. Saved output (migration V8)
- **New `finding` columns:**
  - `history_flag`: `changed_from_history` | `matches_history` | `no_history`;
  - `recheck`: `none` | `agreed` | `overturned`;
  - `quiz_corroborated bool`.
  All are nullable and additive.
- **`submission` gains** `agent_plan_version` and `caps_hit jsonb`.
- **Teachers see** a confirmed surprise flagged in the findings, as Justin decided (D7).

## 7. Multiple choice in Stage 2
Stage 1's concept-level counting stays deterministic. Stage 2 adds two things:
- `get_quiz_signals`: concept-level picks from the student's recent quizzes, for the main agent only.
- **Corroboration:** a written-work growth area on a concept with a quiz signal gets `quiz_corroborated = true` and
  higher confidence.
- **Targeted re-check:** a weak quiz concept the written work didn't judge triggers a re-check of the student's
  latest written work on that concept.

Pooling across quizzes for display stays with the trends spec.

## 8. Evaluation (lab)
`evaluate --course` gains:
- **precision and recall** before and after re-checks;
- the **re-check rate** and its **agreement rate**;
- **change detection:** do confirmed `changed_from_history` flags line up with the planted trajectory changes,
  especially in the intervention twin? A history check that hides real improvement is a failure;
- **run-to-run variation** with `--repeat`, now expected to be higher;
- cost and calls per submission, by subagent and model tier.

Success means it beats Stage 1 on family precision with recall no lower, detects the planted changes, and stays
within a set cost per submission (to be agreed at the gate).

## 9. Privacy and safety
- The agent's messages and scratch space contain student text, so they stay in memory and are never logged or
  checkpointed.
- History contains no student text.
- Error records use the exception class only.
- Skills and prompts are versioned files and part of `tuning_hash`.

## 10. Synthetic data needed for Stage 2
- **Multi-week history:** reviews saved across several weeks per student, so profiles exist. The semester simulator
  produces this.
- **Synthetic teacher responses:**
  - per planted and unplanted finding, a plausible AGREE / DISAGREE / DISMISS with a reason of 12 words or fewer;
  - mostly DISMISS on unplanted findings, mostly AGREE on planted ones, with some noise;
  - so the D8 feedback can be tested.
- **Planted changes:** the existing trajectories already plant improvement and regression in the intervention twin.
  Add a small number of "surprise" weeks (a sudden regression) to test re-checks.
- **Quizzes:** the Stage 1 format of 10 items on 2–3 concepts.

## Open questions
1. **Harness:** `deepagents`, or our own LangGraph supervisor? Check per-subagent models, skills and no-checkpointer
   operation.
2. **Main agent model tier,** and whether the critic runs on every growth area or a sample.
3. **History window N** and the thresholds for "outside the expected range".
4. **Cost target** per submission for Stage 2.
