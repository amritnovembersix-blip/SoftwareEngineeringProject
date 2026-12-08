# Backend

FastAPI service between the frontend and everything else. The frontend calls only this API; the
backend reads the shared Postgres (schema in `AgenticAI/db/migrations`) and calls the agentic
service (`AgenticAI/`) to start reviews.

## All endpoints

Every endpoint except `/health` and `/auth/login` needs `Authorization: Bearer <token>`. A teacher
sees only their own classes and students; an admin sees everything (see *Who can see what*).

| Method | Path | What it's for | Section |
|---|---|---|---|
| GET | `/health` | Is the backend able to work (database, agentic service) | When something is down |
| POST | `/auth/login` | Log in, get a token | Login |
| GET | `/auth/me` | Who is logged in | Login |
| GET | `/dashboard` | Home page: a card per class, plus totals | Dashboard and notifications |
| GET | `/notifications` | The bell: what needs attention now | Dashboard and notifications |
| GET | `/classrooms` | The teacher's classes, each with `review_source`: where its latest reviews came from (`demo` = filled in by `fill-demo` from the answer key, `test_model` = the fake model, `ai` = a real model, `null` = nothing reviewed), `student_count`, and `reviewed_count` (students whose essay on the latest assignment is reviewed) | (below) |
| GET | `/classrooms/{id}/students` | Students in a class, each with their essay on the class's latest assignment: `review_status` (`not_reviewed` when it isn't reviewed yet), `finding_count`, `reviewed_at` | (below) |
| POST | `/classrooms/{id}/reviews` | Start "Review class" | Review class progress |
| GET | `/reviews/{run_id}` | Progress of a class review | Review class progress |
| GET | `/students/{id}/findings` | What the AI found, with confidence and the teacher's answer | Findings, strengths and teacher answers |
| GET | `/students/{id}/strengths` | What the student did well | Findings, strengths and teacher answers |
| POST | `/findings/{id}/responses` | Agree, disagree or dismiss a finding | Findings, strengths and teacher answers |
| GET | `/students/{id}/concepts` | Status on every skill (FR6) | Student skill status (FR6) |
| GET | `/students/{id}/concept-history` | Each skill's level over time | Student skill status (FR6) |
| GET | `/classrooms/{id}/peer-pairs` | Suggested peer tutoring pairs (FR7) | Peer tutoring pairs (FR7) |
| PATCH | `/peer-pairs/{id}` | Approve or reject a pair. With `from` (the status the teacher saw), end an approved pair (`rejected`) or put a decided one back to `suggested`; 409 if `from` is stale | Peer tutoring pairs (FR7) |
| POST | `/meetings` | schedule a meeting with a student (FR6, teacher side) | `app/routers/meetings.py` |
| GET | `/classrooms/{id}/meetings` | a class's meetings, upcoming first | `app/routers/meetings.py` |
| GET | `/students/{id}/meetings` | one student's meetings (a student reads their own) | `app/routers/meetings.py` |
| PATCH | `/meetings/{id}` | cancel a meeting | `app/routers/meetings.py` |
| GET | `/principal/overview` | school totals, by grade, and per class (principal only) | `app/routers/principal.py` |
| GET | `/classrooms/{id}/assignments` | a class's assignments with submitted and reviewed counts, module, named focus skills, students with a growth area and the top 3 skills by students | `app/routers/assignments.py` |
| GET | `/classrooms/{id}/assignments/{assignment_id}/summary` | one assignment's type, module, focus skills and per-skill student counts (meets, growth area, not evident) | `app/routers/assignments.py` |
| GET | `/standards` | the full state standards, searchable (`?grade=&strand=&q=&reviewable=`) | `app/routers/standards.py` |
| GET | `/grade-levels/{grade}/classes` | every class in a grade side by side (`?subject=ela`) | `app/routers/principal.py` |
| GET | `/principal/review-quality` | How sure the AI is and how teachers answered: findings and answers per confidence level and per skill, simulated (LLM teacher) answers counted apart (`?classroom_id=`) | `app/routers/principal.py` |
| GET | `/classrooms/{id}/concept-weeks` | Heatmap: skills × weeks | Class views |
| GET | `/classrooms/{id}/reteach-groups` | Students who share a root gap | Class views |
| GET | `/comparison?classrooms=a,b` | Two classes side by side | Class views |
| GET | `/students/{id}/assignment-summaries` | AI summary of each reviewed assignment (teacher and student versions) with every comment; teachers and admins | AI summaries and the class analyst |
| GET | `/students/{id}/overview` | AI overview of a student per class: latest, history, comments; teachers and admins | AI summaries and the class analyst |
| POST | `/assignment-summaries/{id}/comments` | The class's teacher comments on an assignment summary (`for_student` to shape the student's version) | AI summaries and the class analyst |
| POST | `/student-overviews/{id}/comments` | The class's teacher comments on a student overview | AI summaries and the class analyst |
| GET | `/students/{id}/student-summaries` | What the student sees: their released summaries and their own replies | AI summaries and the class analyst |
| POST | `/student-summaries/{id}/comments` | A student replies to their own released summary; fixed thank-you, no AI | AI summaries and the class analyst |
| POST | `/classrooms/{id}/analyst/messages` | Chat with the class analyst; the reply streams back as SSE (class teacher only) | AI summaries and the class analyst |
| POST | `/classrooms/{id}/analyst/confirmations/{confirmation_id}` | Approve, edit or reject a write the analyst asked for (class teacher only) | AI summaries and the class analyst |
| GET | `/classrooms/{id}/analyst/thread` | The conversation so far and the open report's status (class teacher only) | AI summaries and the class analyst |
| POST | `/classrooms/{id}/analyst/reports` | Start a class report for an assignment (class teacher only) | AI summaries and the class analyst |
| GET | `/classrooms/{id}/analyst/report` | The open report: steps, students, questions (`report: null` when none) | AI summaries and the class analyst |
| GET | `/classrooms/{id}/reports` | Every class report, newest first, with counts | AI summaries and the class analyst |
| GET | `/classrooms/{id}/reports/{report_id}` | One report in full | AI summaries and the class analyst |

