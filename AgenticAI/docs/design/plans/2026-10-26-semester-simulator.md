# Semester Simulator and Simulation Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replay the v2 semester week by week: release each week's submissions into a runtime folder, send the
grading webhook so the agentic service reviews them, and show the class "as of week N" in a Streamlit tab.

**Architecture:** A lab package `agentic_lab/sim/` holds a pure schedule, a `Releaser` Target with a
`FolderReleaser` Adapter, a `ReviewTrigger` Target with a `WebhookTrigger` Adapter (httpx), atomic JSON state,
and a `Simulator` that the CLI and the Streamlit tab both call. The agentic service reads the runtime folder
through `CourseDirLMSClient` (compose override). The tab's logic is pure helpers in `sim_view.py`, fed by a
read-only Postgres query module.

**Tech Stack:** Python 3.11+, httpx, pydantic v2, psycopg 3, Streamlit, pytest, FastAPI `TestClient` (stubs).

**Spec:** `docs/superpowers/specs/2026-10-26-semester-simulator-design.md` (depends on
`2026-10-26-synthetic-data-v2-design.md`)

**Prerequisite:** the data plan (`2026-10-26-synthetic-data-v2.md`) Tasks 2–5 are merged: `agentic.coursedata`
(`CourseDir`, `due_at`, `lms_assignment_id`), `CourseDirLMSClient`, `LMS_SOURCE`, `seed_course`, and the
`unsupported_type` skip.

## Global Constraints

- Lab only: nothing under `agentic/` imports the simulator; `agentic/` is unchanged except docs.
- Never copy, serve or read `answer_key/` except in the tab's ground-truth overlay (`sim_view.ground_truth`).
- Events carry ids only (`SubmissionGradedEvent`: `metadata{event_name="submission_graded", event_time}`,
  `body{submission_id, assignment_id, course_id, user_id, attempt}`); `assignment_id` is the LMS id
  `<file id>@<version>`.
- Settings: `AGENTIC_URL` (default `http://localhost:8000`), `WEBHOOK_SECRET`, `AGENTIC_API_TOKEN`, `SIM_DIR`
  (default `agentic_lab/local/sim`), `SIM_CONCURRENCY` (default 4). Read from env or `.env` the same way
  `Settings.load` does.
- Event time: the Monday after the due date, 08:00 `America/Chicago`, sent as UTC `Z`.
- Errors name the assignment id and student hash, never content or file paths. Catch-alls print the class name.
- `--wait` polls every 2 s, with a 30-minute limit per week.

## Review Focus

1. **Service restarted mid-semester:** runs live in memory, so `GET /runs/{id}` returns 404 for old run ids.
   `status` and `--wait` must report `unknown` for those, not crash (Task 4).
2. **Clock past the last week:** `advance` beyond week 11 releases nothing, moves the clock, and says so (Task 4).
3. **Both twins at once:** `--course both` must release and send for both courses within each week before moving
   on, and the state must keep their events apart (Task 4).
4. **Runtime folder deleted by hand while `state.json` survives** (or the reverse): `advance` must not believe
   files are released when they aren't. It re-releases any assignment whose files are missing (Task 2, Task 4).
5. **Tab with Postgres down:** the Simulation tab shows a message and the pipeline from `state.json`, not a
   traceback (Task 6).

---

### Task 1: Schedule

**Files:**
- Create: `agentic_lab/src/agentic_lab/sim/__init__.py`, `agentic_lab/src/agentic_lab/sim/schedule.py`
- Test: `agentic_lab/tests/sim/test_schedule.py` (uses the data plan's committed curriculum and a course built by
  `build-course`, or the production fixture `agentic/tests/data/coursedir/`)

**Interfaces:**
- Consumes: `agentic.coursedata.CourseDir`, `due_at`, `lms_assignment_id`.
- Produces:
  - `ScheduledAssignment(file_id: str, lms_id: str, course_id: str, version: str, week: int, due_at: datetime, event_time: datetime)` (frozen)
  - `event_time_for(due: datetime) -> datetime`: the next Monday after the due date's local (Chicago) date, 08:00
    local, returned in UTC.
  - `schedule(data_dir: Path, version: str) -> list[ScheduledAssignment]` sorted by `(due_at, file_id)`.
  - `due_in_week(items, week: int) -> list[ScheduledAssignment]`.

