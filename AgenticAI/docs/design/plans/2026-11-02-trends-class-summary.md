# Class Summary, Student Trends and Statistics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn saved review results into each student's status per concept, trends that beat the review's own noise,
a class summary (gaps, reteach groups by root cause, peer pairing suggestions), weekly class distributions,
snapshot tables for the team's views, a lab intervention study, and a prototype view.

**Architecture:** A new production package, `agentic/src/agentic/analytics/`, holds pure functions over small
dataclasses: timeline, status, trends, summary and pairing. These run deterministically, with no LLM and no student
text. A `ResultsReader` Target supplies evidence rows and an `AnalyticsWriter` Target saves snapshots, with
Postgres and in-memory Adapters. `analyze_classroom` and `analyze_student` orchestrate them. The service implements
`POST /trend-analyses` and triggers analyses after reviews. The lab adds an intervention study, which can also run
on fake results built from the answer key, plus a Streamlit "Class summary" tab.

**Tech Stack:** Python 3.11+ (standard library only for production analytics), psycopg 3, Flyway SQL, FastAPI;
`scipy` (lab only, for Wilcoxon); Streamlit.

**Spec:** `docs/superpowers/specs/2026-11-02-trends-class-summary-design.md`

**Prerequisite:** branch from `claude/semester-simulator-01cdb8` once that plan has finished. That branch contains
framework v2 (settings, V7, `review_run`) and data v2, and Task 10 extends its Simulation tab code. If the simulator
isn't finished, branch from `claude/agentic-framework-v2-4b0acc` and leave Task 10 until the simulator branch is
merged in, with Justin's OK.

## Global Constraints

- Production never imports `agentic_lab`. `analytics/` (the pure functions) imports no Adapter, psycopg or
  vendor SDK. Add the new Adapter modules to `test_import_rule.py`.
- No student text anywhere. Analytics read only ids, codes, levels, booleans, confidences, dates and
  `finding.condition`.
- Never score: no percentages of correctness. The status `basis` is a count string, `"<hits>/<window>"`.
- Levels: 0 Meets, 1 Approaching, 2 Developing, 3 Beginning. `concept_code(code)` = the first four `.` segments
  (a 4-segment code is its own concept).
- Snapshots are append-only: every analysis writes new rows under its own `review_run` (`run_type =
  'trend_analysis'`). The only UPDATE anywhere is the team's pairing decision on `peer_pair_suggestion`.
- Settings (teacher/admin, `review-settings.toml`) with their defaults: `attention_hits` 2, `attention_window` 3,
  `secure_hits` 3, `secure_window` 4, `trend_window` 3, `review_flip_rate` 0.10 (float, 0.01–0.35; levels run 0..3 so a monotonic run has at most 3 steps and a larger rate would switch trends off),
  `group_min_size` 2, `max_tutees` 2. The FR6/FR7 replacement is recorded in the spec §7.
- Deterministic: every sort has a total order, with ties broken by student id, then concept code.

## Review Focus

1. **Two analyses of one classroom at once** (a sweep finishing while a debounced run fires): at most one runs per
   classroom, and a request during a run queues exactly one follow-up (Task 7).
2. **A concept with zero evidence points** (only `not_evident`): no status row at all. It is not "too little
   evidence"; that label is for 1 point (Task 3).
3. **A teacher dismisses a finding after an analysis:** the next run treats it as meets, and the earlier
   snapshot stays unchanged in history (Task 2, Task 6).
4. **Superseded attempts:** a submission with `superseded_at` set, or a review that isn't `succeeded`, never
   contributes evidence (Task 6).
5. **`--as-of` before any reviewed work:** the run succeeds with empty snapshots and no errors (Task 6, Task 8).

---

### Task 1: Settings for analytics, and the `float` setting type

**Files:**
- Modify: `agentic/src/agentic/settings/base.py` (`SettingDef.type` gains `"float"`; `validate` accepts int or float
  for float, with min and max as floats), `agentic/config/review-settings.toml` (the 8 keys from Global Constraints,
  with descriptions written for teachers), `contracts/agentic-api.yaml` (setting value type includes number)
- Test: `agentic/tests/settings/test_settings_base.py`

