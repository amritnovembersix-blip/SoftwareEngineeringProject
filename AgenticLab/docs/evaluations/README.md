# Evaluations: every test run in one place

Until 2026-12-10 the raw reports lived only in each worktree's git-ignored `agentic_lab/local/reports/`, so they were hard
to find. This folder now holds a copy of every report, gathered from all worktrees.

## What's here

| Path | What |
|---|---|
| `2026-12-10-full-semester-review-to-teacher.md` | **The B3 study:** the full-semester run scored end to end (review, evidence rules, reteach groups, twin study) |
| `2026-11-24-all-runs-precision-recall.md` | **Start here** for review accuracy. Every review-accuracy run with its precision and recall, grouped by answer key, plus what the history shows |
| `2026-11-*.md` (other dated files) | Written-up evaluations: the Nov 3 baseline, Stage 1, the reviewer fixes, the prompt audit, and Haiku 5.5 against Gemini 3 Flash |
| `runs/evalv2-*.md` | `evaluate --course` reports: the AI review scored against the answer key (by stage, reviewer, family and strand) |
| `runs/eval-*.md`, `runs/evals.md` | MVP-era evaluations (Oct 5–6, 20 students, the old essays and labels) |
| `runs/spot-check-*.md` | Hand checks of flags the answer key didn't plant, or that the supervisor removed |
| `runs/study-*.md` | `study --twins` reports: did the intervention class improve against its twin |
| `scripts/rules_study.py` | Scores the evidence rules (needs attention / secure) and reteach groups against the answer key, for any saved run |
| `runs/llm-teacher-*.md` | The simulated teacher answering one student's findings (the class run is in `agentic_lab/docs/reviews/2026-11-30-llm-teacher-class.md`) |
| `analyst-sims/` | `analyst-sim` transcripts: a synthetic teacher and student working through class reports with the class analyst (Dec 4–7) |
| `../reviews/2026-11-30-llm-teacher-*.md` | The LLM teacher's write-ups: the dry runs, the whole-class run, and the false-findings control test |

Results that were written up in plans and specs instead of here:

- **The final configuration** (`supervised` + Phase A, Claude Haiku 5.5) and its alternatives on the clean data (weeks 1–4,
  both classes): `docs/superpowers/plans/2026-11-25-data-rework.md`, steps 3 and 3b. The same numbers are in table 5 of the
  all-runs file.
- **The deep agent and stepped profiles:** that plan's step 3b, and `docs/superpowers/specs/2026-11-29-stepped-deep-review-design.md`
  on branch `feat/deep-agent`.

## Reading the runs

- **Compare runs only on the same answer key.** The key changed on Nov 22, Nov 23 and Nov 28 (the data rework regenerated
  every essay). The all-runs file groups runs by key.
- **Two runs of one setup move about 0.05–0.07 on their own**, so smaller differences are noise.
- A run with very few submissions scored (for example 8 or 12) was a smoke test or was cut short.
- The raw flag logs (`flags-*.jsonl`) and the JSON copies of these reports stay in `agentic_lab/local/reports/`, since
  they are large and only needed to rescore.

## Not measured yet

Measured on 2026-12-10 (`2026-12-10-full-semester-review-to-teacher.md`): the full semester scored, the twin study on
it, and the evidence rules and reteach groups against the answer key. Still open:

- **Run-to-run agreement on the current key.** No repeat run has been made since the Nov 28 data rework.
- **Stage-by-stage scores for the full semester.** A saved review has no trace, so `--saved-db` can't split it by
  planner, critic and arbiter.

## Index of runs

