# One finding per problem: the arbiter merges across grades 3-5

**Status:** Phase A built and measured, 2026-11-28 (branch `feat/arbiter-cross-grade`); the result is in §6. Step 3b of the data-rework plan
(`docs/superpowers/plans/2026-11-25-data-rework.md`). Phase A is designed here. Phase B (the regrouped reviewers) gets
its own design after Phase A is measured.

## 1. Why

One student error often reaches the teacher as several growth areas at different grades. Example from the step 3
baseline: the essay was planted with 4.L.1.A.e ("use subject/verb agreement with 1st, 2nd, and 3rd person pronouns").
The grade 3 language reviewer also flagged 3.L.1.A.e ("use subject/verb agreement in sentences") on the same
sentences.

- **For the teacher:** the same problem shows up two or three times, at different grades.
- **For scoring:** the key plants one code, so the copies count as extra flags.

**The cause:**

- **The grade 3-5 reviewers work alone.** Each grade and strand has its own reviewer (`3-language`, `4-language`,
  `5-language` and so on in the `supervised` profile), and none sees the others' flags.
- **The arbiter is barred from merging them.** It is the one step that sees every flag together, but `_conflict` in
  `agentic/src/agentic/review/v2/supervisor.py` never puts two codes on one concept line in a cluster, at any grade.
- **Where that rule came from:** the Nov 17 commit `6d02e47` added it because the arbiter was merging same-grade
  siblings (6.W.3.A.b into 6.W.3.A.c), which are separate skills. The cross-grade half came from the progression
  chain convention (supervisor design §10, 2026-11-17): at grade 6+, one growth area per unmet grade step.

**Where the extra flags come from** (step 3 baseline, control, intervention in brackets):

| Source | Extra flags |
|---|---|
| Grades 3-5, same concept line as a planted code at another grade | 36 (39) |
| Grades 3-5, other concepts | 36 (40) |
| Grade 6+, below the planted steps | 10 (2) |
| Grade 6+, other | 6 (9) |

- **The first row is this design's target.** Only part of it is the same problem twice; 14-16 per class share an item
  letter with a planted code, a rough sign of that.
- **The second row is Phase B's target.**

## 2. Goals, non-goals, anti-goals

**Goals:**

- A problem that grade 3-5 reviewers flag at two or more grades on one concept line is reported once, at the highest
  of those grades.
- Fewer extra flags in the first row of the table, measured on the weeks 1-4 slice against the step 3 baseline.

**Non-goals:**

- **Grade 6+ chains stay as they are.** The key plants every unmet step (W.3.A at grades 6, 7, 8 and 9-10 together,
  18 times per class), so a chain is the expected answer, not a duplicate.
- **Same-grade siblings stay separate at every grade.** That is the Nov 17 rule, kept.
- **No reviewer changes in Phase A.** No changes to the answer key or the writer either.
- **Merges across concepts are left alone.** The comma-splice case (5.L.1.B.b reported as 4.L.1.A.i) is Phase B's.

**Anti-goals (a failure even if precision rises):**

- **Distinct planted skills merged together.** Grade 3-5 concept lines hold different skills at different grades
  (3.L.1.A.c complete subject and predicate; 4.L.1.A.i fragments and run-ons). The key plants several grades on one
  line in about half of all keyed lines (L.1.A at grades 3, 4 and 5 together, 18 times per class). Merging those
  loses real faults.
- **A rise in run-to-run spread.**

## 3. Approaches considered (Justin picked C, 2026-11-28)

| | Approach | Trade-off |
|---|---|---|
| A | Seven reviewers by big idea (Language; Writing process W.1; Writing types W.2; Research W.3; Reading .1, .2, .3), each across all grades | Fixes the cause and suits the deep agent. But the Nov 18-19 R3 trial (one grade 3-5 language reviewer) lost grade 5 language recall: 15/33 fell to 9/33 without the lowest-grade rule, 2/33 with it. It is also the largest change. |
| B | Keep the per-grade reviewers; let the arbiter merge one problem across grades | Small, and keeps reviewer recall. But the arbiter already loses 6-7 real faults per class, and B only covers one concept line. |
| **C** | **B now, then A, measuring A against both B and the baseline** | **B is measured within a day, and A gets a fair comparison.** |

**Justin's decisions, 2026-11-28:**

- **Approach:** C.
- **Which code wins:** the highest failed grade.
- **Scope:** grades 3-5 only; grade 6+ chains untouched.

## 4. Phase A design

### 4.1 Clustering

`clusters()` joins growth areas whose cited segments overlap, never putting two codes on one concept line together.
With the new option on, two codes on one concept line may share a cluster when:

- **both** are grade 3-5, and
- they are at **different** grades.

Everything else still conflicts:

- same grade, any band (siblings);
- one code grade 3-5 and the other grade 6+;
- both grade 6+ (the chain).

**A known limit of the greedy join, kept:** a cluster can hold at most one code per grade on a concept line. With
3.L.1.A.e, 4.L.1.A.e and 4.L.1.A.i all on one sentence, 4.L.1.A.i forms its own group (or joins another), because it
conflicts with 4.L.1.A.e. That is acceptable: those two are separate skills.

### 4.2 The arbiter prompt (`arbiter.v2`)

`arbiter.v1` with two added rules:

- **When to merge:** codes at different grades are the same problem only when both standards' texts describe the
  same error. A shared concept is not enough; grade 3-5 concepts hold different skills at different grades.
- **Which code wins:** when the same problem is filed at several grades, its `standard` is the highest grade.

### 4.3 The highest grade is enforced in code

If a reply keeps a lower grade as a problem's `standard` while absorbing a higher grade on the same concept line,
`_cluster_absorptions` swaps them:

