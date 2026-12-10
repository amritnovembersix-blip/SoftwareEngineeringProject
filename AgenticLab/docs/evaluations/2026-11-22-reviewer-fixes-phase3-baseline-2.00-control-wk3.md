<!-- Runs 2026-11-22: evaluate --course 2.00-control --through-week 3 --students 6 --profile supervised, by stage against flags-20261119T204306.jsonl (run E, rescored on the phase 3 key) (A: evalv2-20261122T205340, B: evalv2-20261122T213916), plus week 1 --repeat 2 for agreement (C: evalv2-20261122T220058). Model gemini-3-flash-preview. Codes and counts only. -->

# Reviewer fixes, Phase 3: new baseline on 2.00-control, weeks 1-3

Design: `docs/superpowers/specs/2026-11-22-reviewer-fixes-phase3-design.md`. Phase 3 changes three things, and this
run measures them together:

- **R2:** `supervised` drops Revise and Edit (`6+:W.3.A`, `3-5:W.1.C`) on paragraphs and short answers
  (`exclude_by_type`).
- **Prompts:** reviewers move to `per_standard.v6` and `progression.v6` (the full standard text, plus the submission
  type).
- **R7 and the key:** the answer key is rebuilt to match. Weeks 1-3 lose 352 grade 6+ W.3.A plants and gain 66
  "any of" slots. Scoring uses skill families for chain flags.

It is also the first `supervised` run that actually used its conditions file (see the correction below). The phase
3 key moves the goalposts, so **the comparison is run E's flag log rescored on the new key**, not run E's own
headline.

## Headline

| | Run E rescored (baseline) | A | B | A/B mean | Spread |
|---|---|---|---|---|---|
| Concept P/R (final, written work) | 0.37/0.57 | 0.57/0.58 | 0.61/0.56 | **0.59/0.57** | 0.04/0.02 |
| Exact P/R (final, written work) | 0.23/0.38 | 0.40/0.40 | 0.42/0.39 | 0.41/0.395 | 0.02/0.01 |
| Concept P/R (overall, with multiple choice) | - | 0.59/0.57 | 0.63/0.54 | 0.61/0.555 | 0.04/0.03 |
| Concept P/R (reviewers stage) | - | 0.39/0.65 | 0.42/0.62 | 0.405/0.635 | |
| Agreement (C, week 1, two runs) | | | | **97%** (2073/2136) | |

- **Precision is much better at the same recall.** Concept precision rose from 0.37 to 0.59 against run E on the same
  key, and recall held at 0.57. The overall row, which includes multiple choice, is 0.61/0.555.
- **W.3.A flags are gone:** 0 in A and B, against 81 in run E. These flags were the main source of the baseline's
  132 false positives.
- **Agreement held** at 97% (Phase 1: 96%).
- **Neither Phase 1 bar is met** (concept precision ≥ 0.70, recall ≥ 0.80). Recall is still lost after the reviewers.
  The critic and arbiter removed 13 planted codes in A and 8 in B. The arbiter takes concept recall from 0.65 to 0.58.

## Slots: hit 0 of 12

The 12 scored slots are all grade 5 language or vocabulary: `mechanics` (5.L.1.B.g/h), `agreement` (5.L.1.A.c/d) and
`vocabulary` (5.R.1.B.b/d, 5.W.2.A.c). I checked the zero by hand against the flag log, and it is real, not a
scoring bug:

- The reviewers flag a **sibling code in the same concept**, not the slot's codes. They flag 5.L.1.B.f where the slot
  is g/h, and 5.L.1.A.e where it is c/d. Concept scoring credits these flags, but exact scoring and the slot count
  do not.
- On one submission the reviewers did flag 5.L.1.B.g and h, and the critic or arbiter removed both.
- The one final flag that landed in a slot (5.R.1.B.b on `a03`/`88f09041`) is on a submission that failed the
  fidelity check. That submission is excluded from every number.

This is the grade 5 language weakness from Phase 1, seen through the slots. `5-language` has concept P/R of
0.86/0.86, but exact recall is only 11/38 in A and 13/38 in B.

## Reported, not gated

| | A | B |
|---|---|---|
| Grade 3 / 4 / 5 language, exact recall | 9/12, 8/10, 11/38 | 9/12, 7/10, 13/38 |
| Grade 6+ groups with more than 4 unplanted flags (largest) | 3 (7) | 0 (3) |
| Chain flags | 22 | 20 |
| Chain offsets | below 1: 11, below 2: 9, below 3+: 2 | below 1: 10, below 2: 7, below 3+: 3 |
| Below a planted code, by strand | L 13, R 1, RL 8 | L 13, R 1, RL 6 |
| Exact precision without chain flags | 0.53 | 0.55 |
| Support-level agreement (exact matches) | 30% (14/46) | 40% (18/45) |
| L.1.B.f flags (never planted) | 7 | 6 |
| Tokens per review (in + out) | 36.2k | 34.4k |
| Calls per review | 7.0 | 7.1 |

- **Chain offsets are all below the planted code.** None is above (run E had 14 above, on the old key). Most likely
  those flags were W.3.A, which is no longer planted on these types (not checked).
- **Run E cost 45.2k tokens per review; Phase 3 costs about 35k.** The excluded W.3.A standards are never sent, and
  `6+-writing` has less to judge.
- **L.1.B.f is unchanged** (run E: 7 on the same submissions). `conditions.v3` really was in use this time (see
  below), so the cause is the reviewer, not the "titles of works" condition. This confirms run D's reading.
- **Support levels still skew to `developing`.** 25 and 22 planted `approaching` codes came back `developing`.

## Correction: the conditions file never reached Phases 1 and 2

Task 1 found that `effective_profile` rebuilt the `Profile` and dropped its `conditions` field. Every `supervised`
run since 2026-10-29 used the default `conditions.toml`, never `conditions.v2` or `conditions.v3`. Phase 3 fixes this
(`test_effective_profile_keeps_conditions_and_exclusions`). As a result:

- **Phase 1:** R5 (`conditions.v2`) and the "drop titles of works" step (`conditions.v3`) were never measured. Runs A
  to E measured R1, R3 and R6 only. The Phase 1 note carries a correction.
- **Phase 2:** the root-cause fix (band-keyed conditions) is right and tested. Before Phase 3 it was never exercised
  in a real run, because the profile's file did not reach the graph.
- **These runs** are the first with `conditions.v3`. Its effect is mixed into the Phase 3 numbers above.

## Next

1. **Recall after the reviewers.** The critic and arbiter remove 8 to 13 planted codes. Look at the arbiter's sibling
   rule first (as after run E).
2. **Grade 5 language siblings.** The reviewers pick a neighbouring code (L.1.B.f for g/h, L.1.A.e for c/d). A
   Phase 4 per-grade prompt could spell out these distinctions. L.1.B.f is the clearest case.