- [ ] **Step 1: Failing tests**:
  - a02 `due_at` == 2027-01-16 05:59 UTC (Fri 2027-01-15 23:59 CST), and `event_time` == 2027-01-18 14:00 UTC
    (Mon 08:00 CST).
  - Week 4 of the intervention course == `[a07, a08, i01]` in due order; week 4 of the control course ==
    `[a07, a08]`.
  - A due date on Sunday local time still maps to the following Monday.
- [ ] **Step 2–4:** fail → implement → pass (`agentic/.venv/Scripts/python -m pytest agentic_lab/tests/sim -q`).
- [ ] **Step 5: Commit** — `"Simulator schedule: due dates and grading-event times"`

---

### Task 2: Releaser

**Files:**
- Create: `agentic_lab/src/agentic_lab/sim/release.py`
- Test: `agentic_lab/tests/sim/test_release.py`

**Interfaces:**
- Produces:
  - `Releaser` Protocol: `release(version: str, file_id: str) -> int` (rows released) and
    `is_released(version, file_id) -> bool`.
  - `FolderReleaser(data_dir: Path, sim_dir: Path)`:
    - On first use for a version, copies `courses/<v>/course.json`, `roster.jsonl`, `interventions.json`,
      the course's `assignments/`, and `curricula/<id>/` (all of it) into `sim_dir` at the same relative paths.
    - Then copies `submissions/<file_id>.jsonl`.
    - Never copies `answer_key/`.
    - `is_released` checks that the copied submissions file exists.

- [ ] **Step 1: Failing tests:**
  - Releasing a01 copies only a01's submissions.
  - `answer_key/` is absent from `sim_dir`.
  - `CourseDirLMSClient(sim_dir, v).list_submissions(...)` returns only released rows.
  - Releasing twice is a no-op (returns the same count, same bytes).
  - After deleting the copied file, `is_released` is False.
- [ ] **Step 2–4:** fail → implement (`shutil.copy2`, `copytree(dirs_exist_ok=True)`) → pass.
- [ ] **Step 5: Commit** — `"FolderReleaser: copy released submissions, never the answer key"`

---

### Task 3: Trigger and runs client

**Files:**
- Create: `agentic_lab/src/agentic_lab/sim/trigger.py`
- Test: `agentic_lab/tests/sim/test_trigger.py`

**Interfaces:**
- Produces:
  - `TriggerError(Exception)` with `assignment_id`, `student_hash`, `status: int | None`. Its message holds only
    those values.
  - `ReviewTrigger` Protocol: `send(event: GradedEvent) -> str` (run id).
  - `GradedEvent(submission_id, assignment_id, course_id, user_id, attempt, event_time: datetime)` with
    `payload() -> dict` matching the contract shape.
  - `WebhookTrigger(base_url: str, secret: str, client: httpx.Client | None = None)`:
    - POSTs `/events/submission-graded` with header `X-SASS-Webhook-Secret`.
    - On 202 → `run_id`; a response with `ignored: true` → raises `TriggerError(status=202)` with reason `mode_disabled`.
    - On transport error, 401 or ≥ 400 → `TriggerError`.
  - `RunsClient(base_url, token, client=None).get(run_id) -> dict | None`: `None` on 404 (a run lost to a
    restart). Any other error raises `TriggerError` with no ids.