| When | Report | What | Slice | Precision / recall (exact) | Concept P / R |
|---|---|---|---|---|---|
|  | [evals.md](runs/evals.md) | Evaluation over 20 students |  |  |  |
| 2026-10-05 23:04 | [eval-20261005T230446.md](runs/eval-20261005T230446.md) | Evaluation over 20 students |  |  |  |
| 2026-10-06 11:49 | [eval-20261006T114943.md](runs/eval-20261006T114943.md) | Evaluation over 20 students |  |  |  |
| 2026-11-05 19:48 | [study-20261105T194814.md](runs/study-20261105T194814.md) | Intervention study (twins 2.00) |  |  |  |
| 2026-11-12 12:38 | [spot-check-20261112T123832.md](runs/spot-check-20261112T123832.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 12:53 | [spot-check-20261112T125315.md](runs/spot-check-20261112T125315.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 13:24 | [spot-check-20261112T132443.md](runs/spot-check-20261112T132443.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 14:06 | [spot-check-20261112T140621.md](runs/spot-check-20261112T140621.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 14:10 | [spot-check-20261112T141022.md](runs/spot-check-20261112T141022.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 14:15 | [spot-check-20261112T141537.md](runs/spot-check-20261112T141537.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 14:21 | [spot-check-20261112T142127.md](runs/spot-check-20261112T142127.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-12 14:23 | [evalv2-20261112T142335.md](runs/evalv2-20261112T142335.md) | 2.00-control, graded | wk 1-7, 78 scored | 0.34 / 0.72 | 0.41 / 0.75 |
| 2026-11-15 13:37 | [evalv2-20261115T133714.md](runs/evalv2-20261115T133714.md) | 2.00-intervention, graded | wk 1-7, 82 scored | 0.32 / 0.75 | 0.39 / 0.77 |
| 2026-11-15 14:28 | [evalv2-20261115T142830.md](runs/evalv2-20261115T142830.md) | 2.00-control, graded | wk 1-1, 12 scored, x2 | 0.30 / 0.72 | 0.34 / 0.74 |
| 2026-11-17 11:32 | [study-20261117T113231.md](runs/study-20261117T113231.md) | Intervention study (twins 2.00) |  |  |  |
| 2026-11-17 11:43 | [study-20261117T114351.md](runs/study-20261117T114351.md) | Intervention study (twins 2.00) |  |  |  |
| 2026-11-17 18:46 | [evalv2-20261117T184652.md](runs/evalv2-20261117T184652.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.56 / 0.44 | 0.71 / 0.72 |
| 2026-11-17 19:18 | [evalv2-20261117T191847.md](runs/evalv2-20261117T191847.md) | 2.00-control, supervised | wk 1-1, 12 scored, x2 | 0.49 / 0.34 | 0.66 / 0.55 |
| 2026-11-17 23:13 | [evalv2-20261117T231339.md](runs/evalv2-20261117T231339.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.41 / 0.66 | 0.60 / 0.71 |
| 2026-11-19 15:32 | [evalv2-20261119T153227.md](runs/evalv2-20261119T153227.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.55 / 0.43 | 0.65 / 0.58 |
| 2026-11-19 16:26 | [evalv2-20261119T162656.md](runs/evalv2-20261119T162656.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.57 / 0.42 | 0.68 / 0.58 |
| 2026-11-19 16:59 | [evalv2-20261119T165938.md](runs/evalv2-20261119T165938.md) | 2.00-control, supervised | wk 1-1, 12 scored, x2 | 0.57 / 0.47 | 0.68 / 0.62 |
| 2026-11-19 18:09 | [evalv2-20261119T180948.md](runs/evalv2-20261119T180948.md) | 2.00-control, supervised | wk 1-3, 26 scored | 0.57 / 0.43 | 0.67 / 0.56 |
| 2026-11-19 20:40 | [evalv2-20261119T204016.md](runs/evalv2-20261119T204016.md) | 2.00-control, supervised | wk 1-3, 12 scored | 1.00 / 0.44 | 1.00 / 0.44 |
| 2026-11-19 21:48 | [evalv2-20261119T214835.md](runs/evalv2-20261119T214835.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.53 / 0.54 | 0.67 / 0.72 |
| 2026-11-22 20:53 | [evalv2-20261122T205340.md](runs/evalv2-20261122T205340.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.42 / 0.40 | 0.59 / 0.57 |
| 2026-11-22 21:39 | [evalv2-20261122T213916.md](runs/evalv2-20261122T213916.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.44 / 0.39 | 0.63 / 0.54 |
| 2026-11-22 22:00 | [evalv2-20261122T220058.md](runs/evalv2-20261122T220058.md) | 2.00-control, supervised | wk 1-1, 12 scored, x2 | 0.44 / 0.34 | 0.65 / 0.53 |
| 2026-11-23 14:32 | [evalv2-20261123T143241.md](runs/evalv2-20261123T143241.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.51 / 0.32 | 0.71 / 0.49 |
| 2026-11-23 15:02 | [evalv2-20261123T150259.md](runs/evalv2-20261123T150259.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.46 / 0.27 | 0.64 / 0.43 |
| 2026-11-23 15:18 | [evalv2-20261123T151821.md](runs/evalv2-20261123T151821.md) | 2.00-control, supervised | wk 1-1, 12 scored, x2 | 0.45 / 0.32 | 0.64 / 0.50 |
| 2026-11-23 17:28 | [evalv2-20261123T172817.md](runs/evalv2-20261123T172817.md) | 2.00-control, supervised | wk 1-3, 31 scored | 0.47 / 0.35 | 0.61 / 0.51 |
| 2026-11-23 18:02 | [evalv2-20261123T180228.md](runs/evalv2-20261123T180228.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.46 / 0.32 | 0.62 / 0.49 |
| 2026-11-23 18:17 | [evalv2-20261123T181755.md](runs/evalv2-20261123T181755.md) | 2.00-control, supervised | wk 1-1, 12 scored, x2 | 0.37 / 0.25 | 0.57 / 0.41 |
| 2026-11-23 22:24 | [evalv2-20261123T222401.md](runs/evalv2-20261123T222401.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.44 / 0.36 | 0.59 / 0.54 |
| 2026-11-23 22:56 | [evalv2-20261123T225638.md](runs/evalv2-20261123T225638.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.45 / 0.30 | 0.61 / 0.47 |
| 2026-11-23 23:12 | [evalv2-20261123T231251.md](runs/evalv2-20261123T231251.md) | 2.00-control, supervised | wk 1-1, 12 scored, x2 | 0.23 / 0.16 | 0.42 / 0.31 |
| 2026-11-23 23:55 | [evalv2-20261123T235511.md](runs/evalv2-20261123T235511.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.42 / 0.27 | 0.62 / 0.44 |
| 2026-11-24 00:27 | [evalv2-20261124T002716.md](runs/evalv2-20261124T002716.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.37 / 0.27 | 0.53 / 0.42 |
| 2026-11-24 08:23 | [evalv2-20261124T082347.md](runs/evalv2-20261124T082347.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.41 / 0.33 | 0.53 / 0.50 |
| 2026-11-24 09:01 | [evalv2-20261124T090109.md](runs/evalv2-20261124T090109.md) | 2.00-control, supervised | wk 1-3, 32 scored | 0.40 / 0.36 | 0.51 / 0.51 |
| 2026-11-28 | [spot-check-2026-11-28-absorbed.md](runs/spot-check-2026-11-28-absorbed.md) | Spot check: flags the supervisor removed |  |  |  |
| 2026-11-28 | [spot-check-2026-11-28-control.md](runs/spot-check-2026-11-28-control.md) | Spot check: flags the answer key didn't plant |  |  |  |
| 2026-11-28 15:20 | [evalv2-20261128T152017.md](runs/evalv2-20261128T152017.md) | 2.00-control, supervised | wk 1-4, 12 scored | 1.00 / 0.44 | 1.00 / 0.44 |
| 2026-11-28 16:03 | [evalv2-20261128T160307.md](runs/evalv2-20261128T160307.md) | 2.00-control, supervised | wk 1-4, 48 scored | 0.43 / 0.33 | 0.46 / 0.48 |
| 2026-11-28 16:31 | [evalv2-20261128T163158.md](runs/evalv2-20261128T163158.md) | 2.00-intervention, supervised | wk 1-4, 47 scored | 0.41 / 0.34 | 0.44 / 0.50 |
| 2026-11-28 21:58 | [evalv2-20261128T215838.md](runs/evalv2-20261128T215838.md) | 2.00-control, supervised | wk 1-4, 48 scored | 0.47 / 0.25 | 0.55 / 0.40 |
| 2026-11-28 22:31 | [evalv2-20261128T223147.md](runs/evalv2-20261128T223147.md) | 2.00-intervention, supervised | wk 1-4, 47 scored | 0.43 / 0.28 | 0.45 / 0.41 |
| 2026-11-28 23:16 | [evalv2-20261128T231650.md](runs/evalv2-20261128T231650.md) | 2.00-control, deep | wk 1-4, 8 scored | 0.00 / 0.00 | 0.00 / 0.00 |
| 2026-11-29 01:34 | [evalv2-20261129T013422.md](runs/evalv2-20261129T013422.md) | 2.00-control, deep | wk 1-4, 48 scored | 0.21 / 0.14 | 0.23 / 0.23 |
| 2026-11-29 01:35 | [evalv2-20261129T013521.md](runs/evalv2-20261129T013521.md) | 2.00-intervention, deep | wk 1-4, 47 scored | 0.27 / 0.21 | 0.30 / 0.32 |
| 2026-11-29 04:16 | [evalv2-20261129T041658.md](runs/evalv2-20261129T041658.md) | 2.00-control, stepped | wk 1-4, 48 scored | 0.38 / 0.38 | 0.38 / 0.52 |
| 2026-11-29 04:17 | [evalv2-20261129T041745.md](runs/evalv2-20261129T041745.md) | 2.00-intervention, stepped | wk 1-4, 47 scored | 0.40 / 0.41 | 0.39 / 0.51 |
| 2026-12-01 09:49 | [llm-teacher-20261201T094951.md](runs/llm-teacher-20261201T094951.md) | LLM teacher: 2.00-control, ela9v2-a22 |  |  |  |
| 2026-12-01 12:53 | [llm-teacher-20261201T125344.md](runs/llm-teacher-20261201T125344.md) | LLM teacher: 2.00-control, ela9v2-a22 |  |  |  |
| 2026-12-09 22:41 | [evalv2-20261209T224152.md](runs/evalv2-20261209T224152.md) | 2.00-control, supervised, **saved full run rescored** | all 11 wk, 394 scored | 0.44 / 0.31 | 0.50 / 0.44 |
| 2026-12-09 22:42 | [evalv2-20261209T224203.md](runs/evalv2-20261209T224203.md) | 2.00-intervention, supervised, **saved full run rescored** | all 11 wk, 395 scored | 0.39 / 0.31 | 0.43 / 0.43 |
| 2026-12-09 22:42 | [study-20261209T224225.md](runs/study-20261209T224225.md) | Intervention study, answer key |  |  |  |
| 2026-12-09 22:42 | [study-20261209T224247.md](runs/study-20261209T224247.md) | Intervention study, saved full run |  |  |  |
