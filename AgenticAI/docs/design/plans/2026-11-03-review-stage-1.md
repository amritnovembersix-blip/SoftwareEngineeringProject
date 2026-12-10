# Review Stage 1 Implementation Plan (the simple fixes)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** raise review precision inside the current v2 graph, before deciding on Stage 2
(`docs/superpowers/specs/2026-11-03-review-deep-agent-design.md`).

**Why:** the baseline (`docs/evaluations/2026-11-03-baseline-2.00-control-wk3-lean.md`) has family precision 0.30
and recall 0.90. By reviewer, on exact standards:
- **3-5:** precision 0.11. One judge sees about 270 standards and makes 46 follow-up calls.
- **6+:** precision 0.24. One judgment marks every grade above the working grade as a growth area (Ruling T6a), so
  9-10/8/7.W.3.A top the unplanted list.

Two more problems:
- **Multiple choice** never produces a growth area (0 found, 14 missed). Quizzes spread 15 distractors over 13–15
  standards, so 2 picks on one standard never happen.
- **67 planted codes** were judged by no reviewer.

**Design (agreed in discussion, 2026-11-03):**
1. Grades 3–5 are reviewed per grade and strand: up to 9 reviewers (L, W and R at 3, 4 and 5).
2. Grade 6+ uses a downward search: judge the course grade, then step down until met or grade 6. Only steps that
   were checked and unmet are growth areas, and the first met step is the working grade.
3. Multiple choice counts by concept instead of by standard, on quizzes of 10 questions over 2–3 concepts (data
   side).

**Spec:** this plan carries its own small design, above. Stage 2 has the separate spec. Rules from
`2026-10-28-agentic-framework-v2-design.md` and CLAUDE.md still bind: no student text stored, GoF Targets and
Adapters, never scoring, and growth area / support level wording.

