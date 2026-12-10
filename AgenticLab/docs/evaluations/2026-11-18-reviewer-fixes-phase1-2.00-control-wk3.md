<!-- Runs 2026-11-19: evaluate --course 2.00-control --through-week 3 --students 6 --profile supervised, by stage against flags-20261112T122056.jsonl (A: evalv2-20261119T153227, B: evalv2-20261119T162656), plus week 1 --repeat 2 for agreement (C: evalv2-20261119T165938). Model gemini-3-flash-preview. Codes and counts only. -->

# Reviewer fixes, Phase 1: evaluation on 2.00-control, weeks 1-3

Design: `docs/superpowers/specs/2026-11-18-reviewer-fixes-design.md`. Phase 1 batched R1 (`short_of` at grade 6+
steps, `progression.v5`), R3 (one grade 3-5 language reviewer, lowest grade first, `per_standard.v4`), R5
(`conditions.v2`) and R6 (support-level anchors) in the `supervised` profile. The planner, critic and arbiter are
unchanged. The reference is the 2026-11-17 rerun with the sibling rule (`evalv2-20261117T231339`), the code Phase 1
started from.

`evaluate --repeat` scores only the first run, so the mean and the repeat spread come from two independent by-stage
runs (A and B) and agreement from a week 1 `--repeat 2` run (C), as on 2026-11-17.

## Success bars

| Bar | Target | Result | Met |
|---|---|---|---|
| Spread | No grade 6+ group with more than 4 growth areas on one submission | Groups over 4: 10 and 11 (was 15). Unplanted flags over 4 in a group: 2 and 2 (was 11); largest 8 (was 16) | No, much better |
| Concept precision | ≥ 0.70 | 0.665 (A 0.65, B 0.68; was 0.60) | No |
| Concept recall | ≥ 0.80 | 0.58 (A 0.58, B 0.58; was 0.71) | No, worse |
| Agreement | ≥ 90% | 96% (C) | Yes |
| Repeat spread | Report | Concept P 0.03, concept R 0.00 | - |

The spread bar counts every flag in a group, but a group can be fully planted (one submission had 16 W.3.A codes
planted), so the unplanted count is the fairer reading of R1. Use it in later phases.

## Reported, not gated

| | Nov 17 rerun | A | B |
|---|---|---|---|
| Exact P/R | 0.41/0.66 | 0.55/0.43 | 0.57/0.42 |
| Support-level agreement (exact matches) | 40% (46/115) | 50% (38/76) | 42% (31/73) |
| Grade 3 language, exact recall | 9/12 | 6/12 | 7/12 |
| Grade 4 language, exact recall | 11/16 | 5/16 | 5/16 |
| Grade 5 language, exact recall | 19/44 | 2/44 | 2/44 |
| Chain flags | 94 | 27 | 25 |
| Tokens per review (in + out) | 46.4k | 42.0k | 40.6k |
| Calls per review | 8.8 | 7.1 | 7.3 |

Chain offsets: A below 1: 20, below 2: 4, above 1: 3; B below 1: 20, below 2: 2, below 3+: 1, above 1: 2. Below by
strand (A): L 14, RL 5, W 5.

No reviewer reported `beginning` in A or B; the 9 planted `beginning` codes all came back `developing`.

## By stage (run A; B within 0.03)

| Stage | Exact P/R | Concept P/R | Planted lost |
|---|---|---|---|
| Baseline (2026-11-12 flag log) | 0.30/0.78 | 0.37/0.85 | |
| Reviewers | 0.45/0.50 | 0.52/0.70 | |
| Critic | 0.47/0.49 | 0.54/0.69 | 2 |
| Arbiter | 0.54/0.43 | 0.64/0.59 | 9 |

Nov 17 rerun for comparison: reviewers 0.38/0.75, 0.52/0.81; arbiter 0.40/0.67, 0.59/0.73.

## What happened

