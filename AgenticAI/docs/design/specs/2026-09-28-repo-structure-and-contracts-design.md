# Repo Structure and Contracts: Design

- **Status:** DRAFT, local only. Will change after team feedback, before the PR.
- **Author:** Justin Keck
- **Date:** 2026-09-28
- **Scope:** the repo layout, plus contract drafts for the boundaries that the agentic workflow owns or touches. This round has no service code.

## 1. Goals

- Give the four team members a shared repo layout, so each person builds in a known place.
- Write down the interfaces between the agentic workflow and the rest of the system, early enough that people can work in parallel.
- Keep every contract a clearly marked **draft** that its eventual owner can adopt or change.

**Out of scope for this round:**
- Code for any service. The `agentic/` implementation gets its own spec and plan later.
- Anything cloud-related.
- Frontend, backend and ETL design.

## 2. Contract ownership model

Only the **agentic workflows and StateGraphs** (inside `agentic/`) are confirmed as Justin's. Every other boundary has an undecided owner. The agentic workflow is the main consumer of all of them, so Justin drafts them as **consumer-drafted proposals**.

Every contract file starts with this header:

```
Status: DRAFT · Author: Justin Keck · Owner: TBD · Last changed: YYYY-MM-DD
```

Change rules, which go in `contracts/README.md`:
- A contract changes only through a PR that edits the contract file.
- That PR tags the people on the other side of the boundary. CODEOWNERS will automate this later.
- Adding a field or endpoint is safe.
- Renaming or removing one is a breaking change, and needs advance notice to the people on the other side.

## 3. Repo layout

```
frontend/            README placeholder (React + TS, owner TBD)
backend/             README placeholder (Spring Boot, owner TBD)
agentic/             README only for now (FastAPI + LangGraph workflows/StateGraphs; Justin)
mock-lms/            README placeholder, points to contracts/mock-lms-api.yaml
db/migrations/       Flyway SQL; draft migrations for agent-touched tables
data/synthetic/      README placeholder (Data Engineer)
contracts/
  README.md          what a contract is, status legend, change rules
  conventions.md     cross-API conventions
  agentic-api.yaml   OpenAPI 3.1
  mock-lms-api.yaml  OpenAPI 3.1
docker-compose.yml   postgres (pgvector) + redis + flyway; app services commented out
.env.example
```

- **Placeholders:** the READMEs in folders Justin doesn't own give the folder's purpose and "owner TBD". They don't choose any structure or framework for the other team members.
- **Docker Compose:**
  - `flyway` runs the migrations once and exits.
  - App services depend on it, so the schema exists before anything starts.
  - Neither application service owns the schema.

## 4. Cross-API conventions (`contracts/conventions.md`)

- JSON field names are `snake_case`. That matches Canvas, Python and SQL. Spring Boot can match with a single Jackson setting.
- Timestamps are ISO 8601 in UTC, for example `2026-10-05T14:30:00Z`.
- All IDs are strings.
- Every error uses one JSON shape: `{"error": {"code": "string", "message": "string", "details": {}}}`.
- Status codes:
  - `202` means accepted for async processing.
  - `404` means not found.
  - `403` means forbidden.
  - `422` means validation failed.

## 5. Triggers and review policy

### 5.1 Principle

Every trigger reduces to one job: **review the named attempt (or the latest attempt) of submission X, unless it has already been reviewed.**

- **Idempotency key:** `(lms_submission_id, attempt)`. Each attempt is reviewed at most once, no matter how many triggers fire.
- **Why it matters:** one review is many LLM calls (planning, one call per chunk, possible sub-agents, aggregation), so duplicate reviews are expensive.

### 5.2 Submission review modes (configurable, and several can be on at once)

| Mode | Fires when | Reviews |
|---|---|---|
| `on_grade` | The LMS webhook reports a submission as graded | The graded attempt |
| `on_due_date` | A student's **effective** due date passes (`cached_due_date`, which reflects extensions) | That student's latest attempt |
| `scheduled` | An admin-defined cron schedule, e.g. `0 2 * * *` (nightly) | Latest unreviewed attempts on active assignments |

