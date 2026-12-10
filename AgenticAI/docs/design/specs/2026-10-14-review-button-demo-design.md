# "Review class" button for the MVP demo

Status: DRAFT for team discussion · Author: Justin Keck · 2026-10-14

Agentic side: built and tested (`POST /sweeps`, live progress, `reset-reviews`). Backend and frontend: proposed.

## Goal

In the MVP demo, a teacher clicks **Review class** and watches SASS review every essay in the class with
the LLM. The findings then appear on the screens already planned. This shows the whole system working
in one flow, instead of showing saved results in the app and the AI separately.

The read-only MVP (Classrooms → Students → Findings) stays as planned. This adds one button and a
progress line on top of it.

## Flow

```
Teacher clicks "Review class"
  │
  ▼
Frontend ── POST /classrooms/{id}/reviews ──► Backend (FastAPI, :8001)
                                                │ adds the secret service token
                                                ▼
                                   Agentic service (:8000)  POST /sweeps {"course_id": ...}
                                                │ answers at once: {"run_id": "..."}
                                                │
                    in the background, for each student in the class:
                      fetch the essay from the LMS → LLM reviews it → findings saved to Postgres
                      (an essay that was already reviewed is skipped)

Frontend, every few seconds: GET /reviews/{run_id} ──► Backend ──► Agentic GET /runs/{run_id}
  "Reviewing… 12 of 25"  →  when status is "succeeded", reload the Findings page
```

The frontend never calls the agentic service directly: the service token must not reach the browser.

## Who builds what

| Who | What |
|---|---|
| **Agentic (Justin)** | `POST /sweeps` (already in the contract, currently 501); live progress counts on `GET /runs/{run_id}`; a `reset-reviews` dev command for demo resets |
| **Backend (Amrit)** | `POST /classrooms/{id}/reviews` → calls `/sweeps`, returns `{run_id}`. `GET /reviews/{run_id}` → calls `/runs/{run_id}`, returns the status and counts |
| **Frontend** | A **Review class** button on the Students page, a progress line, and a refresh when the run finishes |

## Interfaces

### Agentic service (contract: `contracts/agentic-api.yaml`, unchanged shapes)

`POST /sweeps` with `Authorization: Bearer <AGENTIC_API_TOKEN>`

```json
{"course_id": "classroom_1.01"}                    // optional assignment_id narrows it further
```
→ `202 {"run_id": "…", "duplicate": false, "ignored": false, "reason": null}`

`GET /runs/{run_id}` → the run, updated as the reviews go:

```json
{"run_id": "…", "trigger": "manual", "status": "running",
 "submission_count": 25, "completed_count": 12, "skipped_count": 3,
 "skips": [{"submission_id": "sub-…", "attempt": 1, "reason": "already_reviewed"}], "error": null}
```

- Progress for the UI = `completed_count + skipped_count` of `submission_count`.
- `status` goes `queued → running → succeeded`. It is `failed` only if some reviews failed; `error` then
  says how many (for example `2 of 25 reviews failed (RuntimeError)`), and the rest are still saved.
- With no body, every class the LMS knows about is swept.

### Backend (proposed; Amrit decides the final shape)

| Endpoint | Returns |
|---|---|
| `POST /classrooms/{id}/reviews` | `{"run_id": "…"}` |
| `GET /reviews/{run_id}` | `{"status": "running", "done": 15, "total": 25}` |

## Behavior to know

- **Time:** with the real LLM, a class takes minutes, not seconds. The free tier allows about 10 calls a
  minute, and each essay needs at least one call plus a verification call. The UI should show progress
  and not wait on one request.
- **Each essay is reviewed once.** Clicking again skips essays that already have findings
  (`already_reviewed`), so a second click is harmless and fast.
- **Demo reset:** `python -m agentic reset-reviews --classroom 1.01` deletes that class's review results
  (findings, observations, submissions, runs, and teacher responses) so the button can run again. It keeps the
  standards, teacher, class and students. It is a command-line dev tool only, never an endpoint. In the
  product, findings are permanent.
