# Data rework: standards, profiles and essays that match the answer key

**Status:** started 2026-11-25. Steps 1-3 done (2026-11-28); step 4 next. This plan tracks the work; no code is planned
yet.

**Why:** the course essays and the answer key have drifted apart.

- **The cause:** the plan planted faults by skill family without checking whether an assignment type could show
  them. For example, paragraphs got essay-level faults.
- **What has been fixed so far:** the review and the key were patched piecemeal (Revise and Edit, then the essay-only
  codes, then "name the author"). The essays themselves were never rewritten.
- **Three kinds of mismatch now affect the scores:**
  - **Faults in the essay that are no longer in the key.** These make precision look worse than it is.
  - **Faults in the key that one paragraph can barely show.** These make recall look worse than it is.
  - **Faults in the key that the writer never wrote.**
- **The effect:** tuning against this key has limited value, so accuracy tuning pauses until the data is fixed.

**Scope:** weeks 1-3, 6 students, both classes (2.00-control and 2.00-intervention), the same slice as every run since
Nov 17.

## Steps

Each step builds on the one before.

- [x] **1. Standards review by assignment type (Justin).** For every standard we review, decide which assignment
  types can show it: multiple choice, short answer, paragraph, essay. Use the worksheet
  `docs/reviews/2026-11-25-standards-by-assignment-type.csv`.
  - **Worksheet:** one row per reviewable standard (423). The columns:
    - **Given:** code, grade, strand, concept, standard text.
    - **`current_rule`:** today's exclusion, if any.
    - **`planted_<type>`:** how often the plan wrote the fault into each assignment type, across all 799 generated
      submissions in both classes.
    - **`planted_not_in_key`:** faults written into the essays but no longer in the key.
    - **`run_hits` / `run_false_flags` / `run_misses`:** from the two Nov 24 planner-fix runs (control, weeks 1-3,
      6 students).
    - **To fill in:** `ok_<type>` (yes / no) and `notes`. Only 64 standards were ever planted, so those rows matter
      most for steps 2 and 3.
  - **Result:** one record of standard and assignment type. The review's exclusions (`exclude_by_type`) and the
    answer key's list (`SINGLE_DRAFT_EXCLUDED`) are both built from it, instead of two hand-kept lists.
  - **Done (2026-11-27).** Justin's review: `docs/reviews/2026-11-25-standards-by-assignment-type-reviewed.csv`.
    - **Status column:**
      - `x`: no action.
      - `drop`: remove the standard everywhere (assignments, submissions, the reviewer).
      - `keep`: keep it planted.
      - `change`: stop planting it.
      - `review`: an open question, answered below.
      - `context`: the standard fits only assignments that ask for it.
    - **Counts:** 78 drop, 10 keep, 2 change (3.L.1.A.e, 5.L.1.B.g). 4.L.1.A.i was marked drop by mistake and is
      kept.
  - **Rules from the review (each changes both the reviewer and the answer key):**
    - **Assignment-dependent standards** (drama, poetry, historical context, word meaning): judged only when the
      assignment calls for them; otherwise `not_evident`. Planted only in assignments that call for them. Word
      meaning (RL.1.B / RI.1.B) fits multiple choice and short answer, not paragraphs or essays.
    - **Depth by assignment type:** the type and its instructions set the expected depth. A short answer shows a
      little mastery and an essay more. This applies to RL.1.A and RI.1.A in every type.
    - **Mastery above grade:** when the course is above a standard's grade (mostly grade 3-5 L), the reviewer checks
      that the skill is mastered. Plant only clear failures.
    - **Essay as final draft:** the draft and writing-process standards (W.1.B, Revise and Edit W.3.A, grade 6+
      W.2.A development) are judged on essays only. The reviewer assumes the essay followed the process. They are
      never planted in paragraphs or short answers.
    - **RL.3.D (comprehension):** judged at the course grade only, and flagged only when the work clearly misreads
      the text. Grades 6-8 RL.3.D are duplicates (the wording doesn't change by grade); they are dropped and not
      planted. Later idea: infer RL.3.D from the other RL findings.
    - **RL.2.C and other standards whose wording changes by grade:** judged by progression, meaning the highest grade
      step the work shows.
  - **Curriculum changes (made in step 3, with the regenerated submissions):**
    - a21 q3 is retagged from 9-10.RI.3.A (dropped) to **9-10.RI.2.C**, and reworded around the effect of repeating
      "everywhere in the world". a21's targets become 9-10.RI.1.A and 9-10.RI.2.C.
    - **Two more essays per module** (4 new). Organization, grade-level conventions and vocabulary are otherwise
      visible only in the week 5 and week 11 essays.
    - **A vocabulary question** in each module's short answer. No short answer targets word meaning today.
  - **Planting check against the review** (scratchpad scripts `planted_check.py` and `family_matrix.py`, both
    classes, all weeks):
    - **The scale:** 3,353 of 5,695 planted fault slots are in an assignment type the review says can't show them.
    - **Organization:** visible only in the 2 essays (0 of 1,204 short-answer and paragraph slots).
    - **Conventions at grade 6+:** these exist only as Revise and Edit (no L strand above grade 5). Paragraphs can
      show only the grade 3-5 L steps.
    - **Vocabulary:** visible only on 2 multiple-choice tests and the essays.
    - **Wrong-type plants:** dropped and changed codes are still planted (258 slots), and draft codes are planted in
      paragraphs and short answers (196 slots).
  - **Reviewer organization:** moved to step 3b (2026-11-28). It was parked here as "not decided" and never came
    back; see the process note under Log.
- [ ] **2. Student profiles and weaknesses.**
  - Check each planted fault against step 1. A fault must be visible in the assignment type it is planted in.
  - Check each student weakness. A weakness that no week 1-3 assignment can show is untestable. Decide whether to
    keep it unscored or swap it for a testable one.
  - Planting checks step 1's record from now on, so an invisible fault can't be planted again.
  - Add the 4 essays and 2 vocabulary questions to the curriculum plan.
  - Consider reworking the profiles (open). Thin cases: "Regressing" starts in week 7 and shows organization only in
    late essays; "Vocabulary" has little evidence.
  - **Evaluation slice (decided 2026-11-27): weeks 1-4, 6 students, both classes.** It is the earliest range with
    every assignment type twice: multiple choice a01 and a05, short answer a03 and a07, paragraph a02 and a08, essay
    a04 and a06. That is 6 written reviews per student (36 per class), up from 4. It is all literature module and all
    before the interventions take effect (week 5), so it measures the reviewer, not the twin study. The informational
    module (weeks 6-11) and Regressing (from week 7) are outside it.
- [x] **3. Rewrite affected submissions.** Done 2026-11-28.
  - **Regenerated:** the whole 2.00 course, both classes, all 11 weeks and 18 students, written with
    gemini-3.8-flash (every old submission was cleared so none stays paired with the new key).
    - Fidelity: control 99% (2 misses), intervention 97% (8 misses); multiple choice 216/216.
    - Keyed faults: control 1,806, intervention 1,399. 0 are invisible in their assignment type; no `any_of` rows.
  - **Standards:** the 343 reviewable standards were loaded into the port-5432 Postgres (`sass-agentic`). The port-5439
    database (`sass-real`) still holds 432; reloading it needs the 2.00 results of Nov 12 and 15 deleted first.
  - **New baseline** (supervised profile, Claude Haiku 5.5, weeks 1-4, 6 students; earlier scores don't compare):

    | Class | Scored | Precision | Recall | Concept P | Concept R | P without lower-grade flags | Cost |
    |---|---|---|---|---|---|---|---|
    | control | 48/48 | 0.43 | 0.33 | 0.46 | 0.48 | 0.59 | ~$0.72 |
    | intervention | 47/48 | 0.41 | 0.34 | 0.44 | 0.50 | 0.56 | ~$0.71 |

    - **By stage (control):** reviewers 0.33/0.36, critic unchanged, arbiter 0.41/0.32 (7 real faults lost).
    - **Lower-grade flags:** 40-42 per class are the largest single source of extra flags.
    - **The critic** dropped 3-7 flags per class; the arbiter merged 36-56.
    - **Working grade:** exact 40% (control) and 28% (intervention).
    - Reports: `agentic_lab/local/reports/evalv2-20261128T160307` (control), `evalv2-20261128T163158`
      (intervention). The cost is computed from `pricing.toml`; the report says "unknown" because the price table has
      no entries for the `@low` / `@high` model names.
- [ ] **3b. One finding per problem: regroup the reviewers.** Added 2026-11-28.
  - **The problem:** today each grade 3-5 strand has its own reviewer, and none sees the others. One error is flagged
    at several grades (a subject-verb agreement error as both 3.L.1.A.e and 4.L.1.A.e). The arbiter is told never to
    merge codes on one concept line, so all of them reach the teacher. The key plants one code, so the rest count as
    extra flags (40-42 per class in the step 3 baseline).
  - **The idea (from step 1, 2026-11-27):** one reviewer per big idea instead of per grade: Language (L); Writing
    process (W.1); Writing types (W.2); Research (W.3); Reading evidence and meaning (RL/RI/R .1); craft and structure
    (.2); across texts and context (.3). It could also be the deep agent's grouping.
  - **Open questions:**
    - Which code a problem gets when the work fails several grade steps: the highest failed grade, the lowest (the
      root), or the best-fitting one.
    - How the working grade and root cause still show how far down a gap goes.
    - Cost and the planner, which skips reviewers by grade band.
    - What the Nov 18-19 R3 trial (one grade 3-5 language reviewer, undone for lost recall) means for it.
  - **Next:** a design for Justin to approve, then a run on the weeks 1-4 slice against the step 3 baseline.
  - **Phase A measured (2026-11-28, branch `feat/arbiter-cross-grade`, not pushed):** design
    `docs/superpowers/specs/2026-11-28-one-finding-per-problem-design.md`, same slice, model and standards as the
    step 3 baseline.

    | | Control base | Control A | Intervention base | Intervention A |
    |---|---|---|---|---|
    | Final precision / recall | 0.43 / 0.33 | 0.47 / 0.25 | 0.41 / 0.34 | 0.43 / 0.28 |
    | Concept precision / recall | 0.46 / 0.48 | 0.55 / 0.40 | 0.44 / 0.50 | 0.45 / 0.41 |
    | Reviewers-stage precision / recall | 0.33 / 0.36 | 0.31 / 0.29 | 0.34 / 0.36 | 0.30 / 0.29 |
    | Arbiter precision gain | +0.08 | +0.13 | +0.04 | +0.08 |
    | Real faults lost at the arbiter | 7 | 10 | 6 | 6 |
    | Grade 3-5 extras, same line as a planted code | 36 | 18 | 39 | 17 |
    | Cross-grade absorptions (planted among them) | - | 30 (8) | - | 28 (4) |
    | Cost | ~$0.72 | ~$0.72 | ~$0.71 | ~$0.73 |

    - **The bar:** the arbiter's gain beats the baseline in both classes. Faults lost: control +3 (bar was +2),
      intervention even. So control misses the bar by one fault.
    - **The cross-grade merges lose real faults:** 12 of 58 absorbed a planted code, where the key planted two grades on
      one line as separate skills.
    - **The reviewers found less this run** (recall 0.29 against 0.36 in both classes) with no reviewer change. That is
      run-to-run noise. It accounts for most of the drop in final recall, so final scores don't isolate Phase A.
    - Reports: `evalv2-20261128T215838` (control), `evalv2-20261128T223147` (intervention). Absorption spot-check:
      `agentic_lab/local/reports/spot-check-2026-11-28-absorbed.md` (local only).
  - **Stepped deep review measured (2026-11-29, branch `feat/deep-agent`, not pushed):** design
    `docs/superpowers/specs/2026-11-29-stepped-deep-review-design.md` on that branch. The deep agent's groups are
    `supervised`'s band reviewers; grade 6+ first, then a full grade 3-5 sweep, then directed follow-ups; Phase A's
    rule sits in `settle`. Same slice, model and standards.

    | Final precision / recall | Control | Intervention |
    |---|---|---|
    | `supervised` (step 3 baseline) | 0.43 / 0.33 | 0.41 / 0.34 |
    | `supervised` + Phase A | 0.47 / 0.25 | 0.43 / 0.28 |
    | `deep` (concept-line groups) | 0.21 / 0.14 | 0.27 / 0.21 |
    | **`stepped`** | **0.38 / 0.38** | **0.40 / 0.41** |

    - **Stepped, more detail:** concept 0.38 / 0.52 (control), 0.39 / 0.51 (intervention). Subagents-stage
      0.30 / 0.40 and 0.31 / 0.40; the coordinator added +0.06 precision in both and lost 5 and 1 planted faults.
      Chain flags 39 and 38; precision without them 0.47 and 0.51. Working grade exact 29% and 35%.
    - **Recall is the best of the four** (+0.05 and +0.07 over the baseline); precision is a little below it.
    - **Cost:** about $1.90 and $2.00 per class ($0.053-0.056 per written submission), against about $0.72 for
      `supervised`. Every review finished inside the $0.10 cap (mean 24 tool calls); none ran out of budget.
    - Reports: `evalv2-20261129T041658` (control), `evalv2-20261129T041745` (intervention), in the deep-agent
      worktree's `agentic_lab/local/reports/`.
- [ ] **4. AI-as-teacher sample (allowed by the professor in place of a real teacher).** A small independent
  reference that doesn't depend on our generator.
  - A stronger model than the reviewer (Sonnet 5.5 or Opus 5.5) acts as the teacher, so the review isn't scored by
    its own model family.
  - **Writing:** given an assignment, the teacher writes sample answers that fall short of chosen standards.
  - **Labeling:** the teacher also labels some existing submissions, which gives a teacher-agreement number.
  - Justin spot-checks a few of each.

## On hold until the steps are done

- **The planner fix and the "name the author" exclusion** (branch `feat/planner-writing`, not pushed). Step 1 may
  change what is excluded, so this branch is rebased or redone after it.
- **Reviewer prompt work:** sibling-code lines for grade 3-5 language, writing hints, and a grade 6+ organization
  guide.
- **A Sonnet 5.5 run** to find the model's ceiling.
- **Reloading the standards in Postgres** (with step 1's drops). This is needed before the next measured run.
- **The review's per-type visibility:** the scope step reads step 1's record instead of `exclude_by_type`. This is
  the one code change the rules need. The depth, mastery and final-draft rules become new reviewer prompt versions.

## To consider after step 4

**A deep agent LangGraph workflow for the review.** It is built and paused on branch `feat/deep-agent` (not pushed;
design `docs/superpowers/specs/2026-11-26-deep-agent-review-design.md`). It will be measured on the clean data. Things
to weigh:
- **Measurement:** run-to-run consistency and measured accuracy, which the professor asked for.
- **What has changed:** why it would now beat the fixed supervisor graph. That graph was chosen over a deep agent on
  2026-11-17 (`docs/superpowers/specs/2026-11-17-review-supervisor-design.md`).

## Log

- 2026-11-25: plan written; standards review (step 1) under way.
- 2026-11-26: deep agent built on `feat/deep-agent`, audited, then paused.
- 2026-11-27: step 1 done. Rules, curriculum changes and the planting check recorded above.
- 2026-11-27: visibility record built (plan `2026-11-27-visibility-record.md`); planting and the key read it. Step 3
  regenerates the submissions.
- 2026-11-28: step 3 done. Course regenerated, standards reloaded (5432), weeks 1-4 baseline recorded in step 3.
- 2026-11-28: step 3b added. The reviewer regrouping idea was parked in step 1 as "not decided" with no point to
  return to it, so it was never built or raised again.

**Process note:** an idea parked as "not decided" goes on the "On hold" list with the step where it comes back for a
decision. It doesn't stay in a step's notes.
