# Semester Simulator and Streamlit Simulation Tab: Design

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-10-26
**Depends on:** `2026-10-26-synthetic-data-v2-design.md` (data layout, dates, `CourseDirLMSClient`)

## Why

The v2 data is a semester. To demo it and to test the agentic workflow end to end, submissions must arrive the way
they would in a real class: week by week, each one triggering a review when it is graded. The simulator replays
the semester through the real trigger path: grading webhook → agentic service → review → Postgres.

## Decision: a lab simulator (option A)

Chosen 2026-10-26 over three alternatives:
- **In the team backend:** wrong layer, because in production the LMS sends grading webhooks, not SASS. It
  would also put test-only time travel into product code.
- **A mock-LMS HTTP service:** the right layer, but the most work and no owner yet.
- **Weekly sweeps only:** never exercises the webhook path.

The simulator plays the LMS's part, so it stays in the lab. Its release and trigger logic sits behind small
interfaces so it can move into a mock-LMS service later without changes to the agentic side.

**Scope of use:** demos and end-to-end runs. Accuracy evaluation keeps using the lab's direct batch reviewer,
which is cheaper and gives the same result every run.

## Non-goals

- A mock-LMS HTTP service, and any change to the agentic API.
- Due-date and scheduled triggers (`on_due_date`, cron sweeps). Only `on_grade` is simulated.
- Late, missing or resubmitted work (v2 data has none).
- A React/team-repo view. The tab lives in the lab's Streamlit app.

## 1. Components (`agentic_lab/src/agentic_lab/sim/`)

| File | Responsibility |
|---|---|
| `schedule.py` | From a course folder and its curriculum: every assignment's due date, release week, and grading-event time (the Monday 08:00 America/Chicago after the due date). Pure; no I/O beyond reading the data files. |
| `release.py` | `Releaser` Target and `FolderReleaser` Adapter. Copies one assignment's submissions, plus the course and curriculum files they need, into the runtime folder. Never copies `answer_key/`. |
| `trigger.py` | `ReviewTrigger` Target and `WebhookTrigger` Adapter. Sends one `submission_graded` event (`contracts/mock-lms-api.yaml`, `SubmissionGradedEvent`) to `POST {AGENTIC_URL}/events/submission-graded` with `X-SASS-Webhook-Secret`, and returns the `run_id`. |
| `state.py` | Reads and writes `state.json`: the simulated week, plus one record per sent event (`course_id, assignment_id, submission_id, attempt, run_id, sent_at`). Writes are atomic (temp file + rename). |
| `simulator.py` | `Simulator`: `reset`, `advance`, `run_through`, `status`. Combines the parts above; the CLI and the Streamlit tab both call it. |

The runtime folder is `agentic_lab/local/sim/` (git-ignored, `SIM_DIR` overrides). It mirrors the data layout
(`curricula/…`, `courses/<v>/…`) without `answer_key/`.

## 2. Behavior

- **Clock:** the week starts at 0 after `reset`. `advance` moves it forward by N weeks (default 1).
- **Release order:** for each week being advanced, assignments due that week are processed in due-date order.
  Each one is released (copied), then its events are sent.
- **Intervention assignments** exist only in the intervention course, so the control course simply has none
  to release.
- **Idempotency:** an event already in `state.json` is never sent again. Re-running a week sends only what is
  missing, and the agentic service separately ignores duplicate `(submission, attempt)` pairs.
- **Concurrency:** at most `SIM_CONCURRENCY` events in flight (default 4). By default `advance` returns once
  events are sent. With `wait=True` / `--wait`, it polls `GET /runs/{id}` (bearer `AGENTIC_API_TOKEN`) until each
  run is `succeeded` or `failed`, every 2 seconds, with a 30-minute limit per week.
- **Errors:** a transport error, 401 or 5xx stops the advance. The events already sent stay recorded, the week
  does not move forward, and the message names the assignment id and student hash, never content. Re-running
  `advance` resumes.
- **Reset:** clears the runtime folder and `state.json`. `--reviews` also deletes the two classrooms' review
  results (the existing `reset-reviews`, DEV/DEMO only) so the demo can be replayed from week 0.

