# Class Summary, Student Trends and Statistics: Design

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-11-02
**Depends on:** `2026-10-28-agentic-framework-v2-design.md` (saved verdicts, findings, links, strengths; settings),
`2026-10-26-synthetic-data-v2-design.md` (twin classrooms, interventions)
**Inputs:** the professor's MVP feedback (`docs/reference/class_feedback/`)

## Why

The professor asked for:
- several assignments per class, showing each student's trend and where they are consistently weak;
- a class summary of the most common gaps and which students share them;
- statistics presented in an innovative way, including whether a change is bigger than the review's own
  variation.

Our pitch is **root cause plus grouping**: trace a grade-level growth area to its lower-grade root, group the
students who share it, and show whether reteaching worked. Framework v2 already saves everything this needs.
This spec turns those saved results into analytics that the team's views can read.

## Decisions

| # | Decision |
|---|---|
| T1 | **No percentages.** The teacher sees each student's **level per concept** (Meets / Approaching / Developing / Beginning), with the evidence count behind it. Flags come from **evidence rules**, not score thresholds. SASS still never scores. |
| T2 | **FR6 and FR7 slip, with justification.** Their 60% and 80% thresholds are replaced by the evidence rules below. Their intent is kept: flag a struggling student early (FR6), pair strong students with struggling ones under teacher approval (FR7). The reasons are recorded in §7. |
| T3 | **Analytics are deterministic.** pandas and SQL over saved results, with no LLM calls and no student text. A narrative summary written by an LLM is a stretch goal. |
| T4 | **The unit is the concept**: the MLS concept code (`grade.strand.bigIdea.concept`, e.g. `3.L.1.A`), the same unit evaluation reports. |
| T5 | **A change only counts if it beats the review's own variation** (§3.3). The variation comes from the evaluation's `--repeat` agreement. |
| T6 | **Production computes; the lab proves.** Production produces each student's status per concept, trends, the class summary and pairing suggestions. The twin-classroom intervention study is a lab analysis, because only synthetic data has paired students and planted effects. |

## Non-goals

- Notification delivery, meeting booking (FR6), and the pairing-approval UI (FR7). These belong to Backend and
  Frontend; this spec only produces the signals and suggestions.
- The final dashboard pages: a teammate builds them. A lab Streamlit prototype is allowed (§6).
- Recording interventions in production. In the lab, `interventions.json` is the record; a production
  intervention table is future work.

## 1. Evidence timeline

