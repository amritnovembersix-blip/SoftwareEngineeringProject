# Precision and recall of every evaluation run so far (2026-11-03 to 2026-11-29)

Every `evaluate --course` run against the synthetic answer key, on course 2.00-control unless noted. Numbers
are as each report scored them. The sources are the report files, copied to `runs/` in this folder (`evalv2-<timestamp>`)
and, for the first two runs, the evaluation docs in this folder.

## How to read the numbers

- **Precision:** of the growth areas the review flagged, the share that were planted. Low precision means false
  alarms.
- **Recall:** of the planted growth areas, the share the review found. Low recall means misses.
- **Exact:** a flag must name the planted code (`5.W.2.A.f`).
- **Concept:** a flag only has to land in the planted code's concept at the same grade (`5.W.2.A`). It is always
  the more forgiving score.
- Each cell is **precision / recall**.
- **Agreement:** the share of verdicts that came out the same when the same week 1 work was reviewed twice.

**Compare runs only within one table.** The answer key changed between tables, so the same review scores differently
across them.

## 1. Before the supervisor (Gemini 3 Flash, first key)

The `lean` and `graded` profiles: reviewers only, with no planner, critic or arbiter.

| Date | Run | Exact | Concept | Report |
|---|---|---|---|---|
| Nov 3 | `lean` profile, weeks 1-3, all students (101 scored) | 0.19 / 0.55 | 0.19 / 0.62 | `2026-11-03-baseline-...` doc |
| Nov 5 | `graded` profile, weeks 1-3, 12 students | 0.29 / 0.75 | 0.36 / 0.83 | `2026-11-05-stage1-...` doc |
| Nov 12 | `graded`, weeks 1-7 (78 scored) | 0.34 / 0.72 | 0.41 / 0.75 | `20261112T142335` |
| Nov 15 | `graded`, intervention class, weeks 1-7 (82 scored) | 0.32 / 0.75 | 0.39 / 0.77 | `20261115T133714` |
| Nov 15 | `graded`, week 1 reviewed twice (agreement 95%) | 0.30 / 0.72 | 0.34 / 0.74 | `20261115T142830` |

High recall, but most flags were false alarms.

## 2. Supervisor and reviewer fixes (Gemini 3 Flash, first key; weeks 1-3, 6 students)

The `supervised` profile adds the planner, critic and arbiter.

