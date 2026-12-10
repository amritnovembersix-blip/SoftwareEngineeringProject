# Repo Structure and Contracts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the shared repo layout, the draft OpenAPI contracts for the agentic service and the mock LMS, the draft Flyway schema, and a Docker Compose setup for the data tier (Postgres with pgvector, Redis, Flyway).

**Architecture:** Contracts live in `contracts/` as OpenAPI 3.1 YAML, linted with Redocly. The schema is plain SQL under `db/migrations/`, applied by a one-shot Flyway container. A SQL test script in `db/tests/` checks the schema's invariants inside a rolled-back transaction. Folders owned by other team members get only a README placeholder.

**Tech Stack:** OpenAPI 3.1, Redocly CLI (through `npx`), PostgreSQL 16 with pgvector (`pgvector/pgvector:pg16`), Flyway 10 (`flyway/flyway:10`), Redis 7 (`redis:7-alpine`), Docker Compose v2.

**Spec:** `docs/superpowers/specs/2026-09-28-repo-structure-and-contracts-design.md`

**Branch:** `feature/repo-structure-and-contracts` (already checked out). Do not push. The PR happens after team feedback.

**Prerequisite:** Docker Desktop must be installed for Task 4. It is **not installed** on the author's machine as of 2026-09-28. If `docker compose version` fails when Task 4 starts, stop and ask the user to install Docker Desktop. Do not skip the schema tests.

## Global Constraints

- Every contract file starts with: `Status: DRAFT · Author: Justin Keck · Owner: TBD · Last changed: 2026-09-28`
- JSON field names are `snake_case`. Timestamps are ISO 8601 UTC. All IDs in APIs are strings. Enum values are lowercase `snake_case`.
- Error body: `{"error": {"code": "string", "message": "string", "details": {}}}`
- There is no cloud or AWS content anywhere.
- No table has a column for student submission text. Student text lives only in agent memory during a run.
- Findings, observations and trend insights are never updated or deleted by the application.
- Only Flyway changes the schema. Hibernate uses `ddl-auto=validate`. SQLAlchemy never calls `create_all()`.
- Standards scope for a course at grade G: every standard with `grade_min <= G`. The corpus covers grades 3–12, with bands "9 to 10" and "11 to 12".
- The embedding dimension placeholder is `768`. It must match `EMBEDDING_DIM` in `.env.example`.
- Folders the author doesn't own (`frontend/`, `backend/`, `mock-lms/`, `data/synthetic/`) get only a README. No framework or structure choices are made there.
- Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`

## Review Focus

1. **Resubmission:** a second attempt of the same LMS submission must be storable while attempt 1 exists, but the same attempt twice must be rejected. Pinned in Task 4 (schema test, section 2).
2. **Grade-band edges:** a grade 9 course includes the "9 to 10" band, excludes "11 to 12", and includes every lower grade. A grade 2 course gets no standards at all. Pinned in Task 4 (section 6).
3. **The observation reason's 12-word limit:** 12 words with surrounding whitespace is accepted, 13 words is rejected, and an empty or whitespace-only reason is rejected. Pinned in Task 4 (section 4).
4. **Evidence links:** one observation linked as evidence to two different findings must be rejected (per the class diagram, `Finding 0..1 -- 1..* Observation`). Pinned in Task 4 (section 5).
5. **Scope target:** a trend insight whose scope doesn't match its target (student scope without a student, or a classroom scope that also names a student) must be rejected. Pinned in Task 4 (section 7).

---

## File Structure

| Path | Responsibility |
|---|---|
| `frontend/README.md`, `backend/README.md`, `mock-lms/README.md`, `data/synthetic/README.md` | Placeholders: purpose, owner TBD, links to related contracts |
| `agentic/README.md` | What the agentic service is, and what it owns (workflows/StateGraphs) |
| `contracts/README.md` | What a contract is, the status legend, change rules, how to lint |
| `contracts/conventions.md` | Conventions shared by all APIs |
| `contracts/mock-lms-api.yaml` | OpenAPI for the Canvas-shaped mock LMS, including the outbound webhook |
| `contracts/agentic-api.yaml` | OpenAPI for the agentic service (events, sweeps, runs, policy) |
| `db/migrations/V1__extensions.sql` | pgvector extension |
| `db/migrations/V2__lms_synced_tables.sql` | Minimal **stub** tables owned elsewhere, needed for foreign keys |
| `db/migrations/V3__standard.sql` | Standards corpus table, embedding column, the `standards_in_scope()` function |
| `db/migrations/V4__review_tables.sql` | review_run, submission, observation, finding, links, teacher_response stub |
| `db/migrations/V5__trend_and_policy.sql` | trend_insight (planned), review_policy |
| `db/tests/verify_schema.sql` | Schema invariant tests, run in a rolled-back transaction |
| `docker-compose.yml` | postgres, redis, flyway. App services are commented out |
| `.env.example` | Every environment variable from spec §10, plus `POSTGRES_PORT` and `AGENTIC_API_TOKEN` |
| `CLAUDE.md` | Updated: layout, contracts rules, how to run the data tier, review scope |

---

### Task 1: Repo skeleton, contract rules and conventions

**Files:**
- Create: `frontend/README.md`, `backend/README.md`, `mock-lms/README.md`, `data/synthetic/README.md`, `agentic/README.md`
- Create: `contracts/README.md`, `contracts/conventions.md`

**Interfaces:**
- Consumes: nothing
- Produces: the directory layout, plus the conventions that Tasks 2–3 reference (error shape, casing, status codes)

- [ ] **Step 1: Create the placeholder READMEs**

`frontend/README.md`:
```markdown
# frontend/

React + TypeScript single-page app: teacher and student dashboards, notifications,
meeting scheduling, peer-pairing approval.

**Owner:** TBD · **Status:** placeholder — no structure chosen yet; the owner decides.

Reads review results via the backend (Spring Boot), which reads them from Postgres.
See `contracts/conventions.md` for JSON conventions.
```

`backend/README.md`:
```markdown
# backend/

Spring Boot (Java) service: authentication (Spring Security), role-based access control,
CRUD for tests/surveys/grades, teacher responses to findings.

**Owner:** TBD · **Status:** placeholder — no structure chosen yet; the owner decides.

Notes for the owner (proposals, see `docs/superpowers/specs/2026-09-28-repo-structure-and-contracts-design.md`):
- Schema is owned by Flyway (`db/migrations/`). Use `spring.jpa.hibernate.ddl-auto=validate`.
- JSON is `snake_case`: `spring.jackson.property-naming-strategy=SNAKE_CASE`.
- Review results (observations, findings, trend insights) are read directly from Postgres.
- The review policy is changed through the agentic API (`PUT /review-policy`), not by writing the table.
- Proposed new role: **app admin** (sets the review policy).
```

`mock-lms/README.md`:
```markdown
# mock-lms/

A Canvas-shaped mock LMS serving synthetic courses, assignments, and submissions,
and sending a `submission_graded` webhook to the agentic service when a submission is graded.

**Owner:** TBD · **Status:** placeholder — implementation not started.

The contract is `contracts/mock-lms-api.yaml` (draft). Paths and field names mirror Canvas so a
real Canvas sandbox can replace this service by configuration.
```

`data/synthetic/README.md`:
```markdown
# data/synthetic/

Synthetic dataset (courses, students, enrollments, assignments, essay submissions).

**Owner:** TBD (Data Engineer) · **Status:** placeholder.

Proposal: one dataset seeds **both** the mock LMS and the SASS LMS-synced tables
(`teacher`, `classroom`, `student`, `enrollment`, `assignment`) so IDs line up.
Never commit real student data.
```

`agentic/README.md`:
```markdown
# agentic/

FastAPI + LangGraph service: agentic review of student submissions against the
Missouri Learning Standards (ELA MVP), and planned student/classroom trend analysis.

**Owner:** Justin Keck (agentic workflows and StateGraphs).

- API contract: `contracts/agentic-api.yaml`
- Design: `docs/superpowers/specs/2026-09-28-repo-structure-and-contracts-design.md`
- Class diagram: `docs/sass_agentic_class_diagram.puml`