- [ ] **Step 1: Failing tests:**
  - All 8 keys load with their defaults.
  - `review_flip_rate` accepts 0.2 and rejects 0 and 0.6.
  - `attention_hits` larger than `attention_window` is rejected by a cross-key check,
    `validate_all(defs, effective) -> list[str]`, which PUT also calls (422 naming both keys). The same check
    covers `secure_hits` larger than `secure_window`.
- [ ] **Step 2–4:** fail → implement → pass; run the settings API tests.
- [ ] **Step 5: Commit** — `"Analytics settings; float setting type; cross-key checks"`

---

### Task 2: Evidence timeline

**Files:**
- Create: `agentic/src/agentic/analytics/__init__.py`, `agentic/src/agentic/analytics/models.py`,
  `agentic/src/agentic/analytics/timeline.py`
- Test: `agentic/tests/analytics/test_timeline.py`

**Interfaces:**
- Produces:
  - `VerdictRow(student_id, classroom_id, submission_id, due_at: datetime, submitted_at: datetime, submission_type: str, standard_code: str, verdict: str, support_level: str | None, notable_strength: bool, confidence: float | None, finding_condition: str | None, overruled: bool)`
    (frozen dataclass). `overruled` is true when the verdict's finding has a `teacher_response` with stance
    `disagree` or `dismiss`.
  - `EvidencePoint(student_id, classroom_id, concept_code, submission_id, due_at, level: int, strength: bool, confidence: float | None, submission_type: str, conditions: tuple[str, ...])`.
  - `concept_code(standard_code) -> str`.
  - `build_timeline(rows: Iterable[VerdictRow]) -> dict[tuple[str, str], list[EvidencePoint]]`, keyed by
    `(student_id, concept_code)`, each list ordered by `(due_at, submitted_at, submission_id)`. Per spec §1:
    - an overruled growth verdict counts as meets;
    - the level is the max support level among growth verdicts, or 0 if every verdict in the concept is `meets`;
    - all `not_evident` gives no point;
    - `confidence` is the min over growth verdicts;
    - `strength` is any notable strength.

- [ ] **Step 1: Failing tests:**
  - meets + developing in one concept → 2;
  - all meets → 0;
  - only `not_evident` → no point;
  - an overruled beginning plus meets → 0;
  - two standards in the same concept give one point;
  - ordering by due date;
  - `concept_code("3.L.1.A.e") == "3.L.1.A"` and `concept_code("9-10.RL.1.A") == "9-10.RL.1.A"`.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Analytics: evidence timeline per student and concept"`

---

### Task 3: Status, current level, trend and the noise rule

**Files:**
- Create: `agentic/src/agentic/analytics/status.py`
- Test: `agentic/tests/analytics/test_status.py`

**Interfaces:**
- Produces:
  - `AnalyticsSettings` (frozen dataclass with the 8 values) and `from_effective(d: dict) -> AnalyticsSettings`.
  - `ConceptStatus(student_id, classroom_id, concept_code, status: Literal["needs_attention","secure","emerging","too_little_evidence"], current_level: int, basis: str, points: tuple[int, ...], trend: Literal["improving","declining","steady","unclear"])`.
  - `noise_run_length(flip_rate: float) -> int` = `ceil(log(0.05) / log(flip_rate))`.
  - `concept_status(points: list[EvidencePoint], s: AnalyticsSettings) -> ConceptStatus | None`. Zero points
    gives `None`.
    - Rules in order: `needs_attention` (≥ `attention_hits` points at level ≥ 2 among the last
      `attention_window`, basis `"k/window"`); `secure` (≥ `secure_hits` zeros among the last `secure_window`
      and any strength among them); `too_little_evidence` (fewer than 2 points); otherwise `emerging`. When a
      window is longer than the available points, use all points; the basis shows the actual denominator.
    - `current_level` = the median of the last `attention_window` levels; for an even count, take the upper
      middle (round toward more support).
    - Trend:
      - `unclear` if there are fewer than `trend_window + 1` points.
      - Otherwise compare the mean of the last `trend_window` points with the mean of up to `trend_window`
        before them.
      - Report `improving` (the mean fell) or `declining` (it rose) only if the trailing run of strictly
        decreasing (or increasing) consecutive levels is ≥ `noise_run_length(review_flip_rate)`; otherwise
        `steady`.