## Global Constraints
- The v2 constraints are unchanged (see the v2 plan's Global Constraints). The MVP pipeline is untouched.
- Every reviewable standard still belongs to exactly one reviewer in each profile, for every course grade 3–12. The
  coverage test in `test_tuning.py` must pass for the new profile.
- No scoring. Multiple choice uses counts of picks and correct answers per concept only.
- Results stay comparable with the baseline: same eval command, same course and weeks, and the reasoning levels
  recorded.

## Review Focus
1. **The downward search stops.** It ends at the first met step or at grade 6. It never asks about a step twice,
   and its call count is at most the number of steps.
2. **Merged steps:** grades with identical wording form one step. The search treats them as one.
3. **Not evident:** a group not evident at the course grade is not searched further. All its codes are
   `not_evident`.
4. **Grade 3–5 courses:** the new profile's reviewers for grades above the course grade are dropped. No reviewer
   with zero standards is called.

---

### Task 0: Why 67 planted codes were never judged (investigation, no code)
**Files:** read only. Use `docs/evaluations/2026-11-03-baseline-...` and the baseline JSON in
`agentic_lab/local/reports/evalv2-20261103T002903.json`, or rerun with FAKE_LLM.
- [ ] List the codes counted as "unreviewed" in the baseline run. Classify each: an MC-only standard; a strand the
  lean profile filters (`reading_strand`); a code outside the catalog; or something else.
- [ ] Write the finding into this plan's ledger. If it is a bug, add a fix task before Task 2.

### Task 1: Profile `graded`: grades 3–5 per grade and strand
**Files:** `agentic/config/bands.toml`, `agentic/src/agentic/config.py` (`bands_profile` Literal gains `graded`;
make it the default), `agentic/tests/test_tuning.py`.
- [ ] Failing tests:
  - `graded` loads;
  - coverage is exactly one reviewer per code, for course grades 3–12;
  - `plan_reviewers(graded, 4)` drops the grade-5 reviewers;
  - grade 9 gives 9 per-standard reviewers plus the 6+ reviewers.
- [ ] Add `[profiles.graded]`:
  - **Grades 3–5:** `3-language`, `3-writing`, `3-reading`, `4-language`, `4-writing`, `4-reading`, `5-language`,
    `5-writing` and `5-reading`, each with `grades = [g, g]`, mode `per_standard`, prompt `per_standard.v1`, and
    `reasoning = "low"`.
  - **Grade 6+:** `6+-writing` (W) and `6+-reading` (RL, RI), mode `progression`, prompt `progression.v3` (Task 2),
    and `reasoning = "high"`.
- [ ] Pass; commit `"Profile graded: grades 3-5 per grade and strand"`.

### Task 2: The downward progression search
**Files:**
- `agentic/src/agentic/review/v2/schemas.py`: `StepJudgment` (group, verdict `meets|growth_area|not_evident`,
  support_level, evidence, notable_strength, strength_note) and `StepOut` (judgments).
- `agentic/src/agentic/review/v2/bands.py`: a new `mode = "search"`. The existing `progression` mode stays
  unchanged, so v2 progression runs and search runs can be compared.
- `agentic/prompts/progression.v3.md`: judge one grade's sub-expectations per group.
- `agentic/src/agentic/tuning.py`: validate the mode.
- Tests: `agentic/tests/review/v2/test_bands.py`.

**Behavior:**
- **Rounds:** round 1 asks about the top step of every group in one call. Each later round asks, in one call, about
  the next lower step for the groups still unmet. It stops when every group is met or not evident, or when no lower
  step at grade 6 or above remains.
- **Verdicts per group:**
  - steps checked and unmet are `growth_area`, with that round's support level;
  - the first met step is the working grade, and its codes are `meets`;
  - steps below the met step are `meets`, with no evidence and `working_grade` set (implied by a met higher grade);
  - no step met down to grade 6 sets the working grade to null (below the band);
  - not evident at the top step makes every code `not_evident`.
- **Kept from today:** the per-step-level inversion flag, follow-ups for omitted groups, every guard (unknown or
  duplicate group, evidence, reasons, strength notes), and the usage sum across rounds.
- [ ] Failing tests (scripted FakeChatModel, one handler per round):
  - grade-9 course, 9-10 unmet, 8 unmet, 7 met: three calls; growth areas at 9-10 and 8; working grade 7; 6 is
    meets;
  - met at the top step: one call, everything meets, working grade 9;
  - nothing met: four calls, working grade null, four growth steps;
  - not evident at the top: one call, all not evident;
  - merged 7/8 is treated as one step;
  - an omitted group gets one follow-up within its round;
  - the call count is at most the number of steps.
- [ ] Implement; the graph needs no change, since the reviewer's interface is the same. Pass. Run the full
  production suite. Commit `"Progression downward search (progression.v3)"`.

### Task 3: Multiple choice by concept
**Files:** `agentic/src/agentic/review/v2/mc.py`, `agentic/tests/review/v2/test_mc.py`, and a new
`agentic/src/agentic/standards/codes.py` with a production `concept_of(code)` (the first 4 segments). The lab's
`eval.concept_of` re-exports it, so production and lab share one definition. Merge note: the trends branch has its
own `concept_code()` in `agentic/analytics/timeline.py`, which should switch to `standards/codes.py` when the
branches merge.

**Behavior:**
- **Grouping:** group the item's own standard and each distractor's standard by concept, meaning the code's first 4
  segments (`concept_of`; e.g. `3.R.1.B`). This matches the eval's concept level.
- **Counts per concept:** `items` (items touching the concept, answered or not, per Ruling T7a) and `picks`
  (distractor picks on it).
- **Verdict:** growth area when picks ≥ `mc_finding_min_picks` (default 2); meets when picks = 0 and every item
  whose own standard is in the concept was answered correctly; otherwise not evident.
- **Rows:** verdicts and findings are written for the concept's standards that were actually picked or asked, so
  rows stay per standard. The finding goes on the most-picked standard, and its observations cover each pick.
- **Unchanged:** the support level and confidence come from picks ÷ items as today; the reason is the misconception
  trimmed to 12 words; there are no LLM calls.
- [ ] Failing tests:
  - two picks on different standards of one concept give a growth area (today they don't);
  - one pick gives an observation only;
  - all correct gives meets;
  - the threshold setting is respected;
  - a 10-item, 3-concept quiz fixture behaves as designed.
- [ ] Implement; pass; commit `"Multiple choice counted by concept"`.

### Task 4: Synthetic data changes (data session, not agentic)
Hand this task to the data session as a brief; the agentic side only consumes the result.
- **Quizzes:** 10 items over 2–3 concepts, at least 3 items per concept. Each distractor is tagged with one
  misconception and one standard **inside its item's own concept code** (grade included, e.g. `3.R.1.B`). To test a
  lower-grade misconception, give that lower-grade concept its own items (still at least 3), never a cross-grade
  distractor, which would split the count across concepts (Task 3 groups by concept code).
  Apply this to every multiple-choice assignment in the ela9-v2 curriculum, and rebuild the answer keys.
- **Answers:** a student's distractor picks follow their planted levels for that concept, as `choose_answers` does
  today. Planted concepts should produce 2 or more picks often enough to be detectable.
- **Expected labels:** expected growth codes for a multiple-choice submission are the concept's planted standards
  that the quiz actually tests.
- **Fidelity:** extend the checker's multiple-choice check to concepts.
- **Regenerate:** the 2.00 slice through week 3, both twins. Essays need no regeneration unless the plan changes
  them.
- **Later (for Stage 2):** synthetic teacher responses, multi-week history through the simulator, and a few
  "surprise" weeks. See the Stage 2 spec §10.

### Task 5: Rerun the baseline and compare
**Prerequisites:** Tasks 1–3 merged, plus Task 4's data merged (or run the written-work comparison without new
quizzes and note it).
- [ ] Load standards if needed. Run
  `evaluate --course 2.00-control --through-week 3 --profile graded --max-usd 6.5` (the reviewers' reasoning levels
  are set in the profile; `LLM_REASONING=low` for root cause). Commit the Markdown to `docs/evaluations/`.
- [ ] Compare with the baseline: family and per-standard precision and recall by reviewer, support-level confusion,
  working grade, inversions, links, multiple-choice recall, unplanted top 15, cost, **calls per submission, search
  rounds per submission, and wall time per submission**.
  - `graded` becomes the default, with up to 9 + 2 reviewers and up to 4 search rounds, so calls per submission rise
    even as prompts shrink. Report the change.
  - `lean` stays available for free-tier demos and the simulator. If calls or time are too high for the demos, note
    that in the gate note.
- [ ] Write a short decision note for the Stage 2 gate (spec §Why): family precision versus 0.6, and what remains.

### Task 5b: Spot-check the data before the gate (Justin, about 20 minutes)
Some flags counted as over-flagging may be real mistakes in the generated text that nobody planted, and both checker
models only look for severe ones. If so, family precision 0.6 may be out of reach whatever the reviewer does.
- [ ] From the rerun, list the 10 most frequent unplanted flags. For each, give the submission id, the standard, the
  reviewer's 12-word reason and the cited segment numbers. Use the lab's Review one tab or `review --course ... --json`
  to see the text locally; nothing is committed.
- [ ] Justin marks each one **real** (the text really shows it) or **false**. Record only the tally and codes in the
  gate note.
- [ ] **Gate rule:** if most are real, the gap is in the data. Fix the data or the answer key before judging Stage 2.
  If most are false, the gap is the reviewer, and the 0.6 gate applies.

### Task 6: Docs
**Files:** `agentic/README.md` (the graded profile, the downward search, multiple choice by concept),
`docs/sass_agentic_class_diagram.puml` (the search mode), and the v2 spec
`2026-10-28-agentic-framework-v2-design.md`:
- §1 progression bullet: point to the search mode;
- decision **A3** and §1's `mc_lookup` bullet: picks are counted per concept code, and the threshold is
  `mc_finding_min_picks` picks on one concept in one quiz.
- [ ] Update, and commit `"Stage 1 docs"`.

## What is agentic and what is data
| Work | Owner |
|---|---|
| Tasks 0–3, 5, 6 | agentic (this branch) |
| Task 5b: spot-check 10 unplanted flags | Justin |
| Task 4: 10-question concept quizzes, answers, expected labels, fidelity, regenerating the slice | synthetic data session |
| Stage 2 data (teacher responses, history, surprise weeks) | data session + simulator, later |