Status: not yet implemented — the service gets its own spec and plan.
```

- [ ] **Step 2: Create `contracts/README.md`**

```markdown
# contracts/

A **contract** is the written agreement for a boundary between two parts of the system:
the endpoints, the request and response fields, and the errors. Both sides build against the
contract, so work can proceed in parallel.

## Files

| File | Boundary |
|---|---|
| `conventions.md` | Rules shared by every API |
| `agentic-api.yaml` | Callers (mock LMS webhook, backend, admins) → agentic service |
| `mock-lms-api.yaml` | Agentic service → mock LMS (Canvas-shaped), plus the outbound webhook |
| `../db/migrations/` | Everyone → Postgres (the schema is a contract too) |

## Status legend

Every contract starts with `Status: … · Author: … · Owner: … · Last changed: …`.

- **DRAFT**: proposed. Written by the consumer. May change freely after discussion.
- **ADOPTED**: the owner has accepted it. Changes follow the rules below.
- Items marked `planned` (`x-status: planned` in OpenAPI) are designed but not yet built.

## Change rules

1. Contracts change only through a PR that edits the contract file.
2. The PR tags the people on the other side of the boundary.
3. **Adding** an optional field or a new endpoint is safe.
4. **Renaming or removing** anything is breaking. Warn the other side before merging.
5. Update `Last changed:` in the file header.

## Lint

```bash
npx --yes @redocly/cli@1 lint contracts/agentic-api.yaml contracts/mock-lms-api.yaml
```
```

- [ ] **Step 3: Create `contracts/conventions.md`**

```markdown
# API Conventions

Status: DRAFT · Author: Justin Keck · Owner: TBD · Last changed: 2026-09-28

These apply to every HTTP API in SASS unless a contract says otherwise.

## Naming

- JSON field names: `snake_case` (e.g. `submission_id`, `cached_due_date`).
  Matches Canvas, Python, and SQL. Spring Boot: `spring.jackson.property-naming-strategy=SNAKE_CASE`.
- Enum values: lowercase `snake_case` (e.g. `on_grade`, `submission_review`).
- URL paths: lowercase, hyphen-separated (e.g. `/review-policy`), except where mirroring Canvas.

## Types

- **IDs are strings** in JSON, even when numeric in the source system.
- **Timestamps** are ISO 8601 in UTC with a `Z` suffix: `2026-10-05T14:30:00Z`.
- **Dates** without a time are `YYYY-MM-DD`.
- A missing optional value is `null`, not an empty string.

## Status codes