- [ ] **Step 1: Failing tests:**
  - Boundaries for each status with the defaults, and with `attention_hits=1`.
  - `noise_run_length(0.10) == 2` and `noise_run_length(0.30) == 3`.
  - `[3,3,3,2]` → steady (a run of 1); `[3,3,3,2,1]` → improving.
  - Zero points → `None` (Review Focus 2); 1 point → `too_little_evidence`.
  - Median rounding upward.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Analytics: status rules, current level, trends with the noise rule"`

---

### Task 4: Class summary: weekly distribution, gaps, reteach groups, pairing

**Files:**
- Create: `agentic/src/agentic/analytics/summary.py`
- Test: `agentic/tests/analytics/test_summary.py`

**Interfaces:**
- Consumes: Tasks 2–3.
- Produces:
  - `week_start(due_at: datetime) -> date`: the Monday of the due date's America/Chicago week.
  - `ClassWeek(classroom_id, concept_code, week_start, counts: tuple[int,int,int,int], too_little: int)`.
  - `weekly_distribution(timeline, s, classroom_id) -> list[ClassWeek]`: for each week from the first evidence to
    the last, each student's status as of that week's end (using only points due by then), counted by
    `current_level`. Students with `too_little_evidence` are counted in `too_little`; concepts a student has no
    points in are skipped.
  - `Gap(concept_code, students: tuple[str,...], levels: tuple[int,...], top_condition: str | None)` and
    `common_gaps(statuses, timeline) -> list[Gap]`, ordered by student count descending, then concept.
    `top_condition` = the most frequent condition among the students' latest growth points (ties alphabetical).
  - `LinkRow(student_id, submission_id, grade_concept: str, root_concept: str)`: from `finding_link` joined to
    finding standards, provided by the reader.
  - `ReteachGroup(root_concept, grade_concept, students: tuple[str, ...])` and
    `reteach_groups(statuses, links: list[LinkRow], s) -> list[ReteachGroup]`. For each needs-attention status,
    take the student's latest submission's links whose `grade_concept` equals the status concept, and choose the
    lowest-grade `root_concept`; with no link, root = the concept itself. Group by `(root_concept, grade_concept)`
    and keep groups of ≥ `group_min_size`.
  - `PairSuggestion(concept_code, tutor_id, tutee_id)` and `suggest_pairs(statuses, s) -> list[PairSuggestion]`.
    Per concept: tutors are `secure` students and tutees are `needs_attention`. Order both by student id. Each
    tutee takes the first tutor with capacity (`max_tutees`); a tutor never tutors themselves.

- [ ] **Step 1: Failing tests:**
  - Week boundaries in Chicago time (a Sunday 23:59 due date stays in its week).
  - Gaps ordering.
  - Two students sharing root `3.L.1.A` under `9-10.W.3.A` form one group; a single student is dropped.
  - A student with no links is grouped by their own concept.
  - `max_tutees=2` with 1 tutor and 3 tutees gives 2 pairs.
  - The output is deterministic under input shuffling.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Analytics: weekly distribution, gaps, reteach groups, pairing"`

---

### Task 5: Migration V8

**Files:**
- Create: `db/migrations/V8__analytics.sql`
- Modify: `db/tests/verify_schema.sql`

**Interfaces:**
- **Tables** (all FKs to `review_run`, `student` and `classroom`; no UPDATE or DELETE except where noted):
  - `concept_status(review_run_id, student_id, classroom_id, concept_code, status CHECK (4 values), current_level smallint CHECK 0..3, basis text CHECK (basis ~ '^\d+/\d+$'), points smallint[], trend CHECK (4 values), as_of timestamptz, PRIMARY KEY (review_run_id, student_id, concept_code))`.
  - `class_concept_week(review_run_id, classroom_id, concept_code, week_start date, n_level0..n_level3 integer >= 0, n_too_little integer >= 0, PRIMARY KEY (review_run_id, classroom_id, concept_code, week_start))`.
  - `reteach_group(id uuid PK, review_run_id, classroom_id, root_concept, grade_concept)` and
    `reteach_group_member(group_id, student_id, PK)`.
  - `peer_pair_suggestion(id uuid PK, classroom_id, concept_code, tutor_id, tutee_id, status text default 'suggested' CHECK (suggested|approved|rejected), decided_by text, decided_at timestamptz, UNIQUE (classroom_id, concept_code, tutor_id, tutee_id), CHECK (tutor_id <> tutee_id), CHECK ((status = 'suggested') = (decided_at IS NULL)))`.
    The team's Backend updates `status`, `decided_by` and `decided_at`.
  - `peer_pair_seen(review_run_id, pair_id, PK)`: append-only. It records which run suggested which pair, so a
    re-suggested pair keeps the teacher's earlier decision. This refines spec §5: the spec says all tables are
    snapshots, but pairs must remember decisions across runs.
