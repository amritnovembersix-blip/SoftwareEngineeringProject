# Reviewer fixes from the prompt audit: design

Status: Phase 1 done, 2026-11-20: R1, R5 and R6 kept; R3 tried and undone (run E accepted). Evaluated in
`docs/evaluations/2026-11-18-reviewer-fixes-phase1-2.00-control-wk3.md` (precision and recall bars missed; see that
note). Phase 2 done, 2026-11-22: root cause reads band-keyed conditions; R7 moved into Phase 3. Drafted 2026-11-18. Source: `docs/evaluations/2026-11-18-v2-reviewer-prompt-audit-findings.md`
(findings R1-R7 and their Decisions section). Branch: a new one off `feat/review-supervisor` (PR #20) or off `main`
once #20 merges.

## Phases

| Phase | Findings | Measured against |
|---|---|---|
| 1 | R1, R3, R5, R6, batched | The current 2.00 key; the 2026-11-17 runs are comparable |
| 2 | Root cause reads band-keyed conditions (R7 folded into Phase 3) | Unit tests |
| 3 | R2 and R7 (a cross-grade concept map), with a regenerated key | A new baseline on the new key; nothing earlier is comparable |
| 4 (stretch) | Reviewer prompts tailored to each grade level instead of one shared `per_standard` prompt, to raise P/R if time allows | The Phase 3 baseline |

This document designs Phase 1 in full. Phases 2 and 3 are outlined and get their own designs.

All changes go into the `supervised` profile as new prompt and config versions. `graded`, `full` and `lean` keep
their prompts, conditions and tuning hashes (the graded hash `adc1e31b...` stays pinned).

## Phase 1

### R1. A failed grade 6+ step flags only the lines that fall short

Today a progression step is judged as a whole: `StepJudgment` has one verdict per group, and `_search_close`
(`bands.py:410`) writes that verdict and the same evidence onto every code in the step. One slip in W.3.A.c flags
W.3.A.a-d at every grade from 9-10 down to 6: up to 16 flags.

- **Schema:** `StepJudgment` gains `short_of: list[str] = []`, the codes at this step that fall short. Required
  (non-empty) when the verdict is `growth_area`; ignored otherwise.
- **Prompt:** `progression.v5` (from v4): "If the work falls short at this step, list in `short_of` only the lines it
  falls short of; a line the work meets is not listed."
- **Verdicts at a failed step:** the codes in `short_of` become growth areas with that round's evidence. The other
  codes at the step **meet** (no segments, no strength).
- **Search:** unchanged. A step with any line short counts as not met, so the search goes on to the next lower step
  and asks about the whole step again. The working grade is still the first step met in full.
- **Bad replies** (checked in code, each recorded in the run's drops):
  - a code in `short_of` that isn't at this step is ignored (`unknown_line:<code>`);
  - a growth verdict with no valid `short_of` falls back to today's behavior, every code at the step
    (`no_short_of:<group>`), so a bad reply never loses recall.
- **Effect expected:** one slip in W.3.A.c gives at most 4 flags (W.3.A.c at grades 6, 7, 8 and 9-10: the progression
  chain), not 16.

### R3. One grade 3-5 language reviewer, lowest grade first

- **Reviewers:** in `supervised`, `3-language`, `4-language` and `5-language` are replaced by one `3-5-language`
  reviewer (grades `[3, 5]`, strand `L`, `per_standard`). The `full` profile already runs this shape. Writing and
  reading at grades 3-5 stay per grade (the planner skips writing, never language).
- **Prompt:** `per_standard.v4` (from v3) adds: "When one error falls short of standards at several grades, report it
  once, under the lowest grade whose standard describes it. Root cause traces a problem to its lowest grade."
- **Risk:** where the key plants a higher grade's code for an error that a lower grade's standard also describes,
  exact recall drops while concept recall holds. The Phase 1 report counts these cases (a growth area one grade below
  a planted code on the same concept line). Phase 3's key regeneration applies the same rule.

### R5. Conditions match their concepts and are context, not a task

- **File:** `conditions.v2.toml`, chosen per profile: a new optional `conditions = "conditions.v2"` in the profile
  (default `conditions.toml`, so the other profiles and their hashes don't change).
- **Keys** may name a grade band, so an entry can't cross the grade 6 change in meaning (R7): `"3-5:W.3.A"`, `"6+:W.3.A"`,
  or a plain `"L.1.A"` for every grade. Lookup tries the band key, then the plain key.
- **Entries** are rewritten against each concept's own lines. L.1.B gets punctuation, capitalization and spelling
  conditions (no grammar); L.1.A stops leaning on agreement and pronouns.
- **Heading** in both prompts: "Where this skill is often tested (context, not a checklist):", replacing "Conditions
  worth probing (does the skill hold up when these arise?)".

### R6. `per_standard` defines the support levels

`per_standard.v4` gets the same three levels as `progression`, anchored to the evidence:

- **approaching:** one slip, or the skill is mostly right;
- **developing:** a repeated pattern;
- **beginning:** the skill is mostly absent or wrong where the work needs it.

`progression.v5` uses the same anchors, so both modes mean the same thing by a level.

### What is not changed

The planner, critic and arbiter (including the sibling rule) are unchanged, so the run measures the reviewers. R4 is
deferred.

## Measuring Phase 1

- **Run:** control, weeks 1-3, 6 students, `--profile supervised --repeat 2`, scored by stage against the
  2026-11-12 flag log; the same slice as the 2026-11-17 runs.
- **References:** the 2026-11-17 first run (`evalv2-20261117T184652`, concept P/R 0.70/0.74) and the rerun with the
  sibling rule (`evalv2-20261117T231339`, 0.59/0.73), which is the code Phase 1 starts from.

### Success bars

Several bars, because each fix targets something different. Concept-level scores are the mean of the two repeats.

| Bar | Target | Checks |
|---|---|---|
| Spread | No submission has more than 4 growth areas from one grade 6+ group | R1 |
| Concept precision | ≥ 0.70 | Overall |
| Concept recall | ≥ 0.80 (halfway from 0.73 back to the baseline's 0.85) | Overall |
| Agreement | ≥ 90% over the two repeats | Stability |
| Repeat spread | Report the concept P/R gap between the repeats | Tells us how much a difference must be to count |

Reported, not gated: exact P/R; support-level agreement (from about 40%); language exact recall at each grade;
tokens per review against the 2026-11-17 run; and the grade offsets below.

### Grade offsets of chain flags (new metric)

A chain flag is an unplanted growth area on the concept line of a planted code, at another grade. The report now
says which way and how far:

- **Direction and distance:** each chain flag is measured against the nearest planted code on its concept line,
  in grade steps (3, 4, 5, 6, 7, 8, 9-10, 11-12; ties count as below). Reported as `below 1`, `below 2`,
  `below 3+`, `above 1`, `above 2`, `above 3+`.
- **Below, by strand:** the `below` count split by strand (L, W, RL, RI, R). Language below the planted grade is the
  R3 risk; writing below it is the grade 6+ search reaching down the chain.
- Until Phase 2 (R7), a W.1.A, W.2.A or W.3.A chain flag across grade 6 may join two different skills; the report
  notes this.

## Phase 2: root cause reads band-keyed conditions (R7 folded into Phase 3)

Decided with Justin, 2026-11-22. Short design: a small change.

**Why R7 moves.** Checking R7 against the code and the Phase 1 runs:
- Only W.1.A, W.2.A and W.3.A change meaning, all at grade 6 (every other concept keeps its Concept Description).
- No chain flag crosses grade 6 in run E or the 2026-11-17 rerun: the planner skips every grade 3-5 writing reviewer
  on this slice, so there is no grade 3-5 W flag to link wrongly. Rescoring the flag logs would show no change.
- Root cause doesn't link by code; the model reads each standard's text, so the finding's "Research Process chained
  under Revise and Edit" is unlikely in practice.
- The matches that matter sit under different codes: 3-5 W.1.C (Revise/Edit) is 6+ W.3.A (Revise and Edit), and 3-5
  W.3.A (Research Process) is 6+ W.1.A (Research). Phase 3 needs exactly this cross-grade concept map to regenerate
  the key, so R7 becomes part of Phase 3: one map of matching concepts across grade 6, used by the key generator, the
  arbiter's line rule and the evaluation's chain flags.

**What Phase 2 fixes instead.** Root cause looks up conditions by the plain key only (`root_cause.py`: the listing
uses `self._conditions[g]`, and a reply's `condition` is checked against `self._conditions.get(group_of(code))`). So
with `conditions.v3` it never shows or accepts the `3-5:` and `6+:` entries Phase 1 added (W.2.A and W.3.A), and a
condition picked from them would be dropped as `unknown_condition`.

- **One lookup.** A helper in `scope.py`, `conditions_for(conditions, code) -> list[str]`, tries the band key for the
  code's own grade (`6+:` for grade 6 and up, else `3-5:`), then the plain key. `bands.py` and `root_cause.py` both
  use it, so the reviewers and root cause can't drift apart.
- **Root cause listing.** One line per (band, group) that has conditions, labelled with the key that matched, e.g.
  `- 6+:W.3.A: ...` and `- L.1.B: ...`, because root cause sees grade 3-5 and grade 6+ codes in the same call.
- **Root cause check.** A reply's `condition` is valid when it is in `conditions_for(conditions, code)` for that
  detail's code.
- **No change for other profiles.** `conditions.toml` has plain keys only, so `graded`, `full` and `lean` render the
  same prompt text as before; the graded hash stays pinned.
- **Measured** by unit tests (band key shown and accepted, plain key still works, a band key for the other band is
  neither shown nor accepted). No review run; the next supervised run reports `unknown_condition` drops as usual.

**Approaches considered.** (a) This fix plus folding R7 into Phase 3, chosen. (b) R7 as designed (`concept_id` from
code plus description): correct but unmeasurable on today's data, and Phase 3 would redo it as a map. (c) Skip Phase 2
entirely: leaves the conditions bug in the profile we're tuning.

## Phase 3 outline: R2

- Scope concepts by assignment type (paragraph, short answer, essay). Paragraphs and short answers get no "Revise and
  Edit" at the course grade or below (W.3.A at 6+, W.1.C at 3-5); their conventions come from grade 3-5 L.
- Show the concept and the MLS Description. For essays, state that the submission is the final revised version.
- Regenerate the 2.00 key to match (the grade 3-5 L codes in place of 6+ W.3.A, and R3's lowest-grade rule), then
  re-baseline. Nothing earlier is comparable after this phase.

## Decided

- R1: a met line at a failed step carries no evidence (Justin, 2026-11-18).
- Phase 1 result is run E: per-grade 3-5 language reviewers (R3 undone), `per_standard.v5`, `progression.v5`,
  `conditions.v3` (Justin, 2026-11-20).

## Open questions

1. R3: does the key generator already file errors at the lowest grade? If not, the R3 risk count tells us how much
   exact recall Phase 1 loses before Phase 3 fixes the key.
