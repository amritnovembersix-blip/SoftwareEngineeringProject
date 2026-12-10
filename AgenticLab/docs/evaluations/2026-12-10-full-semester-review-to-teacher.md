# Full semester, review to teacher: the saved run scored against the answer key (2026-12-10)

**Question (B3):** does SASS correctly show a teacher which students need help on which standards, and whether
reteaching worked?

**Data:** the full-semester run of 2026-11-29: both 2.00 twin classes, all 11 weeks, 18 students each, 799
submissions. It was reviewed by the final configuration (`supervised` profile + Phase A, Claude Haiku 5.5) and saved
in the database on port 5441 (snapshot `agentic_lab/data/snapshots/2026-11-29-full-run/`). **No model was called for
this study:** everything below scores what was already saved. The answer-key database on port 5460 (`fill-demo`, the
professor's copy) is used as a **perfect reviewer**. Running the same rules on it separates errors that come from the
rule from errors that come from the review.

**Method:**
- **Step 1:** `evaluate --course <class> --profile supervised --saved-db` (new, `agentic_lab/saved_reviews.py`) rebuilds
  each saved review and scores it with the same code as a live run.
- **Step 4:** `study --twins 2.00 --source db` and `--source answer-key`.
- **Steps 2 and 3:** `agentic_lab/docs/evaluations/scripts/rules_study.py` applies the production analytics (`concept_status`,
  `reteach_groups`, TOML defaults) at the end of the term and compares them with the answer key's trajectory.
  Teacher responses are ignored, so only the review and the rule are measured.

Reports: `runs/evalv2-20261209T224152.md` (control), `runs/evalv2-20261209T224203.md` (intervention),
`runs/study-20261209T224225.md` (answer key), `runs/study-20261209T224247.md` (saved run).

## Step 1: does the review flag the planted growth areas?

| Class | Scored | Exact P / R | Concept P / R | Exact P without chain flags |
|---|---|---|---|---|
| Period 1 (control) | 394 | 0.44 / 0.31 | 0.50 / 0.44 | 0.52 |
| Period 2 (intervention) | 395 | 0.39 / 0.31 | 0.43 / 0.43 | 0.47 |

By assignment type (exact P / R, control then intervention):

| Type | Control | Intervention |
|---|---|---|
| Essay | 0.36 / 0.26 | 0.28 / 0.25 |
| Paragraph | 0.49 / 0.34 | 0.48 / 0.33 |
| Short answer | 0.56 / 0.33 | 0.56 / 0.36 |
| Multiple choice (lookup, no model) | 1.00 / 0.68 | 1.00 / 0.77 |

- **The full semester matches the weeks 1–4 slice.** On the same configuration the slice gave 0.47 / 0.25 and
  0.43 / 0.28 (all-runs file, table 5), so the slice was representative.
- **"Chain flags" account for much of the imprecision.** These are flags on the same skill at a neighbouring grade of
  a planted code: 184 and 176 of them. They mostly name a real problem at a different grade.
- **Essays are the weakest type.** They have the most standards in play.
- **Working grade** (how far down a gap goes) was exact on 32–34% of skills.
- **Not available from a saved run:** the "By stage" rows, root-cause link checks and run-to-run agreement, because
  the trace isn't saved. Agreement was 95–97% on earlier keys; no repeat was run on this key.

## Step 2: does "needs attention" pick the right students? (FR6 and FR7, team issue #14)

Unit: one student on one concept, at the end of the term. "Truly needs attention" means the answer key has that
concept at level 2 or worse in the student's last week.

| Source | Class | Rule | Flagged | Precision | Recall | Secure, correct | Median points to first flag |
|---|---|---|---|---|---|---|---|
| Real reviewer | Period 1 | **Evidence (2 of the last 3)** | 60 | 0.43 | 0.47 | 95% | 2 |
| Real reviewer | Period 1 | 60% / 80% of points | 199 | 0.23 | 0.82 | 98% | 1 |
| Real reviewer | Period 2 | **Evidence** | 41 | 0.29 | 0.35 | 97% | 2 |
| Real reviewer | Period 2 | 60% / 80% | 193 | 0.13 | 0.74 | 99% | 1 |
| Perfect reviewer | Period 1 | **Evidence** | 79 | 0.59 | 0.92 | 100% | 2 |
| Perfect reviewer | Period 1 | 60% / 80% | 133 | 0.38 | 1.00 | 100% | 1 |
| Perfect reviewer | Period 2 | **Evidence** | 32 | 0.81 | 0.87 | 100% | 2 |
| Perfect reviewer | Period 2 | 60% / 80% | 128 | 0.23 | 1.00 | 100% | 1 |

The 60% / 80% rule is the proposal's. SASS never scores, so here "percent" means the share of the concept's points
judged met.

- **The comparison of alternatives.** The 60% / 80% rule finds more true gaps but flags about 2 to 5 times as many students.
  At most 4 in 10 of its flags are right, even with a perfect reviewer, because it counts the whole term: a student who
  has since improved stays flagged. The evidence rule looks only at the last 3 pieces of work. Its alarms are about
  1.5–3.5 times more precise, at the cost of needing a second piece of evidence before it flags.
- **Rule error compared with review error.** With a perfect reviewer, the evidence rule finds 87–92% of true gaps at
  0.59–0.81 precision. With the real reviewer that falls to 0.35–0.47 recall and 0.29–0.43 precision. So most of the
  remaining error comes from the review, not the rule.
- **"Secure" is reliable:** 95–100% correct. A secure student truly needing help was rare: 14 and 8 of about 1,000
  secure calls per class with the real reviewer.

## Step 3: do the reteach groups gather students who share a gap?

| Source | Groups | With a lower-grade root | Mean share of members who truly share the gap | Groups where all do |
|---|---|---|---|---|
| Real reviewer | 23 | 9 | 0.78 | 17 |
| Perfect reviewer | 33 | 17 | 0.96 | 29 |

- **Root-cause groups are the most accurate.** With the real reviewer, the 9 groups traced to a lower-grade root had
  a mean share of 0.94. One example: 5 students whose grade 9–10 writing conventions gap (`9-10.W.3.A`) traces to grade 4 language conventions
  (`4.L.1.A`), all correct.
- **The misses are false-flag clusters.** The wrong groups (0%) were on writing-process concepts nobody planted
  (`5.W.1.C`, `4.W.1.C`). The reviewer flagged the same unplanted skill for several students, so a group formed around
  it.

## Step 4: did SASS see that reteaching worked?

Change in level after the intervention, intervention student minus their twin; negative means improvement.

| Intervention | Skill | Pairs | Planted (answer key) | Measured by SASS | Sign test p |
|---|---|---|---|---|---|
| iv1, week 4 | Sentence boundaries (class-wide) | 18 | 0.00 | -0.10 | 0.45 |
| iv2, week 4 | Agreement (small group) | 3 | -1.00 | -0.95 | 0.25 |
| iv3, week 8 | Evidence (small group) | 3 | -0.35 | +0.39 | 1.00 |

- **iv2:** SASS measured almost exactly the planted improvement.
- **iv3:** SASS missed it, and reported a small change in the wrong direction.
- **iv1:** planted with no effect; SASS reported nearly none.
- With 3 pairs nothing can reach significance (the smallest possible sign-test p is 0.25), so this is a demonstration,
  not proof.

## Limits

- Synthetic students, with planted faults written by a model. The essay writer can add faults nobody planted, so
  some "false" flags are real.
- Two classes of 18, one model configuration, one run (no repeat on this key).
- **Truth for steps 2 and 3 is the planted level in the student's last week.** A rule that looks at older work is
  judged against the student's current state, which is the teacher's question.
- Step 5, teacher trust (calibration and the LLM teacher), is in `agentic_lab/docs/reviews/2026-11-30-llm-teacher-*.md`, not
  repeated here.

## Reproducing it

From the lab folder's parent (in the team repo the folder is `AgenticLab/`), with the agentic and lab packages
installed and the saved run loaded (`agentic_lab/data/snapshots/2026-11-29-full-run/`, see its README). Set
`DATABASE_URL_LOCAL` to that database. No model is called.

- Step 1: `python -m agentic_lab evaluate --course 2.00-control --profile supervised --saved-db` (and `2.00-intervention`)
- Steps 2 and 3: `python agentic_lab/docs/evaluations/scripts/rules_study.py "real=<database url>" "perfect=<fill-demo database url>"`
- Step 4: `python -m agentic_lab study --twins 2.00 --source db` (and `--source answer-key`)
