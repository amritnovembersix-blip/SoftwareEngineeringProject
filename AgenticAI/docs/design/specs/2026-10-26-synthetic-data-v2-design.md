# Standards and Synthetic Data v2: Design

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-10-26

## Why

The MVP reviews one essay per student. The final project must show SASS over a semester: many assignments
of several types, two modules in sequence, layered weaknesses that reach below grade level, and an
intervention that works, against a control class where nothing is done. This spec covers the **standards
catalog** and the **synthetic data** (format, curriculum, students, interventions, generator), plus the rule for
releasing data over simulated time. The agentic framework (grade-band reviewers, assignment-type routing,
richer output) and trends are separate specs that build on this one.

## Decisions carried in from discussion

| # | Decision |
|---|---|
| D1 | Review coverage is every reviewable standard from grade 3 up to the course's grade. Non-reviewable standards are dropped from the catalog. No crosswalk: grade and strand columns route standards to grade-band reviewers (agentic spec). |
| D2 | Grade bands: 3–5, 6–8, 9–10, 11–12. The catalog includes 11–12 so the agentic workflow can build and test an 11–12 reviewer. The synthetic data is a grade-9 course, so it never plants or expects 11–12 standards. |
| D3 | Modules run in sequence: Reading Literature (RL) weeks 1–5, Reading Informational (RI) weeks 6–11. Writing and language standards run through both. |
| D4 | 22 regular assignments (about 2 per week), plus ad-hoc intervention assignments. |
| D5 | Assignment types: `essay`, `paragraph`, `short_answer`, `multiple_choice`. **SASS never scores submissions.** A multiple-choice wrong answer is evidence, because each distractor is tagged with a misconception and a standard. No percent-correct is computed or shown. |
| D6 | Twin classrooms, 18 students each, same teacher: **control** (no interventions) and **intervention**. Students are paired across the twins: same profile and starting levels. |
| D7 | Interventions are scripted in the data, not chosen at run time, so results are reproducible. |
| D8 | A higher-tier model may be used for generation (configured separately from the reviewer's model). |
| D9 | Student weaknesses are layered: a gap in a skill shows up at every grade above the point where the skill is secure, not as unrelated random standards. |

## Non-goals

- Agentic changes (band reviewers, type-aware review, new output fields, persistence of all verdicts).
- Trend analysis and its evaluation; teacher responses.
- A synthetic grade 11–12 course. 11–12 standards are in the catalog (D2), but no dataset exercises them yet.
- A mock-LMS HTTP service. Data is served by a file Adapter, as in the MVP.
- The simulator and its Streamlit view (separate spec: `2026-10-26-semester-simulator-design.md`).
- Changes in the team repo (Backend, Frontend). §10 lists what they will need; the team decides when.

## 1. Standards catalog v2

**Source:** `agentic/standards/curr-mls-standards-ela-2-12-sboe-2016.xlsx` (Sheet1, 539 rows).

**Rules:**
1. Drop strands `RF` (foundational reading: decoding, fluency) and `SL` (speaking/listening). Neither can be
   evidenced in typed work.
2. Drop individual rows that typed work cannot evidence. Each dropped row gets a reason. Starter rules: legibility
   or handwriting, cursive, alphabetical order, consulting a dictionary/glossary/thesaurus/reference,
   keyboarding or technology use, `In speech` only, research-process steps that happen before writing
   (generating topics, taking notes, recording bibliographies). Rules draft the tags and Justin reviews every
   row by hand; the reviewed CSV is the source of truth.
3. Normalize as the loader already does (non-breaking spaces, strand descriptions).

**Artifacts:**

| File | What |
|---|---|
| `agentic/standards/reviewability-v2.csv` | `code, reviewable (true/false), reason` for every row in R, RL, RI, W, L (grades 3–12). Hand-reviewed. |
| `agentic/standards/mls-ela-reviewable-v2.xlsx` | The corpus filtered to reviewable rows, same columns as the source, so `load-standards --file` works unchanged. |

A lab command `python -m agentic_lab build-standards` drafts the CSV (rules only; it never overwrites a
reviewed CSV without `--overwrite`) and builds the xlsx from the reviewed CSV. The v1 file stays as the MVP
default. Switching `STANDARDS_FILE` to v2 is part of the agentic spec.

**Doc fix:** CLAUDE.md says the v1 file keeps R; it does not (grades 3–5 have only W and L in v1). Correct
it in this change.

**Acceptance:** every code in the curriculum's `targets`, in a skill family (§4.1) and in a quirk pool is
reviewable in the CSV. A test checks this.

## 2. Data layout v2

The flat `classroom_<v>.jsonl` files (one assignment per classroom) stay as legacy versions 1.00–1.02. Version 2
uses a shared curriculum plus one folder per course:

```
agentic_lab/data/synthetic/
  skill_families.json          LAB ONLY: skill families for layered weaknesses (§4.1)
  curricula/ela9-v2/
    curriculum.json            modules, weeks, assignment order
    texts/<text_id>.md         public-domain passages (excerpts)
    assignments/<id>.json      one per regular assignment (type, week, targets, items)
  courses/2.00-control/
    course.json                id, grade, teacher, period, start date, arm, curriculum, twin
    roster.jsonl               student_hash per student (no names)
    interventions.json         empty list for the control arm
    submissions/<assignment_id>.jsonl
    answer_key/                LAB ONLY: never served, never read by production code
      students.jsonl           profile, pair_id, families, quirks, derived baseline levels
      trajectory.jsonl         level per student x standard x week
      expected/<assignment_id>.jsonl   expected weaknesses per submission (for evaluation)
      fidelity.jsonl           generator check failures (codes only)
  courses/2.00-intervention/
    ... same, plus assignments/<id>.json for its ad-hoc intervention assignments
```

**Visibility rule:** everything outside `answer_key/` and `skill_families.json` is what a real LMS plus teacher
records would hold, so the reviewer may read it. `interventions.json` is teacher-visible (what was done, to
whom, when); the *effect* of an intervention exists only in `answer_key/trajectory.jsonl`.

**Ids:** course id `classroom_2.00-control` / `classroom_2.00-intervention`. In the files, assignments are
`ela9v2-a01` … `ela9v2-a22` (shared curriculum) and `ela9v2-i01` … (intervention assignments). The LMS
assignment id the Adapter serves is course-qualified, `<file id>@<version>` (e.g. `ela9v2-a05@2.00-control`),
because `assignment.lms_assignment_id` is unique across classrooms, and a copied Canvas course gets new ids
too. Submission id `sub-<arm>-<file id>-<hash[:8]>`.

### 2.1 `curriculum.json`

```json
{"id": "ela9-v2", "grade": 9,
 "modules": [
   {"id": "rl", "title": "Choices and Consequences", "strand": "RL", "weeks": [1, 5]},
   {"id": "ri", "title": "Voices of Freedom", "strand": "RI", "weeks": [6, 11]}],
 "assignments": ["ela9v2-a01", "...", "ela9v2-a22"]}
```

### 2.2 Assignment file

```json
{"id": "ela9v2-a05", "module": "rl", "week": 3, "kind": "regular",
 "type": "multiple_choice", "title": "The Necklace: theme, inference and word meaning",
 "prompt": "Read the excerpt, then choose the best answer for each question.", "text_id": "the-necklace",
 "due_offset": {"week": 3, "day": "wed"}, "assigned_to": null,
 "targets": ["9-10.RL.1.D", "9-10.RL.1.A"], "notes": {},
 "items": [
   {"id": "q1", "stem": "...", "standard": "6.RL.1.B",
    "choices": [
      {"key": "A", "text": "...", "misconception": "reads \"chilly\" as the temperature rather than her manner", "standard": "6.RL.1.B"},
      {"key": "B", "text": "...", "misconception": "...", "standard": "6.RL.1.B"},
      {"key": "C", "text": "...", "correct": true}]},
   {"id": "q2", "stem": "...", "standard": "9-10.RL.1.A",
    "choices": [
      {"key": "A", "text": "...", "misconception": "infers a past accusation the text never mentions", "standard": "9-10.RL.1.A"},
      {"key": "B", "text": "...", "correct": true},
      {"key": "C", "text": "...", "misconception": "...", "standard": "9-10.RL.1.A"}]}]}
```

- `extra_text_ids` (optional): extra excerpts for comparison assignments. The writer sees every listed excerpt.
- `kind`: `regular` | `intervention`. `assigned_to`: `null` (everyone) or a list of student hashes.
- `type` `essay` / `paragraph`: no `items`. `short_answer`: `items` with `id, prompt, standard`.
  `multiple_choice`: `items` as above. Exactly one choice is `correct`, and every other choice carries a
  `misconception` and a `standard`.
- **Concept rule (multiple choice).** A concept is a code's first 4 segments (`9-10.RL.1.A` itself, `8.RL.1.A`
  itself; a 5-segment code such as `5.R.1.A.b` would group under `5.R.1.A`, but no quiz uses one). Under plan B
  (§3) every concept is a 4-segment code, so **every distractor carries its item's own standard**: a wrong answer
  means "missed the item's standard", and the misconception only explains why. A quiz has 10 items (`q1`..`q10`) over 2–3 concepts, at least 3 items per concept. An item's
  own `standard` and every distractor's `standard` lie inside one concept, grade included: a lower-grade
  misconception gets its own items in its own concept, never a cross-concept or cross-grade distractor, so pick
  counts per concept never split. Every quiz code is a skill-family member (so planted students produce picks),
  and every code a concept tests is a distractor in at least 2 of its items (so a student at level ≥ 2 on any
  of them picks at least twice; §5.3). Answer-key letters come from a constrained shuffle (seed 2027): per quiz
  no letter more than 3 times and no three in a row, the six sequences pairwise distinct, and each letter 13–17
  times over all 60 items.