**Edge cases:**
- **Resubmission:** a resubmission is a new attempt. Earlier attempts that were already reviewed are kept, but marked `superseded_at` once a newer attempt has been reviewed. Superseded results are excluded from dashboards and trends.
- **Extension:** handled by using the per-student `cached_due_date` instead of the assignment's `due_at`.
- **Late work:**
  - It is reviewed by whichever enabled mode fires next.
  - `late` and `cached_due_date` are stored for the teacher's information only.
  - Lateness does not affect the standards analysis.
- **Excused submissions** are skipped.
- **Missing submissions** are never treated as findings. The LMS already tracks missing work.
- **Resubmitted after grading:** the graded event names its attempt. The agent fetches that attempt through `include[]=submission_history`.

### 5.3 Trend analysis (`<<planned>>`)

This is the `StudentTrendWorkflow` from the class diagram, with its scope widened to **student and classroom**.

**Input:**
- Persisted findings and observations only.
- The trend LLM **never sees student text**.
- Superseded attempts are excluded.
- Findings the teacher DISAGREED with or DISMISSED are excluded or down-weighted.

**Method:**
1. SQL first aggregates findings per standard over time.
2. The LLM then interprets that summary together with recent short reasons.

**Output:** an immutable `trend_insight`. Each analysis creates a new insight rather than editing an old one.

**Modes:**
- `after_review`: runs when a student has at least N new findings since their last analysis.
- `scheduled`: a cron schedule.
- Manual: `POST /trend-analyses`.

**Later:** trend output is a natural input for FR6 (the below-60% notifications) and FR7 (peer pairing). That connection is not designed here.

### 5.4 Policy ownership

- The agentic service owns the scheduler and the policy.
- The policy is changed through `PUT /review-policy`, which validates the cron expressions before reloading the scheduler.
- There is one system-wide policy in the MVP. Per-school or per-course overrides can be added later without breaking the contract.
- Until an admin screen exists, the defaults come from `.env`.
- **Proposed addition for the team:** an "app admin" role. The proposal defines only teacher and student. The role affects backend auth and needs a frontend admin screen.

## 6. Agentic service API (`contracts/agentic-api.yaml`)

| Method and path | Request | Response |
|---|---|---|
| `POST /events/submission-graded` | Canvas live-event shape (§7.3) plus the shared-secret header | `202 {run_id}`, or `202 {ignored: true, reason}` if `on_grade` is off |
| `POST /sweeps` | Optional `{course_id, assignment_id}` | `202 {run_id}` |
| `POST /trend-analyses` `<<planned>>` | `{student_id}` or `{course_id}` | `202 {run_id}` |
| `GET /runs/{run_id}` | none | Run status (below) |
| `GET /review-policy` | none | The policy (below) |
| `PUT /review-policy` | The policy | `200` with the policy, or `422` for an invalid cron expression |
| `GET /health` | none | `200 {status: "ok"}` |

**Run status fields:**
- `run_id`
- `run_type`: `submission_review` or `trend_analysis`
- `trigger`: `on_grade`, `on_due_date`, `scheduled`, `manual` or `after_review`
- `status`: `queued`, `running`, `succeeded` or `failed`
- `submission_count`, `completed_count`
- `skipped_count` and `skips`: a list of `{submission_id, reason}`. The reason is one of `already_reviewed`, `excused`, `not_submitted`, `unsupported_subject` or `no_standards_in_scope`.
- `error` (optional)
- `started_at`, `finished_at`

**Auth:**
- Callers send a service bearer token (`AGENTIC_API_TOKEN`).
- The webhook uses the shared secret instead.
- `/health` is open.

**Failed reviews:** a sweep also retries attempts whose earlier review failed.

**Policy shape:**
```json
{
  "submission_review": { "on_grade": true, "on_due_date": false, "schedules": ["0 2 * * *"] },
  "trend_analysis":   { "after_review": false, "min_new_findings": 3, "schedules": [] },
  "timezone": "America/Chicago"
}
```

**IDs:** every course, assignment, student and submission ID in the agentic API is the LMS's ID. `run_id` is the only ID SASS issues.