For each student, concept and reviewed submission (`review_status = 'succeeded'`, latest attempt, ordered by the
assignment's `due_at`, then `submitted_at`), the **evidence level** is:
- **0 Meets:** every verdict in the concept is `meets`;
- **1, 2 or 3:** the highest support level among the concept's `growth_area` verdicts
  (Approaching 1, Developing 2, Beginning 3);
- **no evidence:** every verdict is `not_evident`, or the submission didn't touch the concept. Nothing is
  recorded.

Also recorded per point:
- `strength` (any `notable_strength` in the concept);
- `confidence` (the lowest confidence among the growth verdicts);
- the submission type.

**Teacher responses:** a growth verdict whose finding's latest `teacher_response` is `disagree` or `dismiss` is
treated as `meets` evidence for that concept (each answer is a new row; a later `agree` undoes it). The teacher has overruled it. The finding itself is never changed.

## 2. Student status per concept

Computed from the latest evidence points. Every number below is a teacher/admin setting (framework v2 §3), with
the default shown.

| Status | Rule (defaults) | Replaces |
|---|---|---|
| **Needs attention** | Level ≥ 2 on at least `attention_hits` = 2 of the last `attention_window` = 3 points | FR6's "below 60%" |
| **Secure** | Level 0 on at least `secure_hits` = 3 of the last `secure_window` = 4 points, with ≥ 1 strength | FR7's "above 80%" |
| **Emerging** | Neither of the above, with ≥ 2 points | — |
| **Too little evidence** | Fewer than 2 points | — |

**Current level**, for display, is the median of the last `attention_window` points, rounded up toward the
higher level. It's shown with its basis, e.g. "Developing: 2 of the last 3".

## 3. Trends and statistics

### 3.1 Per student and concept

- `trend`: `improving` / `declining` / `steady` / `unclear`. It compares the mean level of the last
  `trend_window` = 3 points with the mean of the 3 before them.
- A trend is reported only if the change passes the noise rule in §3.3; otherwise it is `steady`.
- With fewer than 4 points, the trend is `unclear`.

### 3.2 Per classroom and concept (weekly)

For each week (the Monday–Sunday of the course calendar), the distribution of current levels across the class:
counts at 0/1/2/3, plus the number of students with too little evidence. This feeds a "class over time" heatmap
(concepts × weeks).

### 3.3 Noise rule (the review's own variation)

- `review_flip_rate` (setting, default 0.10) is the probability that re-reviewing the same work changes one
  concept-level verdict. The lab sets it from `evaluate --course --repeat K` (framework v2 §5) and records the
  measured value in the evaluation report.
- A trend counts only if the last `m` points each beat the earlier window's average, where
  `m = ceil(log(0.05) / log(review_flip_rate))`. With a flip rate of 0.10, `m` = 2. So noise alone would produce
  such a run less than 5% of the time.
- This is the direct answer to the professor's "is a change bigger than the review's own variation?"

## 4. Class summary and grouping

**Common gaps:** concepts ranked by the number of students who need attention. For each concept: the students,
their levels, and the most frequent `condition` (framework v2 `finding.condition`).

**Reteach groups (root cause):**
- For each needs-attention student, follow `finding_link` from their grade-level growth areas to the root
  findings. Take the lowest-grade linked concept.
- Students who share a root concept form a group: e.g. "7 students: grade-9 conventions, rooted in grade 3
  subject-verb agreement (`3.L.1.A`)".
- A student with no links is grouped by their own concept.
- A group needs ≥ `group_min_size` = 2 students.

**Peer pairing suggestions (FR7 intent):**
- For each concept, match secure students to needs-attention students.
- Prefer a tutor whose strength note is in the same concept.
- Each tutor gets at most `max_tutees` = 2. Ties are broken by student id (deterministic).
- Suggestions are stored with status `suggested`. The teacher approves or rejects them in the team's UI, and the
  Backend writes the status.

## 5. Storage and API (migration V8)

All new tables are **append-only snapshots**, one set per analysis run, so history is kept (NFR2). "Latest" is a
view over them.

| Table | Columns |
|---|---|
| `analysis_run` | reuse `review_run` with `run_type = 'trend_analysis'` (already allowed) |
| `concept_status` | `review_run_id`, `student_id`, `classroom_id`, `concept_code`, `status`, `current_level`, `basis` (e.g. `"2/3"`), `points smallint[]`, `trend`, `as_of` |
| `class_concept_week` | `review_run_id`, `classroom_id`, `concept_code`, `week_start date`, `n_level0..n_level3`, `n_too_little` |
| `reteach_group` + `reteach_group_member` | `review_run_id`, `classroom_id`, `root_concept`, `grade_concept`; members: `student_id` |
| `peer_pair_suggestion` | `id`, `review_run_id`, `classroom_id`, `concept_code`, `tutor_id`, `tutee_id`, `status` (`suggested` / `approved` / `rejected`), `decided_by`, `decided_at` |
| views | `concept_status_latest`, `class_concept_week_latest`, `reteach_group_latest`, `peer_pair_latest` |

The existing `trend_insight` table stays, for the stretch-goal narrative.

**How analyses run:**
- **`POST /trend-analyses`** (currently a 501 stub): body `{scope: "classroom" | "student", course_id, user_id?}`.
  It returns 202 with a run id. It is implemented now.
- **Automatic:** after a sweep finishes, a classroom analysis runs for that course. A webhook review schedules
  a debounced classroom analysis 60 s later (trigger `after_review`).
- **CLI:** `python -m agentic analyze --classroom 2.00-control [--as-of <date>]`. `--as-of` recomputes as if on a
  past date, for demos and the lab.

The Backend reads the `*_latest` views. Pairing approval is the only write from the team side, on
`peer_pair_suggestion` (status, decided_by, decided_at).

## 6. Lab: intervention study and prototype

**Intervention study** (`python -m agentic_lab study --twins 2.00`):
- For each intervention in `interventions.json`, compare each paired student's level change on the targeted
  families. The window runs from before the intervention to the end of the term, intervention classroom vs
  control twin.
- Report the paired differences, a sign test, and a Wilcoxon signed-rank p-value.
- Report the non-responder separately, as a check: it should show no effect.
- The measured effect is checked against the planted effect from the answer key.
- Output: Markdown and JSON with codes and counts only.

**Prototype views**, extending the simulator's Streamlit tab:
- the class summary (gaps, reteach groups with the root-cause chain, pair suggestions);
- the concepts × weeks heatmap;
- a twin divergence chart for the intervention study.

These are meant to show the teammate building the final views, and the professor, what the data supports.

## 7. Requirement changes (to record in the final report)

_The team agreed to this change (issue #14 in the team repo)._

**FR6** (notify when a concept score is below 60%) → **"needs attention" evidence rule** (§2).
**FR7** (pair students above 80% with students below 60%) → **"secure" / "needs attention" pairing** (§4).

Justification:
1. A percentage built from LLM verdicts would claim a precision the review doesn't have. Early pilots measured
   growth-area precision around 0.2 at the standard level. A level with its evidence count shows exactly what a
   flag rests on.
2. SASS deliberately never scores student work. A concept percentage would be a score in disguise.
3. Rules like "2 of the last 3" read the way a teacher talks (NFR4: usable with no training).
4. Both FRs' intent is kept, and every threshold stays adjustable by a teacher or admin.

## 8. Testing

- **Evidence timeline:** the levels for mixed verdicts; `not_evident` gives no point; a dismissed or disagreed
  finding counts as meets; a superseded attempt is excluded.
- **Status rules:** each status at the boundaries with the default settings, and again with changed settings.
- **Noise rule:** a flip rate of 0.10 gives `m` = 2; one improving point stays `steady`; two consecutive give
  `improving`.
- **Grouping:** students sharing a linked root form one group; a group of 1 is dropped; `max_tutees` is respected;
  pairing is deterministic.
- **Storage** (`db`): V8 checks; the latest views return only the newest run; history is kept across runs;
  `--as-of` ignores later submissions.
- **API:** `POST /trend-analyses` returns 202 and a run that succeeds; an unknown course gives 422; the
  debounced `after_review` run fires once for a burst of reviews.
- **Lab study:** on the committed v2 answer key, with fake reviews generated from the planted levels, the study
  recovers a positive effect for iv2 responders and none for the non-responder.

## Open questions

1. **The noise-rule flip rate** needs a measured value. Run `evaluate --repeat 3` on a small sample once the
   reviewer settings are chosen.
2. **The concept unit** may be too fine for the teacher view, given about 100 concepts in a grade-9 course. If
   it's too busy, the prototype can group by strand (and band) for display only. The analytics stay
   per concept.
3. **A production intervention record** (who was retaught, and when) would let production run the study too.
   That's future work, unless the team wants it for the demo.