`tests/test_readme.py` fails if an endpoint is added without a row here.

## Set up from scratch

Run these from the repo root. They match what CI does (`.github/workflows/ci.yml`).

**1. Database.** Postgres with pgvector, user `sass` / password `change-me`, database `sass`.
Apply Justin's migrations in order, then the backend's own table:

```bash
for f in $(ls AgenticAI/db/migrations/V*.sql | sort -V); do
  psql -h localhost -U sass -d sass -v ON_ERROR_STOP=1 -f "$f"
done
psql -h localhost -U sass -d sass -v ON_ERROR_STOP=1 -f Backend/migrations/001_app_user.sql
psql -h localhost -U sass -d sass -v ON_ERROR_STOP=1 -f Backend/migrations/002_backend_additions.sql
```

("already exists" errors only mean a migration was applied before.)

**2. Demo data** (no API key needed):

```bash
pip install -e "AgenticAI[dev]" -e "AgenticLab[dev]" -e "Backend[dev]"
# seed-demo reads the lab's synthetic classes; DATA_DIR is relative to AgenticAI/
# (PowerShell: $env:DATA_DIR="../AgenticLab/data/synthetic"; python -m agentic seed-demo --classroom 1.01)
DATA_DIR=../AgenticLab/data/synthetic python -m agentic seed-demo --classroom 1.01   # MVP class: 20 students, not reviewed yet
python -m agentic_lab fill-demo                # English 9 Period 1 and 2: 18 students each,
                                               # 11 weeks of reviews and Justin's analysis
python -m agentic load-standards --reference   # full state standards for the Standards page (no API key)
```

`fill-demo` replaced `Backend/scripts/fill_demo_data.sh`, which was removed. To put the MVP class
back to "not reviewed" after a demo: `cd AgenticAI && python -m agentic reset-reviews --classroom 1.01`.

**3. Settings and accounts:**

```bash
cd Backend
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste as JWT_SECRET in .env
python scripts/create_user.py --email admin@sass.test --name "Admin" --role admin
python scripts/create_user.py --email teacher@sass.test --name "Ms. Rivera" --role teacher --teacher-id demo-teacher
# a student login (FR8): any student id from the class, e.g.
#   psql ... -c "SELECT student_id FROM enrollment WHERE classroom_id = 'classroom_2.00-control' LIMIT 1;"
python scripts/create_user.py --email student@sass.test --name "Student" --role student --student-id <student id>
python scripts/load_assignment_info.py ../AgenticLab/data/synthetic/curricula/ela9-v2   # units and focus skills
```

**4. Run** (three terminals). The backend:

```bash
cd Backend
uvicorn app.main:app --reload --port 8001
```

Then open http://localhost:8001/health and http://localhost:8001/docs. The frontend: see
`Frontend/README.md`.