- **Views** (each restricted to `review_run.run_type = 'trend_analysis' AND status = 'succeeded'`):
  - `concept_status_latest` (DISTINCT ON `(student_id, concept_code)`, newest `finished_at`);
  - `class_concept_week_latest` (DISTINCT ON `(classroom_id, concept_code, week_start)`);
  - `reteach_group_latest` (groups and members from the newest classroom-scope run per classroom; the run's
    `scope->>'scope' = 'classroom'`);
  - `peer_pair_latest` (pairs seen in that newest classroom run, with their status).
- **`verify_schema.sql`:**
  - each check rejects a bad row;
  - with two succeeded runs, the latest views return only the newer run;
  - a failed run is ignored;
  - a pair seen in two runs keeps its `approved` status.

- [ ] **Step 1:** Write the `verify_schema.sql` additions first.
- [ ] **Step 2:** Run flyway and verify against V7. Expect FAIL. (Use this worktree's own compose project and port;
  never 5432–5435. If docker is unreachable, stop and hand the commands to Justin.)
- [ ] **Step 3:** Write V8.
- [ ] **Step 4:** Rerun → PASS.
- [ ] **Step 5: Commit** — `"Migration V8: analytics snapshots, latest views, peer pair ledger"`

---

### Task 6: Reader and writer Targets, Adapters, and the orchestrator

**Files:**
- Create: `agentic/src/agentic/analytics/base.py` (Targets), `agentic/src/agentic/analytics/memory.py`,
  `agentic/src/agentic/analytics/postgres.py` (Adapters), `agentic/src/agentic/analytics/run.py`
- Modify: `agentic/src/agentic/wiring.py` (`build_analytics_reader`, `build_analytics_writer`),
  `agentic/src/agentic/results/reset.py` (delete the classroom's analytics rows and their trend runs; pair rows
  too), `agentic/tests/test_import_rule.py`
- Test: `agentic/tests/analytics/test_run.py`, `agentic/tests/analytics/test_postgres.py` (db)

**Interfaces:**
- `ResultsReader` Protocol:
  - `verdict_rows(classroom_id: str, as_of: datetime, student_id: str | None = None) -> list[VerdictRow]`: only
    `review_status = 'succeeded'`, `superseded_at IS NULL`, and assignment `due_at <= as_of`
    (Review Focus 4 and 5);
  - `link_rows(classroom_id, as_of) -> list[LinkRow]`;
  - `classroom_exists(classroom_id) -> bool`.
- `AnalyticsWriter` Protocol: `save(run: AnalysisRun, statuses, weeks, groups, pairs) -> None`, in one transaction.
  Pairs use `INSERT … ON CONFLICT (classroom_id, concept_code, tutor_id, tutee_id) DO NOTHING RETURNING id`, then
  a select of the existing id, then `peer_pair_seen`.
- `AnalysisRun(run_id: uuid, scope: Literal["classroom","student"], classroom_id, student_id: str | None, as_of, trigger)`.
  The `review_run` row is created with `run_type='trend_analysis'` and status `running`, then `succeeded` or
  `failed`.
- `analyze_classroom(reader, writer, classroom_id, as_of, settings: AnalyticsSettings, trigger) -> AnalysisSummary(statuses, groups, pairs)`
  and `analyze_student(...)`. A student scope writes `concept_status` only.
- An `InMemoryResultsReader` and an `InMemoryAnalyticsWriter` for tests and the lab.

- [ ] **Step 1: Failing tests:**
  - End to end with the in-memory Adapters on a hand-built classroom: statuses, groups and pairs as expected.
  - Student scope writes no class tables.
  - **db:**
    - rows land; the latest views show them;
    - a second run with a newly dismissed finding changes that student's status, and the first run's rows are
      unchanged (Review Focus 3);
    - a superseded attempt is ignored;
    - `as_of` before any work gives an empty, succeeded run (Review Focus 5);
    - `reset-reviews` removes the analytics rows.