- `targets` are the teacher's declared focus. Under D1 they no longer bound the review. How the reviewer uses
  them is decided in the agentic spec.
- Due date = course `start_date` + `due_offset` at 23:59 local (America/Chicago).

### 2.3 Submission rows

```json
{"student_hash": "...", "submission_id": "...", "attempt": 1, "assignment_id": "...",
 "course_id": "...", "submitted_at": "2027-01-13T21:10:00Z",
 "paragraphs": ["..."]}                                     // essay, paragraph
 "answers": [{"item_id": "q1", "text": "..."}]              // short_answer
 "answers": [{"item_id": "q1", "choice": "B"}]              // multiple_choice
```

Exactly one of `paragraphs` / `answers` is present. `submitted_at` falls within 48 hours before the due date
(seeded). There are no late or missing submissions in v2.

### 2.4 Answer key

- `students.jsonl`: `student_hash, pair_id, profile, families: [{family, secure_through, at_grade_level}],
  quirks: [{standard, level}], baseline: {code: level}, start_week, non_responder, non_responder_iv`.
  `non_responder_iv` is the id of the intervention the non-responder is exempt from. `baseline` is derived from
  families and quirks (§4.2); levels are 1 Approaching, 2 Developing, 3 Beginning, and absent means meets.
- `trajectory.jsonl`: one row per student, week and standard where the level is above 0:
  `student_hash, week, standard, level`.