| Code | Meaning |
|---|---|
| `200` | OK |
| `202` | Accepted for asynchronous processing. The body includes a `run_id` to poll |
| `401` | Missing or invalid credentials |
| `403` | Authenticated but not allowed (e.g. a student accessing another student's data) |
| `404` | Not found |
| `422` | Validation failed |

## Errors

Every non-2xx response uses this body:

```json
{
  "error": {
    "code": "invalid_cron",
    "message": "Human-readable explanation",
    "details": {}
  }
}
```

- `code`: stable, machine-readable, lowercase `snake_case`.
- `message`: for humans. It may change.
- `details`: optional structured context (e.g. which field failed).

## Pagination (Canvas-shaped APIs)

- `per_page` (default 10, max 100) and `page` (1-based) query parameters.
- The next and previous pages are given in the `Link` response header (`rel="next"`, `rel="prev"`), as Canvas does.
```

- [ ] **Step 4: Verify the layout**

Run: `git status --short`
Expected: the seven new files listed as untracked (`??`): the five READMEs, plus `contracts/README.md` and `contracts/conventions.md`.

- [ ] **Step 5: Commit**

```bash
git add frontend backend mock-lms data agentic contracts
git commit -m "Add repo skeleton, contract rules, and API conventions

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Mock LMS contract (`contracts/mock-lms-api.yaml`)

**Files:**
- Create: `contracts/mock-lms-api.yaml`

**Interfaces:**
- Consumes: the conventions from Task 1 (error shape, pagination)
- Produces: the schemas `Course` (`id`, `name`, `course_code`, `subject`, `grade_level`), `Assignment` (`id`, `course_id`, `name`, `description`, `due_at`, `submission_types`, `rubric`), `Submission` (`id`, `user_id`, `assignment_id`, `attempt`, `body`, `submitted_at`, `workflow_state`, `cached_due_date`, `late`, `missing`, `excused`, `score`, `grade`), and the webhook event `SubmissionGradedEvent` (`metadata.event_name`, `metadata.event_time`, `body.submission_id`, `body.assignment_id`, `body.course_id`, `body.user_id`, `body.attempt`). Task 3 references the webhook event shape.

- [ ] **Step 1: Run the linter on the missing file to confirm the check works**

Run: `npx --yes @redocly/cli@1 lint contracts/mock-lms-api.yaml`
Expected: FAIL (non-zero exit) with an error that the file doesn't exist.

- [ ] **Step 2: Write the contract**

`contracts/mock-lms-api.yaml`:
```yaml
openapi: 3.1.0
info:
  title: SASS Mock LMS API (Canvas-shaped subset)
  version: 0.1.0-draft
  description: |
    Status: DRAFT · Author: Justin Keck · Owner: TBD · Last changed: 2026-09-28

    A mock LMS serving synthetic data. Paths and field names mirror the Canvas REST API
    so that a real Canvas sandbox can replace this service through configuration
    (`LMS_BASE_URL`, `LMS_API_TOKEN`).

    Differences from Canvas:
    - IDs are always strings (Canvas returns them as strings only with the
      `application/json+canvas-string-ids` Accept header).
    - Errors use the SASS error shape (`contracts/conventions.md`), not Canvas's `errors` array.
    - `Course.subject` and `Course.grade_level` are SASS extensions. In real Canvas they would
      come from course settings or the student information system (SIS).
    - The submission list endpoint accepts a `workflow_state` filter (Canvas offers this only
      on the multi-assignment endpoint).

    Privacy: this service holds synthetic student text (`Submission.body`). SASS itself
    never stores it; the agentic service reads it at review time only.
servers:
  - url: http://localhost:8090
    description: Local mock LMS (docker compose)
security:
  - canvasToken: []
paths:
  /api/v1/courses:
    get:
      operationId: listCourses
      summary: List courses
      parameters:
        - $ref: '#/components/parameters/PerPage'
        - $ref: '#/components/parameters/Page'
      responses:
        '200':
          description: Courses, paginated through the Link header.
          headers:
            Link:
              $ref: '#/components/headers/Link'
          content:
            application/json:
              schema:
                type: array
                items:
                  $ref: '#/components/schemas/Course'
        '401':
          $ref: '#/components/responses/Unauthorized'
  /api/v1/courses/{course_id}:
    get:
      operationId: getCourse
      summary: Get a course
      parameters:
        - $ref: '#/components/parameters/CourseId'
      responses:
        '200':
          description: The course.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Course'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
  /api/v1/courses/{course_id}/assignments:
    get:
      operationId: listAssignments
      summary: List a course's assignments
      parameters:
        - $ref: '#/components/parameters/CourseId'
        - $ref: '#/components/parameters/PerPage'
        - $ref: '#/components/parameters/Page'
      responses:
        '200':
          description: Assignments, paginated through the Link header.
          headers:
            Link:
              $ref: '#/components/headers/Link'
          content:
            application/json:
              schema:
                type: array
                items:
                  $ref: '#/components/schemas/Assignment'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
  /api/v1/courses/{course_id}/assignments/{assignment_id}:
    get:
      operationId: getAssignment
      summary: Get an assignment
      parameters:
        - $ref: '#/components/parameters/CourseId'
        - $ref: '#/components/parameters/AssignmentId'
      responses:
        '200':
          description: The assignment.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Assignment'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
  /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions:
    get:
      operationId: listSubmissions
      summary: List an assignment's submissions (latest attempt per student)
      description: Used by sweeps. Returns one entry per student, showing their latest attempt.
      parameters:
        - $ref: '#/components/parameters/CourseId'
        - $ref: '#/components/parameters/AssignmentId'
        - name: workflow_state
          in: query
          required: false
          description: Filter by state (SASS extension). Repeatable.
          schema:
            type: array
            items:
              $ref: '#/components/schemas/WorkflowState'
          style: form
          explode: true
        - $ref: '#/components/parameters/PerPage'
        - $ref: '#/components/parameters/Page'
      responses:
        '200':
          description: Submissions, paginated through the Link header.
          headers:
            Link:
              $ref: '#/components/headers/Link'
          content:
            application/json:
              schema:
                type: array
                items:
                  $ref: '#/components/schemas/Submission'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
    post:
      operationId: submitAssignment
      summary: Submit an assignment as a student (simulation; creates a new attempt)
      description: |
        Mirrors Canvas's student submission endpoint. The acting student is identified with
        Canvas's masquerade parameter `as_user_id`. Each call creates the next `attempt`.
      parameters:
        - $ref: '#/components/parameters/CourseId'
        - $ref: '#/components/parameters/AssignmentId'
        - name: as_user_id
          in: query
          required: true
          description: The student submitting (Canvas masquerading).
          schema:
            type: string
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/SubmitRequest'
      responses:
        '201':
          description: The new attempt.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Submission'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
        '422':
          $ref: '#/components/responses/ValidationFailed'
  /api/v1/courses/{course_id}/assignments/{assignment_id}/submissions/{user_id}:
    get:
      operationId: getSubmission
      summary: Get a student's submission for an assignment
      description: |
        Returns the latest attempt. With `include[]=submission_history`, it also returns every
        attempt in `submission_history`, oldest first. The agent uses this to fetch a specific
        graded attempt after the student has resubmitted.
      parameters:
        - $ref: '#/components/parameters/CourseId'
        - $ref: '#/components/parameters/AssignmentId'
        - $ref: '#/components/parameters/UserId'
        - name: include[]
          in: query
          required: false
          schema:
            type: array
            items:
              type: string
              enum: [submission_history]
          style: form
          explode: true
      responses:
        '200':
          description: The submission.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/SubmissionWithHistory'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
    put:
      operationId: gradeSubmission
      summary: Grade a submission as the teacher (simulation; sends the webhook)
      description: |
        Mirrors Canvas's grading endpoint. Grades the latest attempt, sets `workflow_state` to
        `graded`, then POSTs a `submission_graded` event to `AGENTIC_WEBHOOK_URL`
        (see `webhooks.submission_graded`). Re-grading the same attempt sends the event again;
        the agentic service treats it as a duplicate.
      parameters:
        - $ref: '#/components/parameters/CourseId'
        - $ref: '#/components/parameters/AssignmentId'
        - $ref: '#/components/parameters/UserId'
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/GradeRequest'
      responses:
        '200':
          description: The graded submission.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Submission'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
        '422':
          $ref: '#/components/responses/ValidationFailed'
webhooks:
  submission_graded:
    post:
      operationId: submissionGradedWebhook
      summary: Sent by the mock LMS to AGENTIC_WEBHOOK_URL when a submission is graded
      description: |
        This is a notification only. Receivers must fetch the submission from the LMS (the source
        of truth) and must not trust grade or state fields from the event.
        The shared secret is sent in `X-SASS-Webhook-Secret` (value: `WEBHOOK_SECRET`).
      security: []
      parameters:
        - name: X-SASS-Webhook-Secret
          in: header
          required: true
          schema:
            type: string
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/SubmissionGradedEvent'
      responses:
        '202':
          description: The receiver accepted the event.
components:
  securitySchemes:
    canvasToken:
      type: http
      scheme: bearer
      description: Static token from `LMS_API_TOKEN` (the same scheme as a Canvas access token).
  parameters:
    CourseId:
      name: course_id
      in: path
      required: true
      schema:
        type: string
    AssignmentId:
      name: assignment_id
      in: path
      required: true
      schema:
        type: string
    UserId:
      name: user_id
      in: path
      required: true
      description: The student's LMS user ID.
      schema:
        type: string
    PerPage:
      name: per_page
      in: query
      required: false
      schema:
        type: integer
        minimum: 1
        maximum: 100
        default: 10
    Page:
      name: page
      in: query
      required: false
      schema:
        type: integer
        minimum: 1
        default: 1
  headers:
    Link:
      description: Canvas-style pagination links (rel="next", rel="prev", rel="first", rel="last").
      schema:
        type: string
  responses:
    Unauthorized:
      description: Missing or invalid bearer token.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    NotFound:
      description: The resource doesn't exist.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    ValidationFailed:
      description: The request body is invalid.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
  schemas:
    Error:
      type: object
      required: [error]
      properties:
        error:
          type: object
          required: [code, message]
          properties:
            code:
              type: string
            message:
              type: string
            details:
              type: object
    WorkflowState:
      type: string
      enum: [unsubmitted, submitted, graded, pending_review]
    Course:
      type: object
      required: [id, name, subject, grade_level]
      properties:
        id:
          type: string
        name:
          type: string
          examples: [ELA 7 - Period 3]
        course_code:
          type: string
        subject:
          type: string
          enum: [ela, math]
          description: SASS extension.
        grade_level:
          type: integer
          minimum: 0
          maximum: 12
          description: |
            SASS extension. The grade whose standards the course's students are held to.
            Standards in scope are this grade and every lower grade.
            0 means kindergarten. The MLS ELA corpus covers grades 3–12.
    RubricCriterion:
      type: object
      required: [id, description, points]
      properties:
        id:
          type: string
        description:
          type: string
        long_description:
          type: [string, 'null']
        points:
          type: number
    Assignment:
      type: object
      required: [id, course_id, name, submission_types]
      properties:
        id:
          type: string
        course_id:
          type: string
        name:
          type: string
        description:
          type: [string, 'null']
          description: |
            HTML. The teacher's objective and instructions. Under evaluation: the agent does
            NOT review against it in the MVP (submissions are reviewed against state standards).
        due_at:
          type: [string, 'null']
          format: date-time
          description: The class due date. Per-student extensions appear in Submission.cached_due_date.
        submission_types:
          type: array
          items:
            type: string
            enum: [online_text_entry, online_quiz]
        rubric:
          type: [array, 'null']
          description: Optional. Under evaluation, like `description`.
          items:
            $ref: '#/components/schemas/RubricCriterion'
    Submission:
      type: object
      required: [id, user_id, assignment_id, attempt, workflow_state, late, missing, excused]
      properties:
        id:
          type: string
          description: Stable across attempts (as in Canvas). An attempt is identified by (id, attempt).
        user_id:
          type: string
        assignment_id:
          type: string
        attempt:
          type: [integer, 'null']
          minimum: 1
          description: null while unsubmitted. Increments on each resubmission.
        body:
          type: [string, 'null']
          description: HTML essay text for online_text_entry. Synthetic data only.
        submitted_at:
          type: [string, 'null']
          format: date-time
        workflow_state:
          $ref: '#/components/schemas/WorkflowState'
        cached_due_date:
          type: [string, 'null']
          format: date-time
          description: This student's effective due date (reflects extensions/overrides).
        late:
          type: boolean
        missing:
          type: boolean
        excused:
          type: boolean
          description: Excused submissions are skipped by the agent.
        score:
          type: [number, 'null']
        grade:
          type: [string, 'null']
    SubmissionWithHistory:
      allOf:
        - $ref: '#/components/schemas/Submission'
        - type: object
          properties:
            submission_history:
              type: array
              description: Present only with include[]=submission_history. Oldest attempt first.
              items:
                $ref: '#/components/schemas/Submission'
    SubmitRequest:
      type: object
      required: [submission]
      properties:
        submission:
          type: object
          required: [submission_type, body]
          properties:
            submission_type:
              type: string
              enum: [online_text_entry]
            body:
              type: string
              minLength: 1
    GradeRequest:
      type: object
      required: [submission]
      properties:
        submission:
          type: object
          required: [posted_grade]
          properties:
            posted_grade:
              type: string
              description: A score ("87"), percentage ("87%"), or letter grade ("B+"), as in Canvas.
    SubmissionGradedEvent:
      type: object
      required: [metadata, body]
      properties:
        metadata:
          type: object
          required: [event_name, event_time]
          properties:
            event_name:
              type: string
              const: submission_graded
            event_time:
              type: string
              format: date-time
        body:
          type: object
          required: [submission_id, assignment_id, course_id, user_id, attempt]
          properties:
            submission_id:
              type: string
            assignment_id:
              type: string
            course_id:
              type: string
            user_id:
              type: string
            attempt:
              type: integer
              minimum: 1
```

- [ ] **Step 3: Lint**

Run: `npx --yes @redocly/cli@1 lint contracts/mock-lms-api.yaml`
Expected: exit code 0 and the message "Woohoo! Your API description is valid." Warnings such as `info-license` are acceptable. Fix any **errors** before continuing.

- [ ] **Step 4: Commit**

```bash
git add contracts/mock-lms-api.yaml
git commit -m "Add draft Canvas-shaped mock LMS contract

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Agentic service contract (`contracts/agentic-api.yaml`)

**Files:**
- Create: `contracts/agentic-api.yaml`

**Interfaces:**
- Consumes: `SubmissionGradedEvent` from Task 2 (same shape, redefined locally so each contract stands alone)
- Produces: the schemas `TriggerAccepted` (`run_id`, `duplicate`, `ignored`, `reason`), `Run` (`run_id`, `run_type`, `trigger`, `status`, `submission_count`, `completed_count`, `skipped_count`, `skips`, `error`, `created_at`, `started_at`, `finished_at`), and `ReviewPolicy` (`submission_review.on_grade`, `submission_review.on_due_date`, `submission_review.schedules`, `trend_analysis.after_review`, `trend_analysis.min_new_findings`, `trend_analysis.schedules`, `timezone`). Task 4's `review_run` table mirrors `Run`.

- [ ] **Step 1: Confirm the lint fails without the file**

Run: `npx --yes @redocly/cli@1 lint contracts/agentic-api.yaml`
Expected: FAIL (non-zero exit), because the file doesn't exist.

- [ ] **Step 2: Write the contract**

`contracts/agentic-api.yaml`:
```yaml
openapi: 3.1.0
info:
  title: SASS Agentic Service API
  version: 0.1.0-draft
  description: |
    Status: DRAFT · Author: Justin Keck · Owner: TBD · Last changed: 2026-09-28

    Starts agentic reviews of student submissions against the Missouri Learning Standards,
    reports run status, and manages the review policy.

    - Every trigger reduces to the same job: review a submission attempt unless it has already
      been reviewed. The idempotency key is (lms_submission_id, attempt).
    - Results (observations, findings, trend insights) are NOT served here. Consumers read
      them from Postgres (see db/migrations/).
    - Work is asynchronous: triggers return 202 with a run_id to poll.
servers:
  - url: http://localhost:8000
    description: Local agentic service (docker compose)
security:
  - serviceToken: []
paths:
  /events/submission-graded:
    post:
      operationId: submissionGraded
      summary: Receive the LMS submission_graded webhook (on_grade mode)
      description: |
        - If `on_grade` is disabled, the event is acknowledged and ignored
          (`ignored: true`, `reason: mode_disabled`).
        - If this (submission_id, attempt) was already reviewed or is being reviewed, the
          existing run is returned with `duplicate: true` (LMS webhooks may be delivered more
          than once, and re-grades send the event again).
        - The event is a notification only. The service fetches the attempt from the LMS and
          ignores any grade or state data in the event.
      security:
        - webhookSecret: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/SubmissionGradedEvent'
      responses:
        '202':
          description: Accepted, duplicate, or ignored.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/TriggerAccepted'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '422':
          $ref: '#/components/responses/ValidationFailed'
  /sweeps:
    post:
      operationId: startSweep
      summary: Review every eligible submission not yet reviewed (manual or catch-up)
      description: |
        Reviews the latest attempt of each submitted, non-excused submission in scope that has
        not been reviewed, including attempts whose earlier review failed.
        With no body, the scope is every assignment in every active course.
        Safe to repeat: already-reviewed attempts are skipped.
      requestBody:
        required: false
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/SweepRequest'
      responses:
        '202':
          description: Sweep started.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/TriggerAccepted'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '422':
          $ref: '#/components/responses/ValidationFailed'
  /trend-analyses:
    post:
      operationId: startTrendAnalysis
      summary: Start a trend analysis for a student or a classroom (planned)
      x-status: planned
      description: |
        PLANNED. Analyses persisted findings (never student text) and writes an immutable
        trend_insight. Superseded attempts are excluded. Findings a teacher disagreed with or
        dismissed are excluded or down-weighted.
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/TrendAnalysisRequest'
      responses:
        '202':
          description: Analysis started.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/TriggerAccepted'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '422':
          $ref: '#/components/responses/ValidationFailed'
  /runs/{run_id}:
    get:
      operationId: getRun
      summary: Get the status of a run
      parameters:
        - name: run_id
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: The run.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Run'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '404':
          $ref: '#/components/responses/NotFound'
  /review-policy:
    get:
      operationId: getReviewPolicy
      summary: Get the system-wide review policy
      responses:
        '200':
          description: The current policy.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ReviewPolicy'
        '401':
          $ref: '#/components/responses/Unauthorized'
    put:
      operationId: putReviewPolicy
      summary: Replace the review policy (app admin)
      description: |
        Validates every cron expression and the timezone, then reloads the scheduler.
        Invalid input returns 422 (error codes `invalid_cron`, `invalid_timezone`) and leaves
        the current policy unchanged.
        Proposed: restricted to a new "app admin" role (the proposal defines only teacher and
        student).
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/ReviewPolicy'
      responses:
        '200':
          description: The saved policy.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ReviewPolicy'
        '401':
          $ref: '#/components/responses/Unauthorized'
        '403':
          $ref: '#/components/responses/Forbidden'
        '422':
          $ref: '#/components/responses/ValidationFailed'
  /health:
    get:
      operationId: health
      summary: Liveness check
      security: []
      responses:
        '200':
          description: The service is up.
          content:
            application/json:
              schema:
                type: object
                required: [status]
                properties:
                  status:
                    type: string
                    const: ok
components:
  securitySchemes:
    serviceToken:
      type: http
      scheme: bearer
      description: Service-to-service token from `AGENTIC_API_TOKEN`.
    webhookSecret:
      type: apiKey
      in: header
      name: X-SASS-Webhook-Secret
      description: Shared secret from `WEBHOOK_SECRET`, sent by the LMS.
  responses:
    Unauthorized:
      description: Missing or invalid credentials.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    Forbidden:
      description: Authenticated but not allowed.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    NotFound:
      description: Not found.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    ValidationFailed:
      description: The request is invalid.
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
  schemas:
    Error:
      type: object
      required: [error]
      properties:
        error:
          type: object
          required: [code, message]
          properties:
            code:
              type: string
            message:
              type: string
            details:
              type: object
    SubmissionGradedEvent:
      type: object
      description: The same shape as the mock LMS webhook (contracts/mock-lms-api.yaml).
      required: [metadata, body]
      properties:
        metadata:
          type: object
          required: [event_name, event_time]
          properties:
            event_name:
              type: string
              const: submission_graded
            event_time:
              type: string
              format: date-time
        body:
          type: object
          required: [submission_id, assignment_id, course_id, user_id, attempt]
          properties:
            submission_id:
              type: string
            assignment_id:
              type: string
            course_id:
              type: string
            user_id:
              type: string
            attempt:
              type: integer
              minimum: 1
    SweepRequest:
      type: object
      description: Optional scope. `assignment_id` requires `course_id`.
      properties:
        course_id:
          type: string
        assignment_id:
          type: string
      dependentRequired:
        assignment_id: [course_id]
    TrendAnalysisRequest:
      type: object
      description: Exactly one of `student_id` or `course_id`.
      oneOf:
        - required: [student_id]
        - required: [course_id]
      properties:
        student_id:
          type: string
        course_id:
          type: string
    TriggerAccepted:
      type: object
      required: [run_id, duplicate, ignored]
      properties:
        run_id:
          type: [string, 'null']
          description: null only when `ignored` is true.
        duplicate:
          type: boolean
          description: true when an existing run for this attempt was returned.
        ignored:
          type: boolean
        reason:
          type: [string, 'null']
          enum: [mode_disabled, null]
    SkipReason:
      type: string
      enum:
        - already_reviewed
        - excused
        - not_submitted
        - unsupported_subject
        - no_standards_in_scope
      description: |
        - `unsupported_subject`: the course is not ELA (Math is future work).
        - `no_standards_in_scope`: the course grade is below the corpus (grades 3–12).
    Run:
      type: object
      required:
        - run_id
        - run_type
        - trigger
        - status
        - submission_count
        - completed_count
        - skipped_count
        - skips
        - created_at
      properties:
        run_id:
          type: string
        run_type:
          type: string
          enum: [submission_review, trend_analysis]
        trigger:
          type: string
          enum: [on_grade, on_due_date, scheduled, manual, after_review]
        status:
          type: string
          enum: [queued, running, succeeded, failed]
        submission_count:
          type: integer
          minimum: 0
        completed_count:
          type: integer
          minimum: 0
        skipped_count:
          type: integer
          minimum: 0
        skips:
          type: array
          items:
            type: object
            required: [submission_id, reason]
            properties:
              submission_id:
                type: string
              reason:
                $ref: '#/components/schemas/SkipReason'
        error:
          type: [string, 'null']
        created_at:
          type: string
          format: date-time
        started_at:
          type: [string, 'null']
          format: date-time
        finished_at:
          type: [string, 'null']
          format: date-time
    ReviewPolicy:
      type: object
      required: [submission_review, trend_analysis, timezone]
      properties:
        submission_review:
          type: object
          required: [on_grade, on_due_date, schedules]
          properties:
            on_grade:
              type: boolean
              description: Review when the LMS reports a submission as graded.
            on_due_date:
              type: boolean
              description: |
                Review each student's latest attempt when their effective due date
                (cached_due_date) passes. Late work is picked up by the next sweep or grading.
            schedules:
              type: array
              description: Cron expressions (5-field), in `timezone`. Each fires a sweep.
              items:
                type: string
                examples: ['0 2 * * *']
        trend_analysis:
          type: object
          x-status: planned
          required: [after_review, min_new_findings, schedules]
          properties:
            after_review:
              type: boolean
            min_new_findings:
              type: integer
              minimum: 1
            schedules:
              type: array
              items:
                type: string
        timezone:
          type: string
          description: IANA timezone name.
          examples: [America/Chicago]
      examples:
        - submission_review:
            on_grade: true
            on_due_date: false
            schedules: ['0 2 * * *']
          trend_analysis:
            after_review: false
            min_new_findings: 3
            schedules: []
          timezone: America/Chicago
```

- [ ] **Step 3: Lint both contracts**

Run: `npx --yes @redocly/cli@1 lint contracts/agentic-api.yaml contracts/mock-lms-api.yaml`
Expected: exit code 0, and both files reported valid. Warnings are acceptable; errors are not.

- [ ] **Step 4: Commit**

```bash
git add contracts/agentic-api.yaml
git commit -m "Add draft agentic service contract (triggers, runs, review policy)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Data tier: Docker Compose, env template, Flyway migrations and schema tests

**Files:**
- Create: `docker-compose.yml`, `.env.example`
- Create: `db/tests/verify_schema.sql`
- Create: `db/migrations/V1__extensions.sql`, `V2__lms_synced_tables.sql`, `V3__standard.sql`, `V4__review_tables.sql`, `V5__trend_and_policy.sql`

**Interfaces:**
- Consumes: the `Run` fields from Task 3 (mirrored by `review_run`)
- Produces:
  - Tables: `teacher`, `classroom`, `student`, `enrollment`, `assignment` (stubs), `standard`, `review_run`, `submission`, `observation`, `finding`, `finding_observation`, `finding_standard`, `teacher_response` (stub), `trend_insight`, `trend_insight_standard`, `review_policy`
  - The function `standards_in_scope(course_grade integer) RETURNS SETOF standard`
  - Compose services `postgres`, `redis`, `flyway`

- [ ] **Step 1: Check Docker**

Run: `docker compose version`
Expected: `Docker Compose version v2.x`. If the command isn't found, **stop** and ask the user to install Docker Desktop.

- [ ] **Step 2: Write `.env.example`**

```dotenv
# Copy to .env (git-ignored) and fill in. Never commit .env.

# --- Postgres (pgvector) ---
POSTGRES_DB=sass
POSTGRES_USER=sass
POSTGRES_PASSWORD=change-me
POSTGRES_PORT=5432
# From inside compose: host "postgres". From your machine: localhost:${POSTGRES_PORT}.
DATABASE_URL=postgresql://sass:change-me@postgres:5432/sass

# --- Redis ---
REDIS_URL=redis://redis:6379/0

# --- Mock LMS (Canvas-shaped) ---
LMS_BASE_URL=http://mock-lms:8090
LMS_API_TOKEN=change-me

# --- Webhook: mock LMS -> agentic ---
AGENTIC_WEBHOOK_URL=http://agentic:8000/events/submission-graded
WEBHOOK_SECRET=change-me

# --- Agentic API service-to-service token ---
AGENTIC_API_TOKEN=change-me

# --- LLM (provider-agnostic; provider not yet chosen, no self-hosted models) ---
LLM_PROVIDER=
LLM_MODEL=
LLM_API_KEY=
LLM_BASE_URL=

# --- Embeddings (EMBEDDING_DIM must match standard.embedding in db/migrations/V3__standard.sql) ---
EMBEDDING_PROVIDER=
EMBEDDING_MODEL=
EMBEDDING_API_KEY=
EMBEDDING_DIM=768

# --- Review policy defaults (used until an admin sets one via PUT /review-policy) ---
REVIEW_ON_GRADE=true
REVIEW_ON_DUE_DATE=false
# Semicolon-separated cron expressions
REVIEW_SCHEDULES=0 2 * * *
TREND_AFTER_REVIEW=false
TREND_MIN_NEW_FINDINGS=3
TREND_SCHEDULES=
POLICY_TIMEZONE=America/Chicago
```

- [ ] **Step 3: Write `docker-compose.yml`**

```yaml
# Local dev/demo stack. Run: cp .env.example .env && docker compose up -d
# Only the data tier is active; app services are added by their owners.
name: sass

services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    ports:
      - "${POSTGRES_PORT:-5432}:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 20

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  # One-shot: applies db/migrations, then exits. App services wait for it.
  flyway:
    image: flyway/flyway:10
    command:
      - -url=jdbc:postgresql://postgres:5432/${POSTGRES_DB}
      - -user=${POSTGRES_USER}
      - -password=${POSTGRES_PASSWORD}
      - -locations=filesystem:/flyway/sql
      - -connectRetries=10
      - migrate
    volumes:
      - ./db/migrations:/flyway/sql:ro
    depends_on:
      postgres:
        condition: service_healthy

  # --- App services: uncomment and fill in as each is built ---
  # agentic:
  #   build: ./agentic
  #   env_file: .env
  #   ports: ["8000:8000"]
  #   depends_on:
  #     flyway: { condition: service_completed_successfully }
  #     redis: { condition: service_started }
  # mock-lms:
  #   build: ./mock-lms
  #   env_file: .env
  #   ports: ["8090:8090"]
  # backend:
  #   build: ./backend
  #   env_file: .env
  #   depends_on:
  #     flyway: { condition: service_completed_successfully }
  # frontend:
  #   build: ./frontend

volumes:
  pgdata:
```

- [ ] **Step 4: Write the failing schema test `db/tests/verify_schema.sql`**

```sql
-- Schema invariant tests. Runs in a transaction and rolls back; leaves no data behind.
-- Run: docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db/tests/verify_schema.sql
BEGIN;

-- Helpers --------------------------------------------------------------------
CREATE FUNCTION pg_temp.expect_error(stmt text, expected_state text, label text)
RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  BEGIN
    EXECUTE stmt;
  EXCEPTION WHEN OTHERS THEN
    IF SQLSTATE = expected_state THEN
      RAISE NOTICE 'PASS: %', label;
      RETURN;
    END IF;
    RAISE EXCEPTION 'FAIL: % (expected SQLSTATE %, got %: %)', label, expected_state, SQLSTATE, SQLERRM;
  END;
  RAISE EXCEPTION 'FAIL: % (statement succeeded; expected SQLSTATE %)', label, expected_state;
END $$;

CREATE FUNCTION pg_temp.expect_count(query text, expected bigint, label text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE actual bigint;
BEGIN
  EXECUTE query INTO actual;
  IF actual IS DISTINCT FROM expected THEN
    RAISE EXCEPTION 'FAIL: % (expected %, got %)', label, expected, actual;
  END IF;
  RAISE NOTICE 'PASS: %', label;
END $$;

-- 1. Extension -----------------------------------------------------------------
SELECT pg_temp.expect_count($q$SELECT count(*) FROM pg_extension WHERE extname = 'vector'$q$, 1,
  'pgvector extension installed');

-- Fixtures ---------------------------------------------------------------------
INSERT INTO teacher (id, name) VALUES ('t1', 'Test Teacher');
INSERT INTO classroom (id, lms_course_id, teacher_id, subject, grade_level, name)
  VALUES ('c1', 'lms-c1', 't1', 'ela', 7, 'ELA 7');
INSERT INTO student (id, lms_user_id) VALUES ('s1', 'lms-u1');
INSERT INTO assignment (id, lms_assignment_id, classroom_id, title, submission_type)
  VALUES ('a1', 'lms-a1', 'c1', 'Essay 1', 'essay');
INSERT INTO review_run (id, run_type, trigger_type)
  VALUES ('00000000-0000-0000-0000-000000000001', 'submission_review', 'on_grade');
INSERT INTO standard (code, grade, grade_min, grade_max, strand_code, strand, description) VALUES
  ('3.W.T.A.a',     '3',        3,  3,  'W', 'Writing', 'g3'),
  ('7.W.T.A.a',     '7',        7,  7,  'W', 'Writing', 'g7'),
  ('8.W.T.A.a',     '8',        8,  8,  'W', 'Writing', 'g8'),
  ('9-10.W.T.A.a',  '9 to 10',  9,  10, 'W', 'Writing', 'g9-10'),
  ('11-12.W.T.A.a', '11 to 12', 11, 12, 'W', 'Writing', 'g11-12');

-- 2. Submissions: resubmission allowed, duplicate attempt rejected ------------------
INSERT INTO submission (id, lms_submission_id, attempt, assignment_id, student_id, submitted_at, review_run_id)
  VALUES ('00000000-0000-0000-0000-0000000000a1', 'lms-sub-1', 1, 'a1', 's1', now(), '00000000-0000-0000-0000-000000000001');
INSERT INTO submission (lms_submission_id, attempt, assignment_id, student_id, submitted_at, review_run_id)
  VALUES ('lms-sub-1', 2, 'a1', 's1', now(), '00000000-0000-0000-0000-000000000001');
SELECT pg_temp.expect_error($q$
  INSERT INTO submission (lms_submission_id, attempt, assignment_id, student_id, submitted_at, review_run_id)
  VALUES ('lms-sub-1', 1, 'a1', 's1', now(), '00000000-0000-0000-0000-000000000001')$q$,
  '23505', 'same (lms_submission_id, attempt) rejected');
SELECT pg_temp.expect_error($q$
  INSERT INTO submission (lms_submission_id, attempt, assignment_id, student_id, submitted_at, review_run_id)
  VALUES ('lms-sub-2', 0, 'a1', 's1', now(), '00000000-0000-0000-0000-000000000001')$q$,
  '23514', 'attempt 0 rejected');

-- 3. Privacy: no student-text column on submission ---------------------------------
SELECT pg_temp.expect_count($q$
  SELECT count(*) FROM information_schema.columns
  WHERE table_name = 'submission' AND column_name IN ('body', 'text', 'content', 'submission_text')$q$,
  0, 'submission has no student-text column');

-- 4. Observation reason: at most 12 words, not blank ---------------------------------
INSERT INTO observation (id, submission_id, chunk_index, level, standard_id, reason)
  SELECT '00000000-0000-0000-0000-0000000000b1', '00000000-0000-0000-0000-0000000000a1', 0, 'sentence', id,
         '  one two three four five six seven eight nine ten eleven twelve  '
  FROM standard WHERE code = '7.W.T.A.a';
INSERT INTO observation (id, submission_id, chunk_index, level, standard_id, reason)
  SELECT '00000000-0000-0000-0000-0000000000b2', '00000000-0000-0000-0000-0000000000a1', 1, 'paragraph', id, 'short reason'
  FROM standard WHERE code = '7.W.T.A.a';
SELECT pg_temp.expect_error($q$
  INSERT INTO observation (submission_id, chunk_index, level, standard_id, reason)
  SELECT '00000000-0000-0000-0000-0000000000a1', 2, 'sentence', id,
         'one two three four five six seven eight nine ten eleven twelve thirteen'
  FROM standard WHERE code = '7.W.T.A.a'$q$,
  '23514', '13-word reason rejected');
SELECT pg_temp.expect_error($q$
  INSERT INTO observation (submission_id, chunk_index, level, standard_id, reason)
  SELECT '00000000-0000-0000-0000-0000000000a1', 3, 'sentence', id, '   '
  FROM standard WHERE code = '7.W.T.A.a'$q$,
  '23514', 'blank reason rejected');
SELECT pg_temp.expect_error($q$
  INSERT INTO observation (submission_id, chunk_index, level, standard_id, reason)
  SELECT '00000000-0000-0000-0000-0000000000a1', 4, 'section', id, 'bad level'
  FROM standard WHERE code = '7.W.T.A.a'$q$,
  '23514', 'unknown chunk level rejected');

-- 5. Evidence: an observation belongs to at most one finding ---------------------------
INSERT INTO finding (id, submission_id, summary, observation_count) VALUES
  ('00000000-0000-0000-0000-0000000000c1', '00000000-0000-0000-0000-0000000000a1', 'f1', 1),
  ('00000000-0000-0000-0000-0000000000c2', '00000000-0000-0000-0000-0000000000a1', 'f2', 1);
INSERT INTO finding_observation (finding_id, observation_id)
  VALUES ('00000000-0000-0000-0000-0000000000c1', '00000000-0000-0000-0000-0000000000b1');
SELECT pg_temp.expect_error($q$
  INSERT INTO finding_observation (finding_id, observation_id)
  VALUES ('00000000-0000-0000-0000-0000000000c2', '00000000-0000-0000-0000-0000000000b1')$q$,
  '23505', 'observation linked to a second finding rejected');

-- 6. Standards scope: course grade G -> every standard with grade_min <= G ----------------
SELECT pg_temp.expect_count('SELECT count(*) FROM standards_in_scope(7)',  2, 'grade 7: grades 3 and 7 only');
SELECT pg_temp.expect_count('SELECT count(*) FROM standards_in_scope(8)',  3, 'grade 8: excludes the 9-10 band');
SELECT pg_temp.expect_count('SELECT count(*) FROM standards_in_scope(9)',  4, 'grade 9: includes the 9-10 band');
SELECT pg_temp.expect_count('SELECT count(*) FROM standards_in_scope(10)', 4, 'grade 10: excludes the 11-12 band');
SELECT pg_temp.expect_count('SELECT count(*) FROM standards_in_scope(12)', 5, 'grade 12: all');
SELECT pg_temp.expect_count('SELECT count(*) FROM standards_in_scope(2)',  0, 'grade 2: no standards in scope');
SELECT pg_temp.expect_error($q$
  INSERT INTO standard (code, grade, grade_min, grade_max, strand_code, strand, description)
  VALUES ('bad', '10', 10, 9, 'W', 'Writing', 'inverted band')$q$,
  '23514', 'grade_min > grade_max rejected');

-- 7. Trend insight scope target -----------------------------------------------------------
SELECT pg_temp.expect_error($q$
  INSERT INTO trend_insight (scope, review_run_id, summary, window_start, window_end)
  VALUES ('student', '00000000-0000-0000-0000-000000000001', 's', now(), now())$q$,
  '23514', 'student-scope insight without student_id rejected');
SELECT pg_temp.expect_error($q$
  INSERT INTO trend_insight (scope, student_id, classroom_id, review_run_id, summary, window_start, window_end)
  VALUES ('classroom', 's1', 'c1', '00000000-0000-0000-0000-000000000001', 's', now(), now())$q$,
  '23514', 'classroom-scope insight that also names a student rejected');
INSERT INTO trend_insight (scope, student_id, review_run_id, summary, window_start, window_end)
  VALUES ('student', 's1', '00000000-0000-0000-0000-000000000001', 'ok', now() - interval '30 days', now());

-- 8. Review policy is a single row --------------------------------------------------------
INSERT INTO review_policy (policy) VALUES ('{}'::jsonb);
SELECT pg_temp.expect_error($q$INSERT INTO review_policy (id, policy) VALUES (2, '{}'::jsonb)$q$,
  '23514', 'second policy row (id 2) rejected');
SELECT pg_temp.expect_error($q$INSERT INTO review_policy (policy) VALUES ('{}'::jsonb)$q$,
  '23505', 'duplicate policy row rejected');

-- 9. Enumerations ---------------------------------------------------------------------------
SELECT pg_temp.expect_error($q$
  INSERT INTO review_run (run_type, trigger_type, status) VALUES ('submission_review', 'on_grade', 'done')$q$,
  '23514', 'unknown run status rejected');
SELECT pg_temp.expect_error($q$
  INSERT INTO teacher_response (finding_id, teacher_id, stance)
  VALUES ('00000000-0000-0000-0000-0000000000c1', 't1', 'maybe')$q$,
  '23514', 'unknown teacher stance rejected');

SELECT 'ALL SCHEMA CHECKS PASSED' AS result;
ROLLBACK;
```

- [ ] **Step 5: Start Postgres and run the test to confirm it fails**

```bash
cp .env.example .env
docker compose up -d postgres
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db/tests/verify_schema.sql
```
Expected: FAIL with `FAIL: pgvector extension installed (expected 1, got 0)`. The pgvector image ships the extension, but nothing has run `CREATE EXTENSION` yet.

- [ ] **Step 6: Write `db/migrations/V1__extensions.sql`**

```sql
-- pgvector for standards retrieval. gen_random_uuid() is built into PostgreSQL 13+.
CREATE EXTENSION IF NOT EXISTS vector;
```

- [ ] **Step 7: Write `db/migrations/V2__lms_synced_tables.sql`**

```sql
-- PROPOSED STUBS — owned by the backend / Data Engineer, not the agentic service.
-- Minimal columns (from docs/sass_agentic_class_diagram.puml) so the agent tables can use
-- foreign keys. The owners replace or extend these through their own migrations.
-- Populated from the LMS (for the MVP: the same synthetic dataset that seeds the mock LMS).

CREATE TABLE teacher (
  id          text PRIMARY KEY,
  lms_user_id text UNIQUE,
  name        text NOT NULL
);

CREATE TABLE classroom (
  id            text PRIMARY KEY,
  lms_course_id text NOT NULL UNIQUE,
  teacher_id    text NOT NULL REFERENCES teacher (id),
  subject       text NOT NULL CHECK (subject IN ('ela', 'math')),
  -- Standards in scope = this grade and every lower grade. 0 = kindergarten.
  grade_level   smallint NOT NULL CHECK (grade_level BETWEEN 0 AND 12),
  period        text,
  name          text NOT NULL
);

CREATE TABLE student (
  id          text PRIMARY KEY,
  lms_user_id text NOT NULL UNIQUE
);

CREATE TABLE enrollment (
  classroom_id text NOT NULL REFERENCES classroom (id),
  student_id   text NOT NULL REFERENCES student (id),
  start_date   date NOT NULL,
  end_date     date,
  PRIMARY KEY (classroom_id, student_id),
  CHECK (end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE assignment (
  id                text PRIMARY KEY,
  lms_assignment_id text NOT NULL UNIQUE,
  classroom_id      text NOT NULL REFERENCES classroom (id),
  title             text NOT NULL,
  due_at            timestamptz,
  submission_type   text NOT NULL CHECK (submission_type IN ('essay', 'quiz'))
);
```

- [ ] **Step 8: Write `db/migrations/V3__standard.sql`**

```sql
-- Missouri Learning Standards corpus (docs/curr-mls-standards-ela-2-12-sboe-2016.xlsx).
-- Loaded and embedded by the agentic service. 539 rows for ELA; codes are unique.

CREATE TABLE standard (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code            text NOT NULL UNIQUE,          -- e.g. 3.L.1.A.a
  grade           text NOT NULL,                 -- spreadsheet label: '3' .. '8', '9 to 10', '11 to 12'
  grade_min       smallint NOT NULL,
  grade_max       smallint NOT NULL,
  strand_code     text NOT NULL,                 -- R, RL, RI, RF, W, L, SL (text until the team settles the enum)
  strand          text NOT NULL,
  big_idea        text,
  concept         text,
  description     text NOT NULL,
  sub_expectation text,
  -- DIMENSION IS A PLACEHOLDER: must equal EMBEDDING_DIM for the chosen embedding model.
  -- Changing it = new migration + re-embed (539 rows; cheap).
  embedding       vector(768),
  CONSTRAINT standard_grade_range CHECK (grade_min BETWEEN 0 AND 12 AND grade_max BETWEEN grade_min AND 12)
);

CREATE INDEX standard_grade_min_idx ON standard (grade_min);
CREATE INDEX standard_embedding_idx ON standard USING hnsw (embedding vector_cosine_ops);

-- The single definition of the standards boundary: a course at grade G is held to grade G
-- and every lower grade (this catches regression). A band such as 9-10 is in scope once G >= 9.
-- Retrieval: SELECT ... FROM standards_in_scope(:g) ORDER BY embedding <=> :q LIMIT :k
CREATE FUNCTION standards_in_scope(course_grade integer)
RETURNS SETOF standard
LANGUAGE sql STABLE
AS $$
  SELECT * FROM standard WHERE grade_min <= course_grade
$$;
```

- [ ] **Step 9: Write `db/migrations/V4__review_tables.sql`**

```sql
-- Agent-written review tables (proposed: owned by the agentic service).
-- PRIVACY: no table stores student submission text.
-- IMMUTABILITY: the application never UPDATEs or DELETEs observation or finding rows.

CREATE TABLE review_run (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_type         text NOT NULL CHECK (run_type IN ('submission_review', 'trend_analysis')),
  trigger_type     text NOT NULL CHECK (trigger_type IN ('on_grade', 'on_due_date', 'scheduled', 'manual', 'after_review')),
  status           text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
  scope            jsonb NOT NULL DEFAULT '{}'::jsonb,   -- the request scope, e.g. {"course_id": "..."}
  submission_count integer NOT NULL DEFAULT 0 CHECK (submission_count >= 0),
  completed_count  integer NOT NULL DEFAULT 0 CHECK (completed_count >= 0),
  skipped_count    integer NOT NULL DEFAULT 0 CHECK (skipped_count >= 0),
  skips            jsonb NOT NULL DEFAULT '[]'::jsonb,   -- [{"submission_id": "...", "reason": "excused"}]
  error            text,
  created_at       timestamptz NOT NULL DEFAULT now(),
  started_at       timestamptz,
  finished_at      timestamptz
);

-- One row per reviewed attempt. The unique key is the idempotency key for every trigger.
CREATE TABLE submission (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  lms_submission_id text NOT NULL,
  attempt           integer NOT NULL CHECK (attempt >= 1),
  assignment_id     text NOT NULL REFERENCES assignment (id),
  student_id        text NOT NULL REFERENCES student (id),
  submitted_at      timestamptz NOT NULL,
  cached_due_date   timestamptz,                  -- the student's effective due date (extensions)
  late              boolean NOT NULL DEFAULT false,
  review_run_id     uuid NOT NULL REFERENCES review_run (id),
  reviewed_at       timestamptz,                  -- null = in progress or failed
  superseded_at     timestamptz,                  -- set when a newer attempt has been reviewed
  chunker_version   text,
  CONSTRAINT submission_attempt_unique UNIQUE (lms_submission_id, attempt)
);

CREATE INDEX submission_student_assignment_idx ON submission (student_id, assignment_id);

CREATE TABLE observation (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id uuid NOT NULL REFERENCES submission (id),
  chunk_index   integer NOT NULL CHECK (chunk_index >= 0),
  level         text NOT NULL CHECK (level IN ('sentence', 'paragraph')),
  standard_id   uuid NOT NULL REFERENCES standard (id),
  -- A short reason, at most 12 words; never student text.
  reason        text NOT NULL CHECK (
                  btrim(reason) <> ''
                  AND cardinality(regexp_split_to_array(btrim(reason), '\s+')) <= 12
                ),
  observed_at   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX observation_submission_idx ON observation (submission_id);
CREATE INDEX observation_standard_idx ON observation (standard_id);

CREATE TABLE finding (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  submission_id     uuid NOT NULL REFERENCES submission (id),
  summary           text NOT NULL,
  observation_count integer NOT NULL CHECK (observation_count >= 1),
  created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX finding_submission_idx ON finding (submission_id);

-- Evidence: each observation supports at most one finding (class diagram: Finding 0..1 -- 1..* Observation).
CREATE TABLE finding_observation (
  finding_id     uuid NOT NULL REFERENCES finding (id),
  observation_id uuid NOT NULL UNIQUE REFERENCES observation (id),
  PRIMARY KEY (finding_id, observation_id)
);

CREATE TABLE finding_standard (
  finding_id  uuid NOT NULL REFERENCES finding (id),
  standard_id uuid NOT NULL REFERENCES standard (id),
  PRIMARY KEY (finding_id, standard_id)
);

-- PROPOSED STUB: owned and written by the backend. Teachers annotate findings; they never edit them.
CREATE TABLE teacher_response (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  finding_id   uuid NOT NULL REFERENCES finding (id),
  teacher_id   text NOT NULL REFERENCES teacher (id),
  stance       text NOT NULL CHECK (stance IN ('agree', 'disagree', 'dismiss')),
  reason       text,
  responded_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX teacher_response_finding_idx ON teacher_response (finding_id);
```

- [ ] **Step 10: Write `db/migrations/V5__trend_and_policy.sql`**

```sql
-- PLANNED: trend insights (student or classroom scope). Immutable; each analysis adds a new row.
CREATE TABLE trend_insight (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope         text NOT NULL CHECK (scope IN ('student', 'classroom')),
  student_id    text REFERENCES student (id),
  classroom_id  text REFERENCES classroom (id),
  review_run_id uuid NOT NULL REFERENCES review_run (id),
  summary       text NOT NULL,
  window_start  timestamptz NOT NULL,
  window_end    timestamptz NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT trend_insight_window CHECK (window_end >= window_start),
  CONSTRAINT trend_insight_scope_target CHECK (
    (scope = 'student'   AND student_id IS NOT NULL AND classroom_id IS NULL) OR
    (scope = 'classroom' AND classroom_id IS NOT NULL AND student_id IS NULL)
  )
);

CREATE TABLE trend_insight_standard (
  trend_insight_id uuid NOT NULL REFERENCES trend_insight (id),
  standard_id      uuid NOT NULL REFERENCES standard (id),
  PRIMARY KEY (trend_insight_id, standard_id)
);

-- A single system-wide review policy (the ReviewPolicy shape from contracts/agentic-api.yaml).
-- Written only through PUT /review-policy. Defaults come from .env until a row exists.
CREATE TABLE review_policy (
  id         smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  policy     jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
```

- [ ] **Step 11: Apply the migrations**

Run: `docker compose up --exit-code-from flyway flyway`
Expected: Flyway logs `Successfully applied 5 migrations to schema "public"` and exits with code 0.

- [ ] **Step 12: Run the schema tests to confirm they pass**

Run: `docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db/tests/verify_schema.sql`
Expected: every `NOTICE: PASS: …` line prints, the final row reads `ALL SCHEMA CHECKS PASSED`, and the exit code is 0. No `FAIL:` lines.

- [ ] **Step 13: Confirm Flyway is idempotent**

Run: `docker compose up --exit-code-from flyway flyway`
Expected: `Schema "public" is up to date. No migration necessary.` and exit code 0.

- [ ] **Step 14: Commit (`.env` stays untracked)**

```bash
git status --short   # .env must NOT appear
git add docker-compose.yml .env.example db
git commit -m "Add data tier: compose, env template, draft Flyway schema, schema tests

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Update CLAUDE.md

**Files:**
- Modify: `CLAUDE.md`, in three places: the Architecture table and paragraph, the Agentic review subsystem section, and the Repo status section

**Interfaces:**
- Consumes: the file paths from Tasks 1–4
- Produces: agent-facing documentation

- [ ] **Step 1: Rename the analytics row and add the layout**

In `CLAUDE.md`, replace the `Analytics / Agents` row of the Architecture table:
```markdown
| Analytics / Agents | FastAPI (Python) + **LangGraph** | Agentic submission review, concept-score thresholds, peer-pairing (pandas / scikit-learn) |
```
with:
```markdown
| Agentic (`agentic/`) | FastAPI (Python) + **LangGraph** | Agentic submission review, trend analysis, review scheduling; peer-pairing analytics (pandas / scikit-learn) |
```

Immediately after the paragraph that begins "Every component runs as a container under Docker Compose", insert:
```markdown
### Repo layout

| Path | What |
|---|---|
| `agentic/` | FastAPI + LangGraph workflows/StateGraphs (Justin) |
| `backend/`, `frontend/`, `mock-lms/`, `data/synthetic/` | Placeholders; owners TBD. Don't choose their structure for them |
| `contracts/` | Draft API contracts (OpenAPI) and `conventions.md`. Read `contracts/README.md` before changing one |
| `db/migrations/` | Flyway SQL. **The only place the schema changes** |
| `db/tests/verify_schema.sql` | Schema invariant tests (rolled back after running) |
| `docs/superpowers/specs/`, `docs/superpowers/plans/` | Design specs and implementation plans |
```

- [ ] **Step 2: Add the review-scope rules to the agentic section**

In `CLAUDE.md`, directly under the heading `## Agentic review subsystem (see \`docs/sass_agentic_class_diagram.puml\`)` and its "LangGraph, running inside the FastAPI service." line, insert:
```markdown
- **Review against the state standards, not the teacher's assignment objective.** The assignment `description`/`rubric` are under evaluation and not used in the MVP.
- **Standards boundary:** a course at grade G is in scope for every standard with `grade_min <= G` (grade G plus lower grades, to catch regression). Use the SQL function `standards_in_scope(g)`; don't re-implement the rule.
- **Triggers:** `on_grade` (LMS webhook), `on_due_date` (per-student `cached_due_date`), and `scheduled` (cron sweeps). Admins configure them through `PUT /review-policy`. Each `(lms_submission_id, attempt)` is reviewed at most once.
- **Webhook events are notifications only.** Always fetch the submission from the LMS.
- Full design: `docs/superpowers/specs/2026-09-28-repo-structure-and-contracts-design.md`.
```

In the same section, replace this bullet, which the new trigger rules supersede:
```markdown
- **Triggers** (`TriggerEvent`): `SubmissionEvent` (a new submission), `DueDateEvent` (batch review at the due date), and `ChatRequestEvent` (future: a teacher chats with the agent).
```
with:
```markdown
- **Trigger events** in the class diagram map onto the policy modes above: grading webhook, per-student due date, and scheduled sweeps. `ChatRequestEvent` remains future work.
```

- [ ] **Step 3: Replace the Repo status section**

Replace everything under `## Repo status` with:
````markdown
Structure, draft contracts, and the draft schema exist. No service code yet.

Requires Docker Desktop.

```bash
cp .env.example .env
docker compose up -d postgres redis
docker compose up --exit-code-from flyway flyway
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < db/tests/verify_schema.sql
npx --yes @redocly/cli@1 lint contracts/agentic-api.yaml contracts/mock-lms-api.yaml
```

To reset the local database: `docker compose down -v`.
````

- [ ] **Step 4: Verify**

Run:
```bash
grep -n -e 'Agentic (`agentic/`)' -e 'standards_in_scope' -e 'Repo layout' -e 'docker compose down -v' -e 'Trigger events' CLAUDE.md
```
Expected: exactly five matching lines, one for each inserted piece. Also check that the old `SubmissionEvent` (a new submission) bullet no longer exists: `grep -c 'SubmissionEvent' CLAUDE.md` should print `0`.

- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md
git commit -m "Update CLAUDE.md for repo layout, contracts, and data tier

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