- [ ] **Step 2–4:** fail → implement → pass (`-m db` on your own database).
- [ ] **Step 5: Commit** — `"Analytics reader and writer Adapters; analyze_classroom and analyze_student"`

---

### Task 7: Service: `POST /trend-analyses` and automatic runs

**Files:**
- Modify: `agentic/src/agentic/service/app.py`, `agentic/src/agentic/service/runs.py`, `contracts/agentic-api.yaml`
- Create: `agentic/src/agentic/service/analysis_scheduler.py`
- Test: `agentic/tests/service/test_trend_analyses.py`

**Interfaces:**
- `POST /trend-analyses` (bearer auth) with body `{scope: "classroom"|"student", course_id: str, user_id?: str, as_of?: datetime}`.
  The classroom is resolved by `lms_course_id`.
  - It returns 202 `TriggerAccepted` with `run_id`. 422 if the course is unknown, or if `user_id` is missing for
    student scope.
  - The run appears in `GET /runs/{id}` with `run_type="trend_analysis"`.
- `AnalysisScheduler(run_fn, delay_s=60.0, timer_factory=threading.Timer)`:
  - `request(classroom_id, trigger)` runs at most one analysis per classroom at a time. A request during a run
    sets a single "rerun" flag (Review Focus 1).
  - `debounce(classroom_id)` (re)starts a `delay_s` timer that then calls `request`.
  - After a sweep finishes, the app calls `request(classroom, "after_review")`. After each webhook review that
    succeeded, it calls `debounce(classroom)`.
  - Settings are snapshotted at run start (effective settings → `AnalyticsSettings`).
- Contract: the `/trend-analyses` request and response schemas, removing `x-status: planned` and updating the
  description. Lint with redocly.

- [ ] **Step 1: Failing tests** (fake timers, in-memory Adapters):
  - 202 and a run that succeeds; 422 for an unknown course; 422 for student scope without `user_id`.
  - Ten debounced calls within the delay give one run.
  - A request during a running analysis gives exactly one follow-up run.
  - A sweep ending triggers one analysis.
- [ ] **Step 2–4:** fail → implement → pass; lint the contract.
- [ ] **Step 5: Commit** — `"POST /trend-analyses; automatic analyses after reviews"`

---

### Task 8: CLI `analyze`

**Files:**
- Modify: `agentic/src/agentic/__main__.py`, `agentic/README.md`
- Test: `agentic/tests/test_cli.py`

**Interfaces:**
- `python -m agentic analyze --classroom <v> [--student <hash prefix>] [--as-of YYYY-MM-DD] [--no-save]`.
  `--as-of` is the end of that day, America/Chicago.
- It prints:
  - the counts per status;
  - the top 5 gaps (concept, number of students, top condition);
  - reteach groups (`root ← grade concept: n students`);
  - pair suggestions (concept: tutor → tutee, short hashes).

  `--no-save` uses an in-memory writer.
- Errors: an unknown classroom or an ambiguous student prefix → exit 2 naming it. Catch-alls print the class name.