**5. The agentic service** (only for "Review class"). Its settings come from `AgenticAI/.env`
(copy `AgenticAI/.env.example`) or environment variables. The ones that matter:

| Setting | Value | Why |
|---|---|---|
| `AGENTIC_API_TOKEN` | the same value as in `Backend/.env` | otherwise "the agentic service rejected our token" |
| `WEBHOOK_SECRET` | any value | a blank one refuses every call |
| `DATABASE_URL_LOCAL` | the same database as the backend | otherwise reviews are saved where the app doesn't look |
| `DATA_DIR` | `../AgenticLab/data/synthetic` | where the essays are (the mock LMS) |
| `LMS_SOURCE` | `coursedir` for English 9 Periods 1 and 2 (`classroom_2.00-*`); `jsonl` (the default) for classroom 1.01 | the wrong one gives "the agentic service doesn't know this classroom" |
| `VERIFY` | `0` | the extra verification step needs its own key (`JEV_API_KEY`); without it every review fails at once with `ValueError` |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` | e.g. `anthropic`, `claude-haiku-5-5`, your key | the reviewer model. `FAKE_LLM=1` instead uses a built-in fake model: no key, seconds per essay, made-up findings |
| `LLM_RPM`, `REVIEW_CONCURRENCY` | e.g. `50` and `4` | the defaults (10 calls a minute, one essay at a time) make a class take hours |

```bash
cd AgenticAI
python -m agentic serve --port 8000
```

One real essay takes the reviewer about a minute and a half; with `REVIEW_CONCURRENCY` several run at
once. "Review class" only reviews essays that aren't reviewed yet, so a class whose earlier work is
already in (as after `fill-demo`) reviews just the new ones.

## Login

Accounts live in the backend's own `app_user` table (the LMS `teacher` table has no passwords).
A **teacher** account is linked to a `teacher` row; an **admin** account is not.

Create accounts with `scripts/create_user.py` (see *Set up from scratch*). It asks for the password
and stores only a bcrypt hash. Teacher ids: `psql "$DATABASE_URL" -c "SELECT id, name FROM teacher;"`

| Endpoint | What it does |
|---|---|
| `POST /auth/login` | `{"email", "password"}` → `{"access_token", "token_type": "bearer", "expires_in", "user"}`; wrong email or password → 401 |
| `GET /auth/me` | The logged-in user. Send `Authorization: Bearer <token>`; missing, invalid or expired token → 401 |

### Who can see what

Every data endpoint needs `Authorization: Bearer <token>`; only `/health`, `/auth/login` and
`/docs` are open. Without a valid token: **401**.

- An **admin** sees every classroom and student.
- A **teacher** sees only the classrooms they teach and the students enrolled in them. Another
  teacher's classroom or student: **403**. Something that doesn't exist: **404** (checked first).
- `GET /classrooms` lists only the teacher's own classrooms.
- Disabling an account (`is_active = false`) takes effect on the next request.

To protect a new endpoint, add `user: CurrentUser = Depends(current_user)` (or `Depends(require_admin)`)
and call `require_classroom(user, id)` / `require_student(user, id)` from `app.access`.

In tests, `tests/conftest.py` logs every request in as a test admin. Tests about login and access
use `pytestmark = pytest.mark.real_auth` and send real tokens (`tests/test_access.py`).

## Student skill status (FR6)

| Endpoint | What it returns |
|---|---|
| `GET /students/{id}/concepts` | `{student_id, as_of, summary, concepts}`: the latest status per concept, most urgent first. Each concept has `status` (+`status_label`), `current_level` 0–3 (+`level_label`: Meets, Approaching, Developing, Beginning), `basis` (e.g. `2/3`), `trend`, `strand`, `concept_name`, and `skill_code` (the code without its grade, to group 7.W.3.A and 9-10.W.3.A once). `summary` counts concepts per status. Optional `?classroom_id=` Each concept also has `concept_description` (the Missouri standard text its standards share) and `parts` (`[{code, detail}]`: its standards' specific sub-expectations, `[]` when none). |
| `GET /students/{id}/concept-history` | One entry per concept with `points`: the level on each reviewed piece of work, oldest first, with its assignment and `week_start` (Monday). Same series as the analysis, so the chart matches the status. Optional `?concept_code=`, `?classroom_id=` |

No percentages or scores: SASS doesn't grade. `needs_attention` means Developing or Beginning on at
least 2 of the last 3 pieces of work.

## Review class progress

`GET /reviews/{run_id}` returns `run_id`, `status` (`queued`, `running`, `succeeded`, `failed`),
`done` (reviewed now + already reviewed), `total`, and also `completed`, `skipped`, `failed`,
`not_started`, `quota_reached`, and a ready-to-show `message`:

| Situation | `message` |
|---|---|
| Running | `Reviewing… 7 of 18 done.` |
| Running, most already reviewed | `Reviewing 1 new essay… 0 of 1 done (395 were already reviewed).` |
| All done | `All 18 essays reviewed.` |
| Done, most already reviewed | `1 new essay reviewed; the other 395 were already reviewed.` |
| Nothing new | `Nothing new to review: all 396 essays were already reviewed.` |
| Some failed | `17 of 18 done, 1 failed. Click Review class again to retry; reviewed essays are kept.` |
| AI daily limit reached | `12 of 18 done, 6 waiting because the AI's daily limit was reached. Click Review class again tomorrow to finish; reviewed essays are kept.` |

