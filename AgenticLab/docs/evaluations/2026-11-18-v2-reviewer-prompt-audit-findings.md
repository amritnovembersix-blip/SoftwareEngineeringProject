# V2 prompt audit: findings

Audit of the prompts in the v2 graph, one step at a time (reviewer, planner, critic, arbiter, root cause).
Findings are appended after review. Evidence run: control, weeks 1-3, 6 students, `supervised`
(`evalv2-20261117T231339`, flags `flags-20261117T220340`) against the baseline flags `flags-20261112T122056`.

## Reviewer

### R1. A grade 6+ search verdict spreads to every code in the step

- **Problem:** current progression method `progression.v4` asks if the work meets *every* line of a group, and `StepJudgment` has one
  verdict per group. `_search_close` (`bands.py:424`) marks every code in the step a growth area with the same
  evidence, and the search repeats down the grades. One comma slip in W.3.A.c gives up to 16 flags (7 of 36
  submissions got exactly 16). W.3.A at grades 6-10 is 94 of the 164 final false positives.
- **Why later steps can't fix it:** the arbiter's sibling rule (`_conflict`, `supervisor.py:260`) never clusters
  two codes on one concept line, and every code carries copied evidence, so no step can tell which line failed.
- **Fix:** `progression.v5` asks which lines fall short; add that field to `StepJudgment`; `_search_close` writes
  growth areas only on the named codes. Whether the search keeps going down when only one line failed is a separate
  decision (cross-grade chain: 94 chain flags; exact precision without them is 0.62).

### R2. The reviewer judges standards without their full meaning

- **Problem:** the grade 6+ search shows `sub_expectation or description` (`bands.py:357`), so the 29 rows with a
  sub-expectation (all of W.3.A) lose the MLS Description; neither mode shows the concept. Showing them as-is would
  put process framing ("Review, revise, and edit") on assignments that can't show it, against the `not_evident` rule.
- **Fix theory:** scope concepts by assignment type. Paragraphs get no "Revise and Edit" at the course grade or
  below (W.3.A at 6+, W.1.C at 3-5); conventions come from grade 3-5 L, which the MLS treats as mastered by grade 6.
  Then show the concept and MLS Description. For essays, state that the submission is the final revised version.
- **Same code, different concept:** W concept codes change meaning at grade 6 (W.3.A is Research Process at 3-5,
  Revise and Edit at 6+; also W.1.A, W.2.A). Anything that links grades by code (`conditions.toml`, `concept_line`
  in the arbiter and root cause, eval chain flags and families) joins unrelated skills. Likely its own finding.
- **Data concern:** if the 2.00 key plants W.3.A.c on paragraph assignments, scoping makes those plants unfindable;
  the key would need the matching grade 3-5 L code instead.

### R3. Per-grade language reviewers file one error under different grades' codes

- **Problem:** `graded` and `supervised` run 3-, 4- and 5-language as separate calls; none sees the others' codes,
  so one error lands on each grade's nearest code (e.g. 3.L.1.A.c, 4.L.1.A.i) while the planted one (5.L.1.A.e)
  is missed 8 times. 5-language exact recall stays near 0.5; 3- and 4-language concept recall is 1.00.
- **Why later steps can't fix it:** the arbiter never clusters one concept line at two grades (`_conflict`), and
  it and the critic only remove flags, never relabel or add one. The arbiter absorbed 1 language flag in the run.
- **Decide first:** when one error fails standards at several grades, which code should it get (lowest grade for
  root cause, or best fit)? The key plants one; the mechanism follows from this rule.
- **Options:** (a) one 3-5 language call that picks the best code (the `full` profile's `3-5-language`); (b) run
  the grades in order with earlier flags in a `$prior` prompt slot (order bias, slower); (c) keep them parallel and
  add a reconcile step for one concept line across grades 3-5 that can relabel; (d) count same-skill sibling codes
  as a match when scoring (changes only the measurement).

### R4. "Absence is not evidence" can hide a skill the work avoids (low priority)

- **Problem:** the rule makes a production standard (variety of sentences, transitions) `not_evident` when the work
  never uses it. No measured cost: the key plants 5.L.1.A.e as botched sentences (`sentence_boundaries` family), so
  its 8 misses are R3, not this rule.
- **Fix theory:** keep "absence alone is not evidence", but name two growth cases: *misapplied* (attempted and
  wrong; cite it) and *avoided throughout* (the standard asks for it, the work is long enough, missing in most
  segments; cite at least two). Safer: tag production standards in data and apply the second case only to them.

### R5. Conditions don't match their concepts and invite a search for problems

- **Problem:** in `conditions.toml`, L.1.B (punctuation, capitalization, spelling) gets grammar conditions
  ("irregular forms, mixed verb tenses"); L.1.A's push toward agreement and pronouns (agreement family precision
  0.33). W.2.A and W.3.A conditions also reach grade 3-5 concepts with the same code (see R2). The heading "does the
  skill hold up when these arise?" contradicts the callout's "do not search for problems".
- **Fix theory:** rewrite each entry against its concept's lines, key them so they can't cross the grade 6 code
  change, and reword the heading as context ("where this skill is often tested"), not a task.

### R6. `per_standard` never defines the support levels

- **Problem:** `progression` defines approaching, developing and beginning; `per_standard` doesn't. Exact
  support-level agreement is about 40%, and "beginning" was never right.
- **Fix theory:** give `per_standard` the same definitions, anchored to the evidence (one slip vs. a repeated
  pattern vs. the skill mostly absent or wrong).

### R7. One concept code means different skills below and above grade 6

- **Problem:** W concept codes change meaning at grade 6 (from the standards file's Concept Description):

  | Code | Grades 3-5 | Grades 6+ |
  |---|---|---|
  | W.1.A | Prewriting | Research |
  | W.2.A | Opinion/Argumentative | Development |
  | W.3.A | Research Process | Revise and Edit |

  Anything that links grades by `strand.bigIdea.concept` treats each pair as one skill: `concept_line` (arbiter
  clustering, root-cause chains), the `conditions.toml` keys, and the evaluation's chain flags and families.
- **Effect:** root cause can chain grade 5 Research Process under grade 9-10 Revise and Edit; the arbiter's cluster
  rule and the chain-flag counts mix unrelated skills.
- **Fix theory:** derive concept identity from the standards data (the code plus its Concept Description), not
  from the code alone.

## Decisions (2026-11-18)

- **R1:** fix it first (design: `docs/superpowers/specs/2026-11-18-reviewer-fixes-design.md`).
  - At a failed step the reviewer names the lines that fall short.
  - Unnamed lines at that step meet.
  - The search continues down the grades as today.
- **R2:** its own phase, after R1 and R7.
  - Scope concepts by assignment type, then show the concept and MLS Description.
  - The 2.00 key plants 6+ W.3.A on every written assignment in weeks 1-3 (a02, a04 and a06 are paragraphs; a03
    is a short answer; 28 instances each), so the key is regenerated with the matching grade 3-5 L codes.
  - Accepted: this breaks comparison with every earlier run. The phase re-baselines on the new key.
- **R3:** an error that falls short at several grades is filed once, under the **lowest** grade's code (what root
  cause needs). Option (a): one 3-5 language reviewer. Option (d), scoring siblings as matches, is not taken; it
  would hide the change.
- **R4:** deferred. No measured cost.
- **R5, R6:** batched with R1 and R3 into one measured change.
- **R7:** its own finding and phase, before R2.
- **Profile:** the fixes go into `supervised` (new prompt versions), not a new profile.
- **Measuring:** batched, with `--repeat 2`. Success bars are in the design.