**Results:** there is no results endpoint. Spring Boot and the dashboards read observations, findings and trend insights directly from Postgres (§8).

## 7. Mock LMS API (`contracts/mock-lms-api.yaml`)

This is a Canvas-shaped subset. Paths and field names mirror Canvas, so that swapping in a real Canvas sandbox (a stretch goal) becomes a configuration change.

### 7.1 Read endpoints (used by the agent)

| Path | Notes |
|---|---|
| `GET /api/v1/courses` and `GET /api/v1/courses/{course_id}/assignments` | Lists used by unscoped sweeps |
| `GET /api/v1/courses/{course_id}` | Includes `name`, `subject`, `grade_level` (an integer from 0 to 12, where 0 = kindergarten; this sets the standards boundary, §9). These are extensions to Canvas: in real Canvas they would come from course settings or the student information system. |
| `GET /api/v1/courses/{course_id}/assignments/{assignment_id}` | Details below |
| `GET /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions` | Filter with `workflow_state`, page with `per_page` plus a `Link` header |
| `GET /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/{user_id}` | `include[]=submission_history` returns earlier attempts |

**Assignment fields:**
- `id`, `name`
- `description`: HTML, the teacher's objective and instructions. It is kept because it's a native Canvas field. **The agent does not review against it in the MVP** (see §9).
- `due_at`
- `submission_types`
- `rubric` (optional): the criteria, with descriptions and points. It has the same status as `description`: carried by the mock, but not used by the agent in the MVP.

**Submission fields:**
- `id`, `user_id`, `assignment_id`, `attempt`
- `body`: the essay text
- `submitted_at`
- `workflow_state`: `unsubmitted`, `submitted`, `graded` or `pending_review`
- `cached_due_date`, `late`, `missing`, `excused`
- `score`, `grade`

### 7.2 Simulation endpoints (Canvas-shaped; they drive the demo)

- `POST .../assignments/{assignment_id}/submissions`: a student submits, which creates a new attempt.
- `PUT .../submissions/{user_id}` with `submission[posted_grade]`: the teacher grades, which sends the webhook.

### 7.3 Webhook

The mock LMS sends `POST {AGENTIC_WEBHOOK_URL}` with the header `X-SASS-Webhook-Secret` and this body:

```json
{ "metadata": { "event_name": "submission_graded", "event_time": "..." },
  "body": { "submission_id": "...", "assignment_id": "...", "course_id": "...", "user_id": "...", "attempt": 2 } }
```

**The webhook is only a notification.** The agent uses its IDs to fetch the submission from the LMS, which is the source of truth. It never trusts grade or status fields from the event itself.

### 7.4 Auth

`Authorization: Bearer <token>`, as in Canvas, using a static token from `.env`.

## 8. Database tables (draft Flyway migrations)

**Agent-written (proposed):**
- `standard`:
  - `code` (unique), `grade` (the spreadsheet label), `grade_min`, `grade_max` (numeric; §9), `strand_code`, `strand`, `concept`, `description`, `sub_expectation`
  - `embedding vector(N)`, with **no approximate (ANN) index**. An ANN index applies the grade filter after its scan and can return too few standards; at about 539 rows an exact scan is fast.
- `submission`:
  - `lms_submission_id`, `attempt`, `assignment_id` (FK), `student_id` (FK)
  - `submitted_at`, `cached_due_date`, `late`, `superseded_at`, `chunker_version`
  - `review_status` (`in_progress`, `succeeded` or `failed`), with `reviewed_at` set exactly when the status is `succeeded`. A review claims the row, then writes all its results and marks it `succeeded` in one transaction. A failed review leaves no partial results, and a later sweep retries it by claiming the row again.
  - **No text column**
  - `UNIQUE(lms_submission_id, attempt)`
- `review_run`: the §6 run fields.
- `observation`:
  - `submission_id`, `chunk_index`, `level`, `standard_id`
  - `reason` (1 to 12 words, enforced by a database CHECK that treats tabs and newlines as whitespace)
  - `observed_at`