- **Privacy:** essay text never reaches the backend, the frontend, or Postgres. Only findings, standard
  codes and short reasons (12 words or fewer) are saved.
- **Where essays come from:** today, the synthetic files in `AgenticLab/data/synthetic` (through the
  `JsonlLMSClient` Adapter). If we build a mock LMS service or database, the agentic service gets a new
  Adapter for it; nothing in this flow changes.

## Integration notes for the backend

What `POST /classrooms/{id}/reviews` and `GET /reviews/{run_id}` need to know about the agentic service.

**Start a review**

```bash
curl -X POST $AGENTIC_BASE_URL/sweeps   -H "Authorization: Bearer $AGENTIC_API_TOKEN" -H "Content-Type: application/json"   -d '{"course_id": "classroom_1.01"}'
# 202 {"run_id": "3f2c…", "duplicate": false, "ignored": false, "reason": null}
```

- Send the classroom's **`lms_course_id`**, not its `id`. They are equal for the seeded demo data, but the
  schema keeps them separate on purpose.
- `duplicate: true` means a review of this class is already running; the `run_id` is that run's. Show its
  progress as normal (a double click starts nothing).

**Check progress**

```bash
curl $AGENTIC_BASE_URL/runs/3f2c… -H "Authorization: Bearer $AGENTIC_API_TOKEN"
```

| Backend field | From the run |
|---|---|
| `status` | `status`: `queued`, `running`, `succeeded`, `failed` |
| `done` | `completed_count + skipped_count` |
| `total` | `submission_count` |
| `error` (optional) | `error`, e.g. `"2 of 25 reviews failed (RuntimeError)"`; the other reviews were saved |

**Errors to handle**

| Status | `error.code` | Meaning |
|---|---|---|
| 401 | `unauthorized` | `AGENTIC_API_TOKEN` differs between the backend and the agentic service (the usual setup bug) |
| 404 | `not_found` | Unknown run. Runs are kept in memory, so after the agentic service restarts, old run IDs are gone. Show "unknown or expired" |
| 422 | `unknown_course` | The LMS has no such course |

All error bodies look like `{"error": {"code": "...", "message": "..."}}`.

**Before the first review** the database needs, in order:
1. The migrations (`AgenticAI/db/migrations`, applied by Flyway: `docker compose up flyway` in `AgenticAI/`).
2. The standards: `python -m agentic load-standards` (needs an embedding key; with `FAKE_LLM=1` it uses
   fake embeddings, which is fine for the default full-list review).
3. The teacher, classroom, students, enrollments and assignment: `python -m agentic seed-demo --classroom 1.01`, or the
   backend's own import. Reviews are saved against these rows, matched by their LMS IDs
   (`lms_course_id`, `lms_assignment_id`, `lms_user_id`). A student who isn't in the database makes that
   review fail.

**Listing a class's students:** use `enrollment`, joined to `submission` only for review status and finding
counts. A `submission` row exists only once that essay's review is saved, so a list built from submissions is
empty before the first review and after `reset-reviews` (which keeps enrollments).

The agentic service reads essays from `DATA_DIR` (`AgenticLab/data/synthetic`) and never writes essay text
to the database.

## Demo script

1. Before the demo: `reset-reviews --classroom 1.01`, then start Postgres, the agentic service, the
   backend and the frontend.
2. Classrooms page → Classroom 1.01 → Students page (no findings yet).
3. Click **Review class** and narrate while the progress line counts up.
4. When it finishes, open a student's Findings page: standards, short reasons, paragraph numbers.

Backup: run the review the night before and skip the reset, in case of no network or quota problems.

## Out of scope

Scheduled and due-date reviews, reviewing a single student from the UI, cancelling a run, and trend analysis.

## Open questions

1. Amrit's JSON import script: which tables does it write, and does it store essay text? If it's a mock LMS
   database, it should stay separate from the `sass` database (SASS never stores essay text).
2. Is the button on the Students page OK, or should it be on the Classrooms page?
3. Real LLM or fake models for the demo? Fake models are instant and need no keys, but every student gets
   the same placeholder findings.