- `expected/<assignment_id>.jsonl`: `student_hash, submission_id, weaknesses: [{standard, level}]`. This is the
  trajectory at the assignment's week, restricted to standards the assignment can evidence (§5.1).

## 3. Curriculum (grade 9)

Every written piece (`essay`, `paragraph`, `short_answer`) also evidences the writing and language standards
(grade 3–5 L and W, and W at grades 6–10). The `targets` below are the teacher's focus only. Texts are public
domain; excerpts are committed under `texts/`.

| Wk | Id | Type | Text | Targets |
|---|---|---|---|---|
| 1 | a01 | multiple_choice | The Most Dangerous Game (Connell, 1924) | RL.1.A, RL.1.D |
| 1 | a02 | paragraph | same: an inference about Rainsford | RL.1.A |
| 2 | a03 | short_answer | same: conflict and character | RL.2.D, RL.1.A |
| 2 | a04 | paragraph | same: how suspense is built | RL.2.A |
| 3 | a05 | multiple_choice | The Necklace (Maupassant, 1884) | RL.1.D, RL.1.A |
| 3 | a06 | paragraph | same: theme | RL.1.D |
| 4 | a07 | short_answer | The Gift of the Magi (O. Henry, 1905): irony | RL.2.C, RL.2.B |
| 4 | a08 | paragraph | Necklace + Magi: two characters' choices | RL.2.D, RL.3.B |
| 5 | a09 | multiple_choice | The Monkey's Paw (Jacobs, 1902) | RL.1.A |
| 5 | a10 | essay | theme across two stories | RL.1.A, RL.1.D, RL.3.B, W.2.A |
| 6 | a11 | multiple_choice | Gettysburg Address (Lincoln, 1863) | RI.1.D, RI.1.A |
| 6 | a12 | paragraph | same: central idea | RI.1.D |
| 7 | a13 | short_answer | Give Me Liberty (Henry, 1775) | RI.2.B, RI.1.A |
| 7 | a14 | paragraph | same: author's purpose | RI.2.B |
| 8 | a15 | multiple_choice | Ain't I a Woman? (Truth, 1851) | RI.1.A, RI.2.D |
| 8 | a16 | paragraph | same: evaluate the argument | RI.2.D |
| 9 | a17 | short_answer | What to the Slave Is the Fourth of July? (Douglass, 1852) | RI.3.C, RI.1.A |
| 9 | a18 | paragraph | same: craft and meaning | RI.2.C |
| 10 | a19 | multiple_choice | On Women's Right to Vote (Anthony, 1873) | RI.2.D, RI.1.A |
| 10 | a20 | paragraph | Anthony + Douglass compared | RI.3.B |
| 11 | a21 | short_answer | Four Freedoms (Roosevelt, 1941) | RI.1.A, RI.3.A |
| 11 | a22 | essay | rhetorical analysis of Douglass's "What to the Slave Is the Fourth of July?" (`fourth-of-july-douglass`) | RI.1.A, RI.2.B, RI.2.D, RI.3.C, W.2.A |