**R1 worked.** 6+-writing went from exact P/R 0.42/0.93 to 0.70/0.69 (concept 0.71/0.94 to 0.79/0.91). Chain flags
fell from 94 to about 26. The exact recall it lost is mostly W.3.A codes the key plants across a whole step; the
concept recall held. The bad-reply fallbacks fired rarely in writing (`no_short_of` 1, `unknown_line` 2) but often in
6+-reading (`no_short_of` 7, `unknown_line` 10): the reading prompt's steps need a look.

**R3 cost almost all of the recall.** Grade 5 language exact recall fell from 19/44 to 2/44. The new reviewer files
the key's grade 5 errors under lower-grade standards from another concept, so neither exact nor concept scoring
counts them, and the chain metric (same concept line only) misses them too:

| Planted and missed (run A, count) | Reported instead, same submission |
|---|---|
| 5.L.1.A.e (a variety of complex sentences), 12 | 4.L.1.A.i (fragments and run-ons), 3.L.1.A.c (complete subject and predicate) |
| 5.L.1.B.b (comma before a conjunction in a compound sentence), 8 | 4.L.1.A.i, 3.L.1.A.c, 3.L.1.B.b |
| 5.L.1.B.c (comma after an introductory clause), 6 | 4.L.1.A.i, 5.L.1.B.f |

A comma splice is a run-on, so 4.L.1.A.i is a fair lowest-grade reading of what the key calls 5.L.1.B.b. This is the
design's open question 1 answered: the key generator does not file errors at the lowest grade, and the R3 rule
disagrees with it across concepts, not just down one concept line.

**R5 added a false flag.** L.1.B.f (underlining titles) was flagged 6 times in run A (5 at grade 5) and never planted. "Titles of works" is
in `conditions.v2`'s L.1.B entry, and the reviewer seems to read it as something to check despite the new heading.

**R6:** support-level agreement moved from 40% to 46% (mean), with `developing` now the default answer.

## What to change next

1. **Separate R3's two parts.** Run the one `3-5-language` reviewer without the lowest-grade sentence, to see whether
   the recall loss is the rule or the merged reviewer. If it's the rule, keep it out until Phase 3 regenerates the
   key under the same rule; then the key and the reviewer agree.
2. **Widen the chain metric** to count a growth area at a lower grade on the same strand as a planted code (not only
   the same concept line), so the R3 effect shows in the report.
3. **Drop "titles of works"** from `conditions.v2`'s L.1.B entry, or check whether any submission in the slice names
   a title.
4. **Score the spread bar on unplanted flags** in the evaluation itself.
5. **Look at 6+-reading's `short_of` replies** (17 drops in run A).

## Follow-up run D: without the lowest-grade rule (2026-11-19)

`per_standard.v5` (v4 without the lowest-grade sentence) and `conditions.v3` (v2 without "titles of works"), one
by-stage pass on the same slice (`evalv2-20261119T180948`). Six reviews failed with a `ClientError` from the model
API, so 30 were reviewed and 26 scored.

| | Nov 17 rerun | A | B | D |
|---|---|---|---|---|
| Concept P/R (final) | 0.59/0.73 | 0.65/0.58 | 0.68/0.58 | 0.67/0.56 |
| Exact P/R (final) | 0.40/0.67 | 0.55/0.43 | 0.57/0.42 | 0.57/0.43 |
| Concept P/R (reviewers stage) | 0.52/0.81 | 0.52/0.70 | 0.50/0.69 | 0.54/0.67 |
| 3-5 language, concept recall | 1.00, 1.00, 0.71 (grades 3, 4, 5) | 0.47 | 0.53 | 0.55 |

Language exact recall on the same 30 submissions, from the flag logs:

| Grade | Nov 17 rerun | A | B | D |
|---|---|---|---|---|
| 3 | 6/9 | 3/9 | 4/9 | 4/9 |
| 4 | 8/12 | 4/12 | 4/12 | 7/12 |
| 5 | 15/33 | 2/33 | 2/33 | 9/33 |