- [ ] **Step 1: Failing tests** against `httpx.MockTransport`:
  - The payload equals the contract's example shape with a `Z` timestamp.
  - The secret header is sent.
  - 202 → run id; 401 → `TriggerError` whose `str()` contains the assignment id and hash, and nothing from the body.
  - `RunsClient` 404 → `None`.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"WebhookTrigger and RunsClient"`

---

### Task 4: State and `Simulator`

**Files:**
- Create: `agentic_lab/src/agentic_lab/sim/state.py`, `agentic_lab/src/agentic_lab/sim/simulator.py`,
  `agentic_lab/src/agentic_lab/sim/settings.py`
- Test: `agentic_lab/tests/sim/test_simulator.py`

**Interfaces:**
- Consumes: Tasks 1–3; `CourseDir.submissions(file_id)` to list rows to send (from the source data, filtered to
  released files).
- Produces:
  - `SimSettings(agentic_url, webhook_secret, agentic_api_token, sim_dir: Path, concurrency: int)` and
    `load_sim_settings() -> SimSettings`.
  - `SentEvent(course_id, assignment_id, submission_id, attempt, run_id, sent_at)`;
    `SimState(week: int = 0, sent: list[SentEvent] = [])`; `load_state(sim_dir) -> SimState`;
    `save_state(sim_dir, state)` (temp file plus `os.replace`).
  - `Simulator(data_dir, versions: list[str], releaser: Releaser, trigger: ReviewTrigger, runs: RunsClient | None, sim_dir: Path, concurrency: int = 4)`:
    - `reset() -> None`: empties `sim_dir` and saves week 0.
    - `advance(weeks: int = 1, wait: bool = False, progress=None) -> AdvanceReport(week, released, sent, already_sent)`.
      For each week, then each version in order, then each scheduled assignment due that week:
      1. Release, unless `is_released`.
      2. Send one event per submission row whose `(submission_id, attempt)` is not in `state.sent`, with at most
         `concurrency` in flight (`ThreadPoolExecutor`).
      3. Save the state after each assignment.

      On `TriggerError`, stop without advancing the week and re-raise. With `wait`, poll the runs sent this week
      until each is `succeeded` or `failed` (or `None` = unknown), every 2 s, up to 30 min; past the limit, raise
      `TimeoutError` naming the week.
    - `run_through(week, wait=False)` = `reset` + `advance(week)`.
    - `status() -> list[AssignmentStatus(version, file_id, week, released: bool, sent: int, queued, running, succeeded, failed, unknown)]`.

- [ ] **Step 1: Failing tests** (fake trigger records events; fake runs client):
  - Week 1 sends exactly one event per a01 and a02 row, in due order, with `event_time` from the schedule.
  - A trigger failing on the 3rd event, then a rerun of `advance` → total events = rows, no duplicates, and the
    week is unchanged until the rerun succeeds.
  - `advance(weeks=12)` from 0 ends at week 12, and weeks 12+ release nothing.
  - `--course both`: within week 4, control events come before intervention events, and i01 goes only to its
    assigned students.
  - Deleting a released file in `sim_dir` makes the next advance re-release it without resending events.
  - `status` counts `unknown` when the runs client returns `None`.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Simulator: release, trigger, idempotent state"`

---

### Task 5: CLI, reset of reviews, and the compose override

**Files:**
- Modify: `agentic_lab/src/agentic_lab/__main__.py` (`simulate` with `reset [--reviews]`, `advance [--weeks N] [--wait]`,
  `run --through-week N [--wait]`, `status`; `--course 2.00-control|2.00-intervention|both`, default `both`)
- Create: `docker-compose.sim.yml`
- Modify: `.env.example` (`AGENTIC_URL=`, `SIM_DIR=`, `SIM_CONCURRENCY=`)
- Test: `agentic_lab/tests/test_cli.py` (extend)

**Interfaces:**
- Consumes: Task 4; `agentic.results.reset.reset_reviews(conn, lms_course_id)` and `agentic.wiring.connect` for
  `--reviews`.
- Produces:
  - `docker-compose.sim.yml` overrides service `agentic`: volume `./agentic_lab/local/sim:/app/data:ro` and env
    `LMS_SOURCE=coursedir`.
  - CLI output: one line per assignment (`week 4  ela9v2-a07@2.00-control  released 18  sent 18`), and
    `status` as a table.
  - Exit 2 on a `TriggerError`, with its message; exit 1 with the class name on anything else.

- [ ] **Step 1: Failing tests:**
  - `simulate advance` with a monkeypatched `Simulator` prints the lines.
  - `simulate reset --reviews` calls `reset_reviews` once per course id (`classroom_2.00-control`,
    `classroom_2.00-intervention`) through a fake connection.
  - A `TriggerError` → exit 2, and the message holds no path.
- [ ] **Step 2–4:** fail → implement → pass. Validate the override:
  `docker compose -f docker-compose.yml -f docker-compose.sim.yml config` → exit 0.
- [ ] **Step 5: Commit** — `"simulate CLI and docker-compose.sim.yml"`

---

### Task 6: Findings query and `sim_view` helpers

**Files:**
- Create: `agentic_lab/src/agentic_lab/sim/findings_query.py`, `agentic_lab/src/agentic_lab/sim_view.py`
- Test: `agentic_lab/tests/test_sim_view.py`; `agentic_lab/tests/sim/test_findings_query.py` (marked `db`)