| Date | Run | Exact | Concept | Report |
|---|---|---|---|---|
| Nov 17 | First supervised run | 0.56 / 0.44 | 0.71 / 0.72 | `20261117T184652` |
| Nov 17 | Week 1 reviewed twice (agreement 96%) | 0.49 / 0.34 | 0.66 / 0.55 | `20261117T191847` |
| Nov 17 | Rerun with the arbiter's sibling rule | 0.41 / 0.66 | 0.60 / 0.71 | `20261117T231339` |
| Nov 19 | Phase 1 fixes, run A | 0.55 / 0.43 | 0.65 / 0.58 | `20261119T153227` |
| Nov 19 | Phase 1 fixes, run B | 0.57 / 0.42 | 0.68 / 0.58 | `20261119T162656` |
| Nov 19 | Phase 1 fixes, week 1 twice (agreement 96%) | 0.57 / 0.47 | 0.68 / 0.62 | `20261119T165938` |
| Nov 19 | Run D, without the lowest-grade rule (26 scored; 6 API errors) | 0.57 / 0.43 | 0.67 / 0.56 | `20261119T180948` |
| Nov 19 | Run E, per-grade language reviewers (kept as Phase 1's result) | 0.53 / 0.54 | 0.67 / 0.72 | `20261119T214835` |

One more Nov 19 run (`20261119T204016`) is left out: every review failed with an API error.

## 3. Phase 3 key: Revise and Edit left out of paragraphs (weeks 1-3, 6 students)

| Date | Run | Exact | Concept | Report |
|---|---|---|---|---|
| Nov 22 | Gemini, Phase 3 fixes, run A | 0.42 / 0.40 | 0.59 / 0.57 | `20261122T205340` |
| Nov 22 | Gemini, run B | 0.44 / 0.39 | 0.63 / 0.54 | `20261122T213916` |
| Nov 22 | Gemini, week 1 twice (agreement 97%) | 0.44 / 0.34 | 0.65 / 0.53 | `20261122T220058` |
| Nov 23 | Claude Haiku 5.5, run A | 0.51 / 0.32 | 0.71 / 0.49 | `20261123T143241` |
| Nov 23 | Haiku, run B | 0.46 / 0.27 | 0.64 / 0.43 | `20261123T150259` |
| Nov 23 | Haiku, week 1 twice (agreement 96%) | 0.45 / 0.32 | 0.64 / 0.50 | `20261123T151821` |
| Nov 23 | Haiku, 15-word reasons, run A (31 scored) | 0.47 / 0.35 | 0.61 / 0.51 | `20261123T172817` |
| Nov 23 | Haiku, 15-word reasons, run B | 0.46 / 0.32 | 0.62 / 0.49 | `20261123T180228` |
| Nov 23 | Haiku, 15-word reasons, week 1 twice (agreement 96%) | 0.37 / 0.25 | 0.57 / 0.41 | `20261123T181755` |

## 4. Current key: essay-only codes left out of paragraphs (Haiku 5.5; weeks 1-3, 6 students)

The first row is the Haiku 12-word runs from table 3, rescored on this key, and is the reference for this table. The
other rows are experiments; none of them is merged.

| Date | Run | Exact | Concept | Report |
|---|---|---|---|---|
| Nov 23 | Reference: Haiku 12-word runs A and B, rescored | 0.51 / 0.33, 0.46 / 0.27 | 0.71 / 0.49, 0.64 / 0.43 | (rescored) |
| Nov 23 | Draft reviewer guides, run A | 0.44 / 0.36 | 0.59 / 0.54 | `20261123T222401` |
| Nov 23 | Draft guides, run B | 0.45 / 0.30 | 0.61 / 0.47 | `20261123T225638` |
| Nov 23 | Draft guides, week 1 twice (agreement 97%) | 0.23 / 0.16 | 0.42 / 0.31 | `20261123T231251` |
| Nov 24 | Draft guides plus a short-reason reminder, run A | 0.42 / 0.27 | 0.62 / 0.44 | `20261123T235511` |
| Nov 24 | Guides plus reminder, run B | 0.37 / 0.27 | 0.53 / 0.42 | `20261124T002716` |
| Nov 24 | Planner fix (grade 3-5 writing always runs), run A | 0.41 / 0.33 | 0.53 / 0.50 | `20261124T082347` |
| Nov 24 | Planner fix, run B | 0.40 / 0.36 | 0.51 / 0.51 | `20261124T090109` |

- **The guides lowered precision.** At first many of their verdicts were dropped for over-long reasons. With
  the reminder, the drops returned to normal, but precision stayed lower.
- **The planner fix's false flags are mostly one standard.** About half of grade 3-5 writing's false flags (31 of
  about 47 over both runs) were grade 3-5 W.2.A.e, "name the author or source." That code is now left out of
  paragraphs and short answers. Removing those flags puts exact precision at about 0.48 in both runs, but that
  change hasn't been measured with its own run yet.

## 5. Data rework key: every essay regenerated (Claude Haiku 5.5; weeks 1-4, 6 students per class)

Added 2026-12-10. On Nov 28 the whole 2.00 course was rewritten so the essays match the key (data-rework plan, step 3),
so these runs don't compare with tables 1-4. Each cell is control, then intervention. Details:
`docs/superpowers/plans/2026-11-25-data-rework.md`, steps 3 and 3b.

| Date | Run | Exact | Concept | Reports |
|---|---|---|---|---|
| Nov 28 | `supervised` (new baseline) | 0.43 / 0.33, 0.41 / 0.34 | 0.46 / 0.48, 0.44 / 0.50 | `20261128T160307`, `20261128T163158` |
| Nov 28 | `supervised` + Phase A (cross-grade merge): **the configuration that reviewed the full semester and was used in the demo** | 0.47 / 0.25, 0.43 / 0.28 | 0.55 / 0.40, 0.45 / 0.41 | `20261128T215838`, `20261128T223147` |
| Nov 29 | `deep` (coordinator with concept-line subagents; branch `feat/deep-agent`) | 0.21 / 0.14, 0.27 / 0.21 | 0.23 / 0.23, 0.30 / 0.32 | `20261129T013422`, `20261129T013521` |
| Nov 29 | `stepped` deep review (grade 6+ first, then grade 3-5; branch `feat/deep-agent`) | 0.38 / 0.38, 0.40 / 0.41 | 0.38 / 0.52, 0.39 / 0.51 | `20261129T041658`, `20261129T041745` |

- **Phase A's lower recall is mostly noise:** its reviewers stage found less (0.29 against 0.36) with no reviewer change.
- **`stepped` has the best recall** at about 2.7 times the cost (about $1.90-2.00 per class against about $0.72).
- No repeat (agreement) run was made on this key.

## What the history shows

- **The supervisor traded recall for precision.** Before it, the review found about three quarters of the planted
  growth areas, but most of its flags were false. After it, about two thirds of flags are in a planted concept, and
  it finds about half to two thirds of the planted concepts.
- **Since then, nothing has clearly beaten the Nov 17-19 runs.** The best results so far:
  - Gemini run E: concept 0.67 / 0.72, on the first key.
  - Haiku run A: concept 0.71 / 0.49, on the Phase 3 key.
- **Runs move about 0.05 to 0.07 on their own.** Two runs of the same setup differ by that much, so a change smaller
  than that is noise.
- **Agreement has stayed at 95-97%** in every repeat run.
- **Haiku is more precise than Gemini and finds less, at about a sixth of the cost** (about $0.42 a run, against
  about $2.50).