All targets are `9-10.` codes: a quiz's targets are its grade-level concepts. Each quiz tests these concepts
(items per concept), by the concept rule in §2.2. This is plan B: concepts the 2.00 cohort actually plants
(the lower-grade R concepts, 8.RI.1.D and most 9-10.R*.1.B were unplanted). Every concept is a 4-segment
code, so each distractor carries its item's own standard and a wrong answer reads as "missed the item's
standard"; the misconception text is the explanation. Grade 6-8 items ask the same kind of question at that
grade's expectation, more simply (one piece of evidence, a common word):

| Quiz | Text | Concepts (items) |
|---|---|---|
| a01 | The Most Dangerous Game | 9-10.RL.1.A (4), 8.RL.1.A (3), 9-10.RL.1.D (3) |
| a05 | The Necklace | 9-10.RL.1.D (4), 9-10.RL.1.A (3), 6.RL.1.B (3) |
| a09 | The Monkey's Paw | 9-10.RL.1.A (4), 8.RL.1.A (3), 6.RL.1.A (3) |
| a11 | Gettysburg Address | 9-10.RI.1.D (4), 9-10.RI.1.A (3), 6.RI.1.B (3) |
| a15 | Ain't I a Woman? | 9-10.RI.1.A (4), 8.RI.1.A (3), 9-10.RI.2.D (3) |
| a19 | On Women's Right to Vote | 9-10.RI.2.D (4), 9-10.RI.1.A (3), 7.RI.1.A (3) |

Within a week, the first assignment is due Wednesday and the second Friday.
`start_date` is Monday 2027-01-11.

## 4. Students and interventions

Real students rarely have unrelated weaknesses scattered across standards. A gap in a skill (say, agreement)
shows at the grade where the skill stops being secure and at every grade above it. It is usually mild in
simple sentences and worse in grade-level writing, where sentences are longer and more complex. The data
models this with **skill families**, plus a few individual **quirks** so no two students look alike.

### 4.1 Skill families (`skill_families.json`)

A family is an ordered list of reviewable standards across grades 3–10 that express one skill. It is a
**data-generation construct only**: it never reaches the reviewer and is not a crosswalk (D1). The
implementer finalizes each list from the reviewable catalog. The starting lists:

| Family | Grade 3–5 | Grade 6–8 | Grade 9–10 |
|---|---|---|---|
| `agreement` (subject-verb, pronoun, tense) | 3.L.1.A.e, 3.L.1.A.g, 4.L.1.A.e, 5.L.1.A.c, 5.L.1.A.d | 6/7/8.W.3.A.c | 9-10.W.3.A.c |
| `sentence_boundaries` (fragments, run-ons, compound and complex sentences, their commas) | 3.L.1.A.c, 4.L.1.A.g, 4.L.1.A.i, 4.L.1.B.c, 5.L.1.A.e, 5.L.1.B.b, 5.L.1.B.c | 6/7/8.W.3.A.b, 6/7/8.W.3.A.c | 9-10.W.3.A.b, 9-10.W.3.A.c |
| `mechanics` (capitalization, possessives, titles) | 3.L.1.B.b, 4.L.1.B.e, 5.L.1.B.e, 5.L.1.B.g, 5.L.1.B.h | 6/7/8.W.3.A.c | 9-10.W.3.A.c |
| `organization` (intro, topic sentences, conclusion, transitions) | 3.W.2.A.g, 5.W.1.B.b, 5.W.1.B.d, 5.W.2.A.f, 5.W.2.A.g | 6/7/8.W.3.A.a, 6/7/8.W.3.A.d | 9-10.W.3.A.a, 9-10.W.3.A.d, 9-10.W.2.A |
| `evidence` (inference, citing and introducing evidence) | 3.R.1.A.b, 4.R.1.A.a, 5.R.1.A.a, 5.R.1.A.b, 5.W.2.A.e | 6/7/8.RL.1.A, 6/7/8.RI.1.A | 9-10.RL.1.A, 9-10.RI.1.A, 9-10.RI.2.D |
| `vocabulary` (context clues, figurative language, precise words) | 4.R.1.B.b, 4.R.1.B.d, 5.R.1.B.b, 5.R.1.B.d, 5.W.2.A.c | 6/7/8.RL.1.B, 6/7/8.RI.1.B, 6/7/8.W.3.A.b | 9-10.RL.1.B, 9-10.RI.1.B, 9-10.W.3.A.b |
| `theme_central_idea` (theme, central idea, summary) | 3.R.1.A.c, 5.R.2.A.b | 6/7/8.RL.1.D, 6/7/8.RI.1.D | 9-10.RL.1.D, 9-10.RI.1.D |

A standard may belong to more than one family (W.3.A.c covers several kinds of conventions). Its level is
then the highest level any of its families gives it.

### 4.2 Layering rule

A student's family entry is `{family, secure_through, at_grade_level}`:
- `secure_through` is the highest grade where the skill is secure: 2 (not secure even at grade 3) up to 8.
- `at_grade_level` is the severity at the course grade (1–3).

For family standards at grades above `secure_through`, list the grades in order g₁ … gₙ (grade 9-10 counts as
one grade and is gₙ). The standard at grade gᵢ gets level `max(1, round(at_grade_level × i / n))`. Standards at or
below `secure_through` are met.

*Example:* `agreement`, secure_through 2, at_grade_level 3. Grades 3, 4, 5, 6, 7, 8, 9-10 (n = 7) get levels
1, 1, 1, 2, 2, 3, 3. The student mostly manages agreement in simple sentences and breaks down in grade-level
prose.

**Quirks:** 0–2 single standards at level 1, drawn with the seed from a pool of reviewable grade 3–10 W and L
standards that are outside the student's families. Twins share quirks.

### 4.3 Profiles (18 per classroom, paired across the twins)

| Profile | n | Families (secure_through / at_grade_level) | Quirks | Starts |
|---|---|---|---|---|
| On track | 4 | none | 2 students: 0; 2 students: 1 | — |
| Strong reader, weak conventions | 4 | agreement (2 / 3), sentence_boundaries (4 / 2) | 1 | week 1 |
| Fluent writer, shallow analysis | 3 | evidence (7 / 2), theme_central_idea (8 / 1) | 1 | week 1 |
| Foundational gaps | 3 | organization (2 / 3), sentence_boundaries (3 / 2), mechanics (4 / 1) | 0 | week 1 |
| Vocabulary | 2 | vocabulary (4 / 2), evidence (6 / 1) | 1 | week 1 |
| Regressing | 2 | organization (8 / 2), evidence (8 / 1) | 0 | week 7 |

- Within a profile, the seed may shift a student's `secure_through` by ±1 (clamped 2–8) so profiles aren't
  identical. Twins get the same values.
- Before week 7, regressing students show only their quirks. A regression touches only grades 9–10, since
  secure_through 8 means the earlier grades stay secure.
- "Fluent writer, shallow analysis" has `evidence` secure through 7, so 8.RL.1.A and 9-10.RL.1.A are weak while
  7.RL.1.A is met. This is the sub-expectation case from discussion: several pieces of evidence, but not the
  strongest or the most thorough.