## 3. CLI

`python -m agentic_lab simulate <command> [--course 2.00-control|2.00-intervention|both]` (default `both`)

| Command | Effect |
|---|---|
| `reset [--reviews]` | As in §2 |
| `advance [--weeks N] [--wait]` | Release and trigger the next N weeks |
| `run --through-week N [--wait]` | `reset`, then advance to week N |
| `status` | Simulated week; per assignment: released, events sent, and run status counts (queued / running / succeeded / failed), polled from `GET /runs/{id}` |

Settings come from `.env`: `AGENTIC_URL` (default `http://localhost:8000`), `WEBHOOK_SECRET`,
`AGENTIC_API_TOKEN`, `SIM_DIR`, `SIM_CONCURRENCY`.

## 4. Running the agentic service against the runtime folder

`docker-compose.sim.yml` (an override, used with `-f docker-compose.yml -f docker-compose.sim.yml`) mounts
`agentic_lab/local/sim` at `/app/data` and sets `LMS_SOURCE=coursedir`. `CourseDirLMSClient` maps course id
`classroom_<v>` to `courses/<v>/`, so one service serves both twins. Locally,
`python -m agentic serve` with `DATA_DIR=../agentic_lab/local/sim` works the same way.

## 5. Streamlit "Simulation" tab

A new tab in `agentic_lab/demo/app.py`. Its logic lives in pure helpers in `agentic_lab/sim_view.py`, which are
testable without Streamlit, following the pattern of `demo_view.py`. Findings are read from Postgres with a small
read-only query module, `agentic_lab/sim/findings_query.py`. It returns codes, counts and dates only.

- **Clock:** the simulated week, plus `Advance one week` and `Reset` buttons that call `Simulator`. A week
  slider shows the classroom "as of week N" (a view filter) without advancing.
- **Pipeline:** one row per assignment up to the selected week: type, due date, released, events sent, run
  status counts. Multiple-choice rows show `unsupported_type` skips until the agentic spec lands.
- **Classroom grid:** rows are students and columns are skill areas, each a grade band plus strand plus
  concept from the standards catalog (e.g. "3–5 · L · Grammar", "9–10 · W · Revise and Edit"). A cell counts
  the findings in that area from submissions due up to the selected week, shaded by count. Severity shading
  waits for the agentic spec, which persists severity. A side-by-side toggle shows the control and
  intervention twins, with paired students on the same row.
- **Interventions:** markers for `interventions.json` events on the week axis, and the participating students
  highlighted in the grid.
- **Ground truth (lab only):** a toggle, off by default, that overlays each cell with the answer key's planted
  level for that area and week. It is the only part of the tab that reads `answer_key/`.

## 6. Testing

- **Schedule:** a02's due date is Friday 2027-01-15 23:59 America/Chicago and its event time is Monday
  2027-01-18 08:00. Week 5 holds a09, a10, and (intervention course only) i01.
- **Release:** copies only the requested assignment's submissions; never copies `answer_key/`; the copied
  folder loads with `CourseDirLMSClient`.
- **Trigger:** against a stub service (FastAPI `TestClient`), sends the contract's event shape with the secret
  header and returns the `run_id`; a 401 raises an error naming the assignment and hash.
- **Simulator:** `advance` sends exactly one event per released submission. A second `advance` of the same week
  after a simulated crash sends only the missing ones. A failure leaves the week unchanged.
- **sim_view:** builds pipeline rows and grid cells from fixture rows; the "as of week" filter excludes later
  submissions; the ground-truth overlay is absent unless requested.
- **End to end** (marked `db`, needs Postgres and the service with `FAKE_LLM=1`): `run --through-week 1
  --wait` on the slice produces succeeded reviews for a02 and an `unsupported_type` skip for every a01
  submission.

## 7. Privacy

The simulator copies synthetic files and sends ids only. `state.json`, CLI output and the tab show ids, hashes,
codes, counts and dates, never submission text. The ground-truth toggle shows planted levels (codes), not text.