- [ ] **Step 1: Failing tests:**
  - With in-memory Adapters monkeypatched in, the output lists the expected group.
  - `--as-of 2026-01-01` on the fixture prints zero statuses and exits 0.
  - An unknown classroom → exit 2.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"analyze CLI with --as-of"`

---

### Task 9: Lab intervention study, and fake results from the answer key

**Files:**
- Create: `agentic_lab/src/agentic_lab/analytics_lab.py` (fake results), `agentic_lab/src/agentic_lab/study.py`
- Modify: `agentic_lab/pyproject.toml` (`scipy>=1.11`), `agentic_lab/src/agentic_lab/__main__.py` (`study`)
- Test: `agentic_lab/tests/test_study.py`

**Interfaces:**
- `results_from_answer_key(data_dir, version) -> InMemoryResultsReader`. For each released submission (every
  assignment), it turns `answer_key/expected/<assignment>.jsonl` levels into `VerdictRow`s: planted standards
  → `growth_area` at the planted level; other standards the assignment evidences → `meets`. Every row has
  `confidence=None`. There are no links (no `finding_link` in the answer key). This lets the analytics and
  prototype run with no paid reviews.
- `study(reader_by_version: dict[str, ResultsReader], data_dir, twins="2.00") -> StudyReport`:
  - For each intervention in `courses/2.00-intervention/interventions.json` and each participating student,
    find the control twin by `pair_id` (from `answer_key/students.jsonl`).
  - For the intervention's family concepts (via `skill_families.json` → `concept_code`), compute the change in
    mean evidence level from the intervention week's points up to its end, to the last 3 points of the term.
  - Paired difference = intervention change − twin change.
  - Report per intervention: n pairs, the median difference, a sign-test p-value (exact binomial,
    standard library), the Wilcoxon signed-rank p-value (`scipy.stats.wilcoxon`, `zero_method="zsplit"`; `None` if
    n < 5), and the non-responder's difference separately.
  - The planted effect is computed the same way from `trajectory.jsonl`, for comparison.
- CLI: `python -m agentic_lab study --twins 2.00 [--source answer-key|db]`. It writes Markdown and JSON to
  `reports_dir` with codes and counts only.

- [ ] **Step 1: Failing tests:**
  - With answer-key results on the committed v2 data, iv2 responders show a negative median difference
    (improvement) and the non-responder shows about 0.
  - The planted and measured effects match exactly on answer-key data.
  - The sign test on 3 of 3 improving gives p = 0.25 (two-sided).
  - With n < 5, the Wilcoxon p-value is `None`.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Lab intervention study; analytics on answer-key results"`

---

### Task 10: Lab "Class summary" prototype tab

**Files:**
- Modify: `agentic_lab/demo/app.py` (tab `Class summary`), `agentic_lab/src/agentic_lab/sim_view.py` or a new
  `agentic_lab/src/agentic_lab/summary_view.py` (pure helpers)
- Test: `agentic_lab/tests/test_summary_view.py`, `agentic_lab/tests/test_demo_app.py` (extend, using AppTest)

**Interfaces:**
- Source picker: `Postgres (latest analysis)` or `Answer key (no reviews needed)`. The second uses Task 9's
  reader with an in-memory writer.
- The tab shows:
  - the status counts;
  - the gaps table (concept, students, top condition);
  - reteach groups as root-cause chains (`3.L.1.A ← 9-10.W.3.A: 7 students`);
  - pair suggestions;
  - a concepts × weeks heatmap of mean level, with an optional grouping by strand and grade band (spec open
    question 2);
  - a twin divergence chart: weekly mean level of the intervention's family concepts, control vs intervention,
    with intervention-week markers.
- Helpers are pure and return table rows and chart data. There are no Streamlit calls outside `app.py`.

- [ ] **Step 1: Failing tests:**
  - The helpers build the group chain strings and the heatmap matrix from fixture statuses.
  - The tab renders with the answer-key source and no database.
  - The divergence data has one series per classroom.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Lab Class summary tab: gaps, groups, pairs, heatmap, twin divergence"`

---

### Task 11: Docs, class diagram, team notes, real-data smoke check

**Files:**
- Modify:
  - `docs/sass_agentic_class_diagram.puml` (`StudentTrendWorkflow` becomes the built `analytics` package:
    `ResultsReader`, `AnalyticsWriter`, `AnalysisScheduler`, and the snapshot tables);
  - `agentic/README.md`;
  - `agentic_lab/README.md`;
  - `CLAUDE.md` (`analyze` and `study` commands);
  - `docs/rfcs/2026-10-26-data-v2-team-impact.md` (an "Analytics" section: V8 views, the one Backend write,
    `/trend-analyses`, and the FR6/FR7 replacement pending the team's answer on issue #14 in the team repo).

- [ ] **Step 1:** Write the docs, diagram and RFC section.
- [ ] **Step 2: Smoke check:** with the database holding the framework baseline's reviews (or the simulator's run),
  run `python -m agentic analyze --classroom 2.00-control --no-save`. Expect a non-empty status table and at least
  one reteach group. If no reviews exist in your database, run it with `--as-of` on the in-memory answer-key
  reader through the lab tab instead, and say so.
- [ ] **Step 3:** Run all suites (production, lab, `-m db`).
- [ ] **Step 4: Commit** — `"Analytics docs, diagram, RFC section"`