If the agentic service answers 429 (busy), starting or checking a review returns **429** "the AI
service is busy right now; try again in a minute". Nothing already reviewed is redone on a retry.

## Class views

| Endpoint | What it returns |
|---|---|
| `GET /classrooms/{id}/concept-weeks` | The heatmap. `weeks` (Mondays, in order), `legend`, and `skills`: one row per skill (`concept_code`, `skill_code`, `strand`, `concept_name`) with `cells` aligned to `weeks` (`null` = no data). Each cell counts students: `meets`, `approaching`, `developing`, `beginning`, `too_little_evidence`, and `needing_support` (developing + beginning). Skills needing the most support in the latest week come first. Optional `?strand=Writing` |
| `GET /classrooms/{id}/reteach-groups` | Students who share a root gap: `root_concept` (the lower-grade skill to teach) and `grade_concept` (where it shows up), with names, `student_ids` and `size`. Largest groups first |
| `GET /comparison?classrooms=a,b` | Two classes side by side: `student_count`, `students_needing_attention`, `skill_statuses` and `skill_trends` (counts), and `weekly` (student-skill results needing support, and meeting, per week). **422** unless exactly two different IDs; **403** if either isn't yours |

Counts only, never percentages. For colour in the heatmap, also show the number or an icon, so it
works without colour.

## Dashboard and notifications

| Endpoint | What it returns |
|---|---|
| `GET /dashboard` | `{user, totals, classrooms}`. One card per class the user can see: `student_count`, `students_needing_attention`, `pending_pairs`, `failed_reviews`, `last_reviewed_at`, `analysis_as_of`. `totals` adds them up for the top of the page |
| `GET /notifications` | What needs attention now, most urgent first: `failed_reviews`, then `needs_attention`, then `pending_pairs`, one per class that has something to report. Each has a stable `id` (e.g. `needs_attention:classroom_2.00-control`), `kind`, `classroom_id`, `classroom_name`, `count`, a ready-to-show `message`, and `student_ids` for needs_attention |

Both are computed on each request from the same numbers, so the bell and the cards always agree.
A teacher sees only their own classes. There is no read/unread state on the server yet: the page
can remember the `id`s it has shown.

## Findings, strengths and teacher answers