- the highest-grade code on that line becomes the problem's standard;
- the old standard is absorbed in its place;
- any other absorbed codes stay absorbed under the new standard.

The reply is still valid, so no retry. Codes on other concept lines in the same problem are unaffected.

**Why in code:** the decision is a rule, not a judgment, and a retry costs a call. The trace records the final
`into`.

### 4.4 Settings

- **New supervisor key:** `arbiter_cross_grade` (bool), optional in `bands.toml` with default `false`, so every other
  profile and old trace keeps today's behaviour.
- **The `supervised` profile:** sets `arbiter_cross_grade = true` and `arbiter_prompt = "arbiter.v2"`. It is a tuning
  change recorded in the profile's comment, like earlier prompt versions.
- **The run flags** (`--no-arbiter` and the rest) don't change.

### 4.5 What doesn't change

- **Root cause:** `_participants` links grade 6+ findings to grade 3-5 roots. A grade 3-5 code absorbed into a higher
  grade 3-5 code is no longer a growth area, so it can't be a root; the surviving one can.
- **Working grade:** grade 3-5 reviewers set none.
- **The teacher view:** the grade 6+ chain display (§10 of the supervisor design) is untouched.
- **Saved data:** an absorbed code is saved as `not_evident`, as today.

## 5. Tests

**`test_supervisor_arbiter.py`:**

- Option on, overlapping segments:
  - `3.L.1.A.e` and `4.L.1.A.e` form one cluster.
  - `4.L.1.A.e` and `4.L.1.A.i` never share one.
  - `8.RL.1.A` and `9-10.RL.1.A` never share one.
  - `5.W.3.A.a` and `6.W.3.A.a` never share one.
- Option off: today's clusters, exactly.
- **Swap:** a reply with problem `3.L.1.A.e` absorbing `4.L.1.A.e` yields `3.L.1.A.e` absorbed into `4.L.1.A.e`.
- **Swap on one line only:** a reply with problem `3.L.1.A.e` absorbing `4.L.1.A.e` and `3.L.1.B.b` yields
  `4.L.1.A.e` as the problem, absorbing `3.L.1.A.e` and `3.L.1.B.b`.

**`tuning` tests:**

- `arbiter_cross_grade` is optional and defaults to false.
- A non-bool value is rejected.
- `supervised` loads with it set to true.

**Prompt test:** `arbiter.v2` has the same `$segments` and `$clusters` placeholders as v1.

## 6. Measuring it

- **The run:** the weeks 1-4 slice, 6 students, both classes, supervised profile, Claude Haiku 5.5, the 343 standards
  in the port-5432 Postgres. Compared with the step 3 baseline (`evalv2-20261128T160307` and `evalv2-20261128T163158`).
- **Read the arbiter's own effect inside each run.** The by-stage table shows it from the critic stage to the arbiter
  stage, within one run. That is less noisy than comparing two runs, whose final precision varied by about 0.1 on the
  Nov 23-24 Haiku runs.
- **What to report:**
  - precision and recall, overall and by stage;
  - extra flags in the first row of §1's table;
  - real faults lost at the arbiter (`stage_planted_lost`);
  - absorptions, split into cross-grade and other.
- **Accept Phase A when:**
  - the arbiter stage's precision gain is larger than the baseline's (control +0.08, intervention +0.04);
  - real faults lost at the arbiter stay within 2 per class of the baseline (7 and 6).
- **Spot-check:** `spot-check --removed` on 15 absorptions, so Justin can confirm they were the same problem.

**My calls, for Justin to check:**

- **The acceptance bar.** Is "within 2 lost faults" the right tolerance?
- **One run per class,** not `--repeat 2`. The by-stage comparison is within a run, so a second run mostly measures
  noise we already know about. A repeat costs about $1.40 more.

**Result (2026-11-28).** The numbers are in the data-rework plan, step 3b.

- **The precision bar is met:** the arbiter's gain was +0.13 control and +0.08 intervention, against +0.08 and +0.04.
- **The lost-fault bar is missed by one in control:** 10 lost against 7, where the bar was 9. Intervention lost 6,
  even with the baseline.
- **12 of the 58 cross-grade absorptions removed a planted code.** That is the anti-goal: two keyed grades on one line
  that were separate skills.
- **Run-to-run noise:** reviewer-stage recall fell from 0.36 to 0.29 in both classes with no reviewer change, so final
  recall doesn't isolate Phase A.

## 7. Phase B (designed after Phase A is measured)

Seven reviewers by big idea, each across grade 3 to the course grade. Its design must answer:

- **R3's lesson:** a long grade 3-5 language list lost recall. Options include keeping per-grade calls inside one
  reviewer, or splitting Language into conventions (L.1) and vocabulary (L.2).
- **Two review styles:** the grade 3-5 per-standard prompts and the grade 6+ progression search sit in one big idea.
  For example, Reading .1 covers R.1 at grades 3-5 and RL.1/RI.1 at grade 6+.
- **The planner:** it skips grade 3-5 writing and reading reviewers by band.
- **Cost against today's roughly $0.71 per class.**
- **The deep agent:** whether the grouping carries over to it.

It is measured against both Phase A and the step 3 baseline on the same slice and model.

## 8. Left to the builder

- **Names:** the option, its validation message, and the helper that decides "same grade 3-5 line at different grades".
- **Where the swap lives:** inside `_cluster_absorptions` or a small function it calls.
- **The prompt's wording,** within §4.2's two rules. Keep the reply schema unchanged.
- **The report:** whether to split absorptions into cross-grade and other in the report itself, or count them from
  the trace for this one measurement.