### 4.4 Interventions (intervention arm only)

`interventions.json` rows: `id, week, kind (class_lesson | small_group | individual), students
(list or "all"), families, standards (the family members the teacher sees as targeted), assignment_id
(optional), description`.

| Id | Week | Kind | Who | Families | Assignment |
|---|---|---|---|---|---|
| iv1 | 4 | class_lesson | all | sentence_boundaries | none (mini-lesson on compound and complex sentences) |
| iv2 | 4 | individual | the 4 weak-conventions students | agreement | i01 (due Friday of week 5): paragraph, revise the week-3 theme paragraph |
| iv3 | 8 | small_group | the 3 shallow-analysis students | evidence | i02: short_answer, evidence and inference on *Ain't I a Woman?* |

Intervention assignments are due on a Friday: i01 in week 5, the week after iv2, so the first practice after the
reteach can show early improvement; i02 in week 8, the week of iv3. They are reviewed like any other assignment.

### 4.5 Trajectory rule

Each week's levels come from the profile's families and quirks (from its start week). An intervention reduces
the levels that **its families** give each participating student. In week w after an intervention in week v,
each such level drops by `floor((w - v) / rate)`, never below 0. The rate is 1 for `individual` and
`small_group`, and 2 for `class_lesson`. A standard's level is then the highest of its (reduced) family levels
and its quirk level. So a standard shared with a family that was not targeted stays at that family's level.

- Because lower-grade members start at lower levels, foundational skills clear first, and grade-level
  application clears last. That matches how practice transfers to harder writing.
- One weak-conventions student in iv2 is a **non-responder** (levels unchanged). This tests that SASS does not
  report improvement that isn't there.
- The control arm has no interventions. Its levels follow the profiles only.
- Everything is deterministic from `--seed` (default 2027).

## 5. Generator v2 (lab)

`python -m agentic_lab generate-course --curriculum ela9-v2 --arm control|intervention [--through-week N]
[--students K] [--seed S] [--overwrite]`

### 5.1 What a submission evidences