- `finding`: `submission_id`, `summary` (1 to 40 words, never quoting student text), `observation_count`, `created_at`.
- `finding_observation`: evidence links between findings and observations.
- `finding_standard`: which standards a finding concerns.
- `trend_insight` `<<planned>>`:
  - `scope` (`student` or `classroom`), `student_id` / `classroom_id`
  - `summary`, `window_start`, `window_end`, `created_at`
  - Linked standards
- `review_policy`: a single row containing the policy JSON.

**Owned elsewhere (the agent reads these or references them by FK):**
- `teacher`, `classroom`, `student`, `enrollment` and `assignment`, which are synced from the LMS.
- `teacher_response`, which Spring Boot writes.

**Rules:**
- Findings, observations and trend insights are never updated or deleted by the application.
- Only Flyway changes the schema. Hibernate runs with `ddl-auto=validate`. SQLAlchemy never calls `create_all()`.

**Open items to flag to the team:**
1. **Who populates the LMS-synced tables?** Proposal: one synthetic dataset seeds both the mock LMS and these tables, so their IDs match. This affects the Data Engineer.
2. **The embedding dimension `N` depends on the embedding model,** which isn't chosen yet. The draft uses a placeholder with a comment. Changing it later is cheap because there are only 539 standards to re-embed.
3. **Justin is authoring the first migrations.** The schema owner should review them before merge.
4. **The strand enum is incomplete.** The diagram's `Strand` enum (READING/WRITING/LANGUAGE) doesn't cover RL/RI/RF/SL. The draft stores `strand_code` as text, taken from the spreadsheet.

## 9. Agent context per review (informational, for the `agentic/` spec later)

**Submissions are reviewed against the Missouri Learning Standards, not against the teacher's assignment objective.**

The review state holds these items, all **in memory only**:
- The submission `body`.
- The **course** `grade_level` from the LMS. A student is held to the standards of the course they're in.
- The retrieved standards for each chunk.

Only observations, findings and run metadata are persisted.

**Standards boundary.** For a course at grade G, retrieval covers **grade G and every lower grade**. Including lower grades catches regression, for example a 7th grader still missing a grade-5 skill, which the proposal names as a core problem.

**Below-grade gaps.** A gap against a lower-grade standard is derived, not stored. It's any case where the standard's `grade_max` is below the course grade. Dashboards and trend analysis can use it to flag carried-over gaps.

**Grade bands.** The spreadsheet grades include the bands "9 to 10" and "11 to 12", so each standard stores a numeric `grade_min` and `grade_max`. A course's grade is always a single number. The rule is: a standard is in scope when its `grade_min` ≤ the course grade. For example, a grade 10 course includes the 9–10 band, and a grade 9 course also includes it.

**Grade coverage.** The corpus covers only grades 3–12. A course below grade 3 has no standards in scope, and the review returns no findings.

**Under evaluation: the assignment `description` and `rubric`.** They are not used in the MVP review. Testing will decide whether either is useful as supporting context, for example to help pick relevant standards. If one is adopted, it is still context only; the review target stays the state standards.

## 10. Environment (`.env.example`)

| Group | Variables |
|---|---|
| Database | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL` |
| Redis | `REDIS_URL` |
| Mock LMS | `LMS_BASE_URL`, `LMS_API_TOKEN` |
| Webhook | `AGENTIC_WEBHOOK_URL`, `WEBHOOK_SECRET` |
| LLM (provider-agnostic, still undecided) | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL` |
| Embeddings | `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_API_KEY`, `EMBEDDING_DIM` |
| Policy defaults | `REVIEW_ON_GRADE`, `REVIEW_ON_DUE_DATE`, `REVIEW_SCHEDULES`, `TREND_AFTER_REVIEW`, `TREND_MIN_NEW_FINDINGS`, `TREND_SCHEDULES`, `POLICY_TIMEZONE` |

## 11. Verification for this round

- Both OpenAPI files pass a linter (Redocly CLI or an equivalent).
- `docker compose up` starts postgres (with the pgvector extension) and redis, and Flyway applies the draft migrations cleanly.
- CLAUDE.md is updated for the new layout and the `contracts/` rules.