**Interfaces:**
- Produces:
  - `FindingCell(student_id, area: str, due_at: datetime, count: int)`.
  - `findings_by_area(conn, classroom_id: str, through: datetime) -> list[FindingCell]`: joins
    `submission → assignment` (classroom, `due_at <= through`, `review_status = 'succeeded'`) `→ finding →
    finding_standard → standard`. The area is `band(grade_min) · strand_code · concept`, with bands `3–5`, `6–8`,
    `9–10`, `11–12`. It returns counts and dates only.
  - `sim_view.week_end(start_date: date, week: int) -> datetime`: Sunday 23:59:59 Chicago of that week, in UTC.
  - `sim_view.pipeline_rows(status: list[AssignmentStatus], through_week: int) -> list[dict]`.
  - `sim_view.grid(cells: list[FindingCell], roster_pairs: list[tuple[str, str]] | None) -> tuple[list[str], list[str], dict]`
    returns (row labels, area columns, `{(row, area): count}`). With pairs, each row is `p01` holding
    `(control, intervention)` counts.
  - `sim_view.ground_truth(data_dir, version, week) -> dict[(student_hash, area), int]`: the max planted level per
    area at that week, read from `answer_key/trajectory.jsonl`. Its docstring marks it lab-only.
  - `sim_view.intervention_marks(data_dir, version) -> list[dict(week, id, kind, students)]`.

- [ ] **Step 1: Failing tests** (pure, from fixture rows):
  - `week_end` for week 1 = 2027-01-18 05:59:59 UTC.
  - The grid excludes cells after the selected week.
  - Paired rows align control and intervention by `pair_id`.
  - `ground_truth` is only called when the toggle is on: assert `sim_view` imports no answer-key code at module
    level, and only `ground_truth` touches it.
  - `findings_by_area` (db) on seeded rows returns counts per area.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Simulation view helpers and findings-by-area query"`

---

### Task 7: Streamlit "Simulation" tab

**Files:**
- Modify: `agentic_lab/demo/app.py` (third tab `Simulation`, function `render_simulation(s)`)
- Test: `agentic_lab/tests/test_demo_app.py` (extend with Streamlit `AppTest`, as the existing tests do)

**Interfaces:**
- Consumes: Tasks 4 and 6.
- Layout:
  - **Clock:** the current week, `Advance one week` and `Reset` buttons (call `Simulator`), and a week slider
    (0..state week) for "as of".
  - **Pipeline:** a table from `pipeline_rows`.
  - **Grid:** a heat table from `grid`, with a `Side by side (control | intervention)` toggle.
  - **Interventions:** markers from `intervention_marks`, with participating rows highlighted.
  - **Ground truth (lab only):** a toggle, off by default, that overlays `ground_truth`.
  - If `wiring.connect` fails, show `st.warning("Postgres is not reachable; showing the pipeline only")` and
    skip the grid.

- [ ] **Step 1: Failing tests (AppTest):**
  - The tab renders with a fake `Simulator` and no database (the warning shows, the pipeline table has rows).
  - Clicking `Advance one week` calls `advance(1)`.
  - The ground-truth toggle is off by default, and `ground_truth` is not called until it is on.
- [ ] **Step 2–4:** fail → implement → pass.
- [ ] **Step 5: Commit** — `"Streamlit Simulation tab"`

---

### Task 8: End-to-end run and docs

**Files:**
- Test: `agentic_lab/tests/sim/test_end_to_end.py` (marked `db`)
- Modify: `agentic_lab/README.md` (simulate commands, compose override, demo walkthrough), `CLAUDE.md` (one
  command block line)

- [ ] **Step 1: Write the test.** Postgres must be up with migrations applied. It:
  - runs `seed_course` on the v2 slice;
  - starts the app with `create_app` in-process (`TestClient`) with `FAKE_LLM=1`, `LMS_SOURCE=coursedir`,
    `DATA_DIR=<tmp sim_dir>` and test secrets;
  - uses a `WebhookTrigger` whose `httpx.Client` is the `TestClient`;
  - calls `Simulator.run_through(1, wait=True)` for `2.00-control`.

  Assert: every a02 submission has `review_status='succeeded'`, and every a01 run ended `succeeded` with an
  `unsupported_type` skip. Clean up with `reset_reviews`.
- [ ] **Step 2: Run it** — `pytest agentic_lab/tests/sim/test_end_to_end.py -m db -q`. Expected PASS
  (fix wiring issues rather than the assertions).
- [ ] **Step 3: Manual demo check:**
  - `docker compose -f docker-compose.yml -f docker-compose.sim.yml up -d --build agentic`
  - `python -m agentic_lab simulate run --through-week 2 --wait`
  - `python -m agentic_lab simulate status` → every non-MC assignment shows `succeeded`.
  - Then open the Streamlit tab and confirm the grid fills for weeks 1–2.
- [ ] **Step 4: Write the docs.**
- [ ] **Step 5: Commit** — `"Simulator end-to-end test and docs"`