| Type | Standards the generator plants and `expected/` lists |
|---|---|
| essay, paragraph | every weakness except RL/RI codes (grades 6–10) of the other module |
| short_answer | weaknesses on the items' standards and on grade 3–5 R, plus all W and L weaknesses (short answers are writing too) |
| multiple_choice | only the standards on the items and on their distractors (by the concept rule, all inside the quiz's 2–3 concepts) |

### 5.2 Writing submissions

- Writing types use one chat call per submission. The prompt says the student tried to write well but has
  trouble with some parts of writing, and states each weakness as a counted mistake. It does not list 20
  standards: for each active family it names the trouble area, what is secure, the grades with milder trouble,
  and one count from its most severe band (Approaching: 1-2 clear mistakes; Developing: several, about half of
  the sentences where the skill applies; Beginning: most such sentences, at least 3). Each family's grade 3–5
  and 9–10 sub-expectation text appears only as "you have trouble with: …", plus one invented slip example the
  writer must not copy. Each quirk is 1-2 sentences that fail to meet its standard. One sentence may hold
  mistakes of different kinds, but one mistake never counts toward two items. For short answer the counts
  apply across all answers. The prompt also includes the assignment's prompt and the text excerpt.
- Multiple choice has no LLM. The choice is decided **once per item**, from the item's distractors whose
  standard has level ≥ 1. If any has level ≥ 2, the student picks the one with the highest level (ties go to
  the lowest key). Else, if any has level 1, one seeded roll with probability 0.5 decides; on success the
  student picks the lowest key among them. Otherwise they pick the correct answer. (A per-distractor roll would
  make an Approaching student pick wrong about 87% of the time, since an item's 3 distractors always carry the
  item's own standard.) Expected detectability for a concept at level 1, P(≥ 2 picks): 1/2 with 3 items, 11/16
  with 4; at level 2 or 3 every item in the concept is a pick.

### 5.3 Fidelity check

After each written submission, a second call (the checker) gets the submission and, for each active family,
its intended behavior, counts and member standards. It returns, for each family and quirk, whether it is
present: at least the stated minimum of clear mistakes is visible (1 for Approaching and quirks; 3 or about
half for Developing; about half, at least 3, for Beginning, while the writer aims for most; a family uses its
most severe band). One sentence may hold mistakes of different kinds, but each mistake counts toward only one
check. Check names are matched without a leading "CHECK", colons, outer spaces or case, and reported codes
ignoring case. It also lists any other severe weakness it sees, as standard codes.

- A submission passes when every family and quirk is present and no unplanted level-3 weakness is reported.
- A writer reply that can't be used (schema failure, or wrong short-answer item ids) is a failed attempt. A
  malformed checker reply also counts as a failed attempt. After 3 unusable replies, nothing is written for
  that submission (no submission or fidelity row) and the run continues. The run then exits 1 with
  "N unusable; rerun to retry".
- On a fidelity failure, regenerate, up to 3 attempts. After the third failure, keep the last attempt and record
  it in `answer_key/fidelity.jsonl` (`submission_id, missing: [family or code], extra: [codes]`). The run
  report prints the pass rate.
- `expected/` always reflects the plan, not the checker. Evaluation can exclude failed submissions.

**Multiple-choice fidelity (rule-based, no LLM).** After choosing answers, for each concept the quiz tests,
`planted` is the highest level among that concept's tested codes (item and distractor standards) and `picks`
is the number of distractor picks in that concept. A row goes into the same `answer_key/fidelity.jsonl` when
`planted ≥ 2` and `picks < 2` (`missing: ["concept:<C>"]`), or when `planted == 0` and `picks > 0`
(`extra: ["concept:<C>"]`). `planted == 1` is stochastic and never fails. A multiple-choice submission passes
when it has no row. By construction (§2.2) it always passes, so the check guards against quiz design errors. The
run report's fidelity pass rate stays written-only; multiple choice gets its own line: its concept-fidelity pass
count and its **detectability**, for each planted level 1/2/3 the share of (submission, concept) pairs with ≥ 2
picks.
`generate-course --mc-only` (with `--overwrite`) rewrites only multiple-choice submission rows, their
`expected/` rows and their fidelity rows; written rows and their answer-key rows stay byte-identical, and it
makes no LLM calls.

### 5.4 Models and cost

- The generator and checker use `SYNTH_LLM_PROVIDER`, `SYNTH_LLM_MODEL`, `SYNTH_LLM_API_KEY` (fall back to
  `LLM_*` when unset) through the existing `ChatModel` Target. No vendor is hard-coded.
- Volume: 16 written assignments × 18 students × 2 arms = 576, plus 7 intervention submissions, plus checker calls
  (about 1,200 calls). Multiple choice is free.
- The generator is resumable. It skips submissions already written unless `--overwrite`, as today.

### 5.5 Milestones

1. **Slice:** `--through-week 3 --students 6`, both arms. The 6 students are one per profile (the regressing
   student looks on track until week 7). This slice unblocks the agentic spec's work.
2. **Full:** weeks 1–11, 18 students, both arms.

## 6. Serving the data: `CourseDirLMSClient` (production)

A new Adapter behind the existing `LMSClient` Target, in `agentic/src/agentic/lms/coursedir_client.py`. It
reads one course folder plus its curriculum, and serves **whatever submission files are in that folder**.
It **never opens `answer_key/`**, and a test enforces this.

Additive Target changes in `agentic/lms/base.py`:
- `Assignment`: `submission_type` (`essay|paragraph|short_answer|multiple_choice`, default `essay`), `due_at`,
  `items` (list, default empty). For MC items the field holds stems, choices, misconceptions and standards
  (teacher material, not answers).
- `Submission`: `answers` (list of `{item_id, text | choice}`, default empty). `body` is HTML paragraphs for
  essay and paragraph; for short answer it is one `<p>` per answer, prefixed with the item id; for MC it is
  empty.

Wiring selects the Adapter: `LMS_SOURCE=jsonl` (default, legacy 1.0x) or `coursedir`. With `coursedir`, the
Adapter maps course id `classroom_<v>` to `courses/<v>/`, so one service serves both twins. `CLASSROOM`
(for example `2.00-control`) only sets the CLI's default course.

The MVP reviewer keeps working on v2 data for essay, paragraph and short answer, through `body`. A
multiple-choice submission is skipped with reason `unsupported_type` until the agentic spec handles it.

`seed-demo --classroom 2.00-control` seeds one teacher (two periods), both classrooms, 18 students each,
enrollments, and every assignment (`submission_type`: essay/paragraph → `essay`, short_answer/MC → `quiz`,
which matches the existing DB check). No migration is needed.

**Mock LMS contract** (`contracts/mock-lms-api.yaml`): add `Submission.answers` and `Assignment.items` as
lab-draft fields, and document the ids. This is a shared contract, so the change is flagged for team review in
the PR. No backend code depends on it yet.

## 7. Release over simulated time

A submission becomes visible to SASS only when it is **released**: copied into the folder the Adapter serves
(§6). The dates in §2–3 say when each one is released. The lab simulator that does the releasing and sends the
grading webhook, and the Streamlit "Simulation" tab, are specified in
`docs/superpowers/specs/2026-10-26-semester-simulator-design.md`.

## 8. Testing

- **Catalog:** the CSV covers every R/RL/RI/W/L row; the built xlsx has only reviewable rows; every curriculum
  target, family member and quirk-pool code is reviewable.
- **Format:** pydantic models for every file. A loader test reads the committed slice. Invalid files raise
  errors that name the file and field, never content.
- **Layering:** the §4.2 example exactly (secure_through 2, at_grade_level 3 → 1, 1, 1, 2, 2, 3, 3);
  secure_through 8 → only 9-10 weak; a standard in two families takes the higher level.
- **Trajectory** (fixed values, no jitter): an iv2 responder with agreement (2 / 3) and sentence_boundaries
  (4 / 2) has 3.L.1.A.e at 1 in week 4 and 0 from week 5. Their 9-10.W.3.A.c is 3, 2, 1, 1, 0 in weeks 4–8:
  agreement drops weekly, and the shared sentence_boundaries level drops at weeks 6 and 8 under iv1. The
  non-responder's agreement levels are unchanged. Control twins are unchanged. Regressing students show only
  quirks before week 7.
- **Twins:** paired students have identical families, quirks and baselines, and different hashes.
- **MC selection:** level 2 → the distractor; level 0 → correct; a tie picks the highest level; level 1 rolls
  once per item. MC fidelity flags a planted (≥ 2) concept with < 2 picks; `--mc-only` leaves written rows
  byte-identical and makes no chat calls.
- **Generator:** with `FakeChatModel`, writes submissions, `expected/` and `fidelity.jsonl`; a failing checker
  retries 3 times; resume skips existing rows.
- **Adapter:** serves essay, short-answer and MC submissions with the right `body`/`answers`; serves only
  what is in its folder; never reads `answer_key/` (patch `open` and assert no path under it). The
  production-never-imports-lab rule still holds.
- **MVP regression:** the existing tests for 1.0x data pass unchanged.

## 9. Privacy

All data is synthetic, and texts are public domain. Answer keys, fidelity records and simulator state hold
codes, levels, ids and hashes only. Production code reads no answer key. Nothing new is persisted to Postgres
beyond the existing seed tables.

## 10. Impact on other layers

This spec changes no team-repo code. When the team adopts v2 data, these layers are affected. The details and
asks are in the team notice, `docs/rfcs/2026-10-26-data-v2-team-impact.md`.

| Layer | Impact |
|---|---|
| Database | No migration. Row volume grows: 2 classrooms, 36 students, 25 assignments, about 800 submissions. Loading the v2 catalog replaces the `standard` table, which existing findings reference, so reviews must be reset first. |
| Backend | The Students screen shows each student's latest essay only, and the Findings screen mixes all assignments. Both need an assignment or week dimension. `fill_demo_data.sh` hard-codes classroom 1.01 and the 1.0x essays file. |
| Frontend | Needs a classroom picker for the twins and an assignment/week filter. |
| Contracts | Mock LMS: `Submission.answers`, `Assignment.items` (lab draft). Agentic API: unchanged by this spec. |
| Compose | A `docker-compose.sim.yml` override points the agentic service at the simulator's runtime folder (see the simulator spec). |
| Team repo sync | `AgenticLab/data/synthetic` grows to a few MB of JSONL. |

## Open questions

1. **Reviewability:** the row-by-row review (§1) is manual work for Justin, about 400 rows. The rules draft
   it; budget about an hour.
2. **Family lists** (§4.1) are starting drafts. The implementer finalizes them against the reviewable catalog,
   and Justin approves the final lists.