- **The rule caused about half the grade 5 loss** (2 → 9 of 33 without it). The merged reviewer accounts for the rest
  (9 against 15 with three per-grade reviewers), and overall concept recall did not move (0.56 against 0.58).
- **The title flags weren't the condition.** D still flagged L.1.B.f 6 times with "titles of works" gone. The reasons
  are about story titles that aren't underlined; short-story titles take quotation marks, so these are reviewer
  errors on the standard's own wording, not a condition leaking in.
- Spread held: 1 grade 6+ group with more than 4 unplanted flags (largest 8).

Next: return to the three per-grade language reviewers on `per_standard.v5`, which undoes R3 and keeps R1, R5 and R6.

## Run E: per-grade language reviewers, without R3 (2026-11-19)

`supervised` back on `graded`'s reviewer layout (one language reviewer per grade 3, 4 and 5), keeping
`per_standard.v5`, `progression.v5` and `conditions.v3`: R1, R5 and R6 without R3 (`evalv2-20261119T214835`). The
first attempt failed when the API's prepaid credits ran out (24 `ClientError`s, no model calls); the rerun had no
errors.

| | Nov 17 rerun | A/B mean | E |
|---|---|---|---|
| Concept P/R (final) | 0.59/0.73 | 0.665/0.58 | **0.67/0.72** |
| Exact P/R (final) | 0.40/0.67 | 0.56/0.425 | 0.53/0.54 |
| Concept P/R (reviewers stage) | 0.52/0.81 | 0.51/0.70 | 0.52/0.81 |
| Language exact recall, grades 3/4/5 | 9/12, 11/16, 19/44 | 6.5/12, 5/16, 2/44 | 7/12, 10/16, 15/44 |
| Groups with more than 4 unplanted flags (largest) | 11 (16) | 2 (8) | 5 (7) |
| Chain flags | 94 | 26 | 41 |
| Support-level agreement | 40% | 46% | 45% (42/94) |
| Tokens per review | 46.4k | 41.3k | 45.2k |

By stage: reviewers 0.42/0.62 exact, 0.52/0.81 concept; critic 0.44/0.58, 0.55/0.80 (lost 6); arbiter 0.52/0.54,
0.66/0.74 (lost 7). Chain offsets: below 1: 24, below 2: 3, above 1: 12, above 2: 2.

- **Against the code Phase 1 started from**, R1, R5 and R6 raise concept precision by 0.08 at the same concept
  recall, with fewer flags and about the same tokens. Neither bar is met (0.67 against 0.70; 0.72 against 0.80).
- **Recall is lost after the reviewers.** The reviewers stage is back to 0.81, and the critic and arbiter take it to
  0.74 (13 planted codes removed). The arbiter's sibling rule is the next place to look, not the reviewers.
- **Grade 5 language stays the weak spot** (15/44 exact, 0.25 for `5-language`), as it was before Phase 1. Run A showed
  many grade 5 errors filed under other concepts (not checked for E); Phase 3's key regeneration addresses that.
- L.1.B.f still drew 9 flags (none planted): the reviewer misreads the standard, as in run D.

**Decided (Justin, 2026-11-20):** run E's layout is Phase 1's result (R1, R5, R6; R3 undone).

## Correction (2026-11-22)

Phase 3 found that `effective_profile` dropped the profile's `conditions` field, so every `supervised` run here used
the default `conditions.toml`. **R5 (`conditions.v2`) and `conditions.v3` were never measured**: runs A to E measure
R1, R3 and R6 only, and the "title flags weren't the condition" conclusion above rests on runs that never loaded either
file. Phase 3's runs, the first with `conditions.v3`, still flag L.1.B.f 6 to 7 times, so the conclusion holds. See
`2026-11-22-reviewer-fixes-phase3-baseline-2.00-control-wk3.md`.