| Endpoint | What it does |
|---|---|
| `GET /students/{id}/findings` | Each finding now also has `support_level` (+`support_level_label`: Approaching, Developing, Beginning), `confidence` (0–1) with `confidence_label` (High ≥ 0.8, Medium ≥ 0.7, Low), `pattern`, `skill_state`, `standard_detail` (the standard's specific sub-expectation, e.g. "use subject/verb agreement in sentences", when `standard_description` is only the stem; also on `/strengths`; or `null`), `condition` (the problem in a few words, e.g. "unclear opening", or `null`), `root_causes` (the lower-grade findings it was traced back to: `standard_code`, `concept`, `strand`, `condition`, `rationale`; `[]` when none), `is_draft` (`true` until the teacher answers it), and `teacher_response` (the latest answer: `stance`, `stance_label`, `reason`, `responded_at`, or `null`) Optional `?classroom_id=` keeps one class's work; each finding has its `classroom_id`. |
| `GET /students/{id}/strengths` | What the student did well: standards marked as a notable strength, with `strength_note` and assignment, newest first. Optional `?assignment_id=` and `?classroom_id=`; each row has its `classroom_id` |
| `POST /findings/{id}/responses` | Body `{"stance": "agree" \| "disagree" \| "dismiss", "reason": "≤ 500 chars"}`. `reason` is **required** for disagree and dismiss, optional for agree. **201** with the saved answer. Only the class's teacher: **403** for another teacher or an admin, **404** unknown finding, **422** bad stance or a missing/blank reason |

Findings never change. Each answer is a new `teacher_response` row and the latest one counts; Justin's
next analysis treats a disagreed or dismissed finding as "meets". Show confidence as the word, never as
a percentage, and label AI findings as drafts: the reviewer still over-flags.

## Peer tutoring pairs (FR7)

| Endpoint | What it does |
|---|---|
| `GET /classrooms/{id}/peer-pairs` | `{classroom_id, pending, pairs}`: the pairs from the latest analysis, waiting ones first. Each pair has `pair_id`, `concept_code`, `skill_code`, `strand`, `concept_name`, `tutor` and `tutee` (`student_id`, `status`, `status_label`), `status` (`suggested`, `approved`, `rejected`) with `status_label`, `decided_by`, `decided_at`. `pending` counts the suggested ones. Optional `?status=` |
| `PATCH /peer-pairs/{id}` | Body `{"status": "approved"}` or `{"status": "rejected"}`. Saves `decided_by` (the user's email) and `decided_at`, and returns the pair. **404** unknown pair, **403** another teacher's class, **409** already decided, **422** any other status |

This is the backend's only write to Justin's tables (`peer_pair_suggestion`, as his handoff says).
A decision survives later analyses: approving a pair and re-running `fill-demo` keeps it approved.

## AI summaries and the class analyst

From the spec `2026-12-03-ai-summaries-and-class-analyst-design.md` ("For the team"). The agentic
service writes the summaries, overviews and reports and runs the analyst; the backend reads the
tables (`assignment_summary`, `student_overview`, `summary_comment`, `class_report`,
`report_student`, `analyst_question`), saves comments typed in the UI, and proxies the chat.
Code: `app/routers/summaries.py`, `app/routers/analyst.py`, `app/agentic_client.py`.

| Endpoint | Details |
|---|---|
| `GET /students/{id}/assignment-summaries` | `{student_id, assignments}`, newest assignment first. Each: `assignment_id`, `assignment_title`, `submission_type`, `classroom_id`, `teacher_summary` and `student_summary` (the newest of each: `summary_id`, `body`, `citations`, `injection_suspected`, `released_at`, `ai_written: true`, …), `student_summary_released`, `teacher_versions`, `comments` (on every version, teacher and student). Optional `?classroom_id=`, `?assignment_id=`. **403** for students. Show a warning when `injection_suspected` is true |
| `GET /students/{id}/overview` | `{student_id, overviews}`: one per class with `latest`, `history` (older versions, newest first) and `comments`. Each version has `source` and `source_label` (Auto, Reviewed by you, Not reviewed), `mode`, `based_on_id`, `report_id`. Optional `?classroom_id=`. **403** for students |
| `POST /assignment-summaries/{id}/comments` | Body `{"text": "≤ 2000 chars", "for_student": false}`. `for_student: true` = an instruction that shapes the student's summary. **201** with the comment. Only the class's teacher (**403** otherwise, admins too); **422** on the student version or blank text; **404** unknown |
| `POST /student-overviews/{id}/comments` | Same body and rules, on a student overview |
| `GET /students/{id}/student-summaries` | `{student_id, summaries}`: only **released** student summaries (`released_at` set), each with `my_comments` (the student's own replies). No teacher comments, no `injection_suspected`. A student asking for another student: **403**. A teacher gets exactly what the student sees |
| `POST /student-summaries/{id}/comments` | Student only. Body `{"text": "≤ 1000 chars"}`. **201** `{comment_id, created_at, message: "Thank you, your teacher will see this."}`. Never calls the AI. **403** for anyone but that student, or a summary not yet released |
| `POST /classrooms/{id}/analyst/messages` | Body `{"text": "≤ 8000 chars"}`. Returns `text/event-stream`, passed through from the agentic service unbuffered. Events: `text` (`{"delta"}`), `tool` (`{"name"}`), `confirm` (`{"id", "tool", "args", "count"}`), `step` (`{"steps"}`), `error` (`{"type"}`), then `done`. If the agentic service drops mid-reply, the stream ends with `error` and `done`. **409** while the analyst is still answering |
| `POST /classrooms/{id}/analyst/confirmations/{confirmation_id}` | Body `{"decision": "approve" \| "edit" \| "reject", "args": {…}, "message": "…"}`. `args` (the confirm event's `args`, changed by the teacher) is required for `edit`; `message` (why, ≤ 2000 chars) is optional for `reject`. The analyst then carries on, so this also returns `text/event-stream`, like a message. **409** if that confirmation is not waiting |
| `GET /classrooms/{id}/analyst/thread` | `{messages: [{role: "teacher" \| "analyst", text}], report: {id, assignment_id, steps} \| null, pending_confirmation: {id, tool, args, count} \| null}`, passed through |
| `POST /classrooms/{id}/analyst/reports` | Body `{"assignment_id": "…"}`. **201** `{report_id}`; **422** if the assignment isn't in the class; **409** if a report is already open for it |
| `GET /classrooms/{id}/analyst/report` | `{classroom_id, report}`: the open report (`steps` snapshot with each step's status, `students` with `list` and `status`, `questions`), or `null`. For the progress strip |
| `GET /classrooms/{id}/reports` | `{classroom_id, reports}`: every report, newest first, with `status_label` (In progress, Done, Closed unfinished), `student_count`, `students_pending`, `question_count` |
| `GET /classrooms/{id}/reports/{report_id}` | One report with `students` and `questions`. **404** if it isn't this class's |

Access (NFR6): the four chat endpoints are for the class's **own teacher** only: **403** for admins,
students and other teachers. The backend adds the service token and the teacher id from the login
token, never from the browser's request, in the shape `contracts/agentic-api.yaml` gives: `teacher_id`
in the JSON body (messages, confirmations, reports) or the query string (thread). Agentic errors
(`{"error": {"message"}}`) reach the browser as `{"detail": message}` with the same status (401 from
the service becomes 502, other 5xx become 502). Report reads follow the normal class rules (teacher
of the class, or an admin).

The tables come from the agentic migration `V12__summaries_and_analyst.sql`. Until it is synced to
team `main`, the tests create them from `tests/fixtures/summaries_schema.sql`, a copy of V12 with
`IF NOT EXISTS` guards: the tests pass with or without V12, and the fixture can be deleted once V12
is on `main`.

## When something is down

| Situation | What the API returns |
|---|---|
| Database down or unreachable | `503 {"detail": "the database is not reachable"}` with `Retry-After: 5`, within `DB_CONNECT_TIMEOUT` seconds |
| A query runs longer than `DB_STATEMENT_TIMEOUT_MS` | `503 {"detail": "the database took too long to answer"}` |
| Agentic service down | `503` on "Review class" and the analyst chat only; every other page still works |

If "Review class" doesn't work:

| What you see | Cause | Fix |
|---|---|---|
| "the agentic service rejected our token" | `AGENTIC_API_TOKEN` differs between `Backend/.env` and the agentic service | make them the same and restart both |
| "the agentic service doesn't know this classroom" | wrong `LMS_SOURCE` for that class | `coursedir` for Periods 1 and 2, `jsonl` for 1.01 |
| Every review fails within a second (`ValueError`) | `VERIFY` is on without a `JEV_API_KEY` | set `VERIFY=0` |
| "Reviewing…" for a very long time | default rate limits | raise `LLM_RPM` and `REVIEW_CONCURRENCY` |
| The agentic log shows only `GET /runs/...` lines | normal: that's the backend asking for progress; the run's error is in `GET /runs/{id}` | |

`GET /health` checks both dependencies: `{"status": "ok" \| "degraded" \| "down", "database": ..., "agentic": ...}`.
It returns 200 for `ok` and `degraded` (agentic down, pages still work) and 503 for `down` (no database).

## Test

```bash
cd Backend
pytest -q
```

A run counts only with **0 failed and 0 skipped**. Tests that need data skip with a reason
(`pytest -rs` shows it) when the database or the demo data is missing: do steps 1 and 2 above.
Ordinary tests run as a test admin (`tests/conftest.py`); login and access tests send real tokens.

## Docker

```bash
docker build -t sass-backend .
docker run -p 8001:8001 --env-file .env sass-backend
```

## Layout

```
app/
  main.py        # creates the app, CORS, includes routers
  config.py      # settings from env / .env
  auth.py        # password hashing, login tokens, current_user / require_admin
  access.py      # who may see which classroom and student
  db.py          # query / execute with time limits; DatabaseUnavailable -> 503
  agentic_client.py  # the only code that calls the agentic service
  routers/       # one file per area: health, auth, classrooms, findings, concepts,
                 # peer_pairs, dashboard, class_views, reviews
migrations/      # the backend's own tables (app_user)
scripts/         # create_user.py
tests/
```

Port 8001 is used so it runs alongside the agentic service on 8000.
