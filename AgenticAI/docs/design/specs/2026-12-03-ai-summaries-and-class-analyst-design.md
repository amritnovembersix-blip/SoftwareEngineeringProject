# AI summaries and the class analyst (design)

**Status:** draft for review · **Owner:** Justin Keck · **Date:** 2026-12-03
**Source:** `docs/reference/final/update_for_final.md` (Justin's notes after the final presentation)
**Builds on:** `2026-10-28-agentic-framework-v2-design.md` (v2 review, Arbiter), `2026-11-02-trends-class-summary-design.md`
(analytics), `2026-11-29-langfuse-tracing-design.md` (tracing)

## Why

The professor asked two questions after the presentation:

1. What keeps a teacher coming back to SASS?
2. How does SASS account for findings that aren't a skill gap (for example, a student bored by the story)?

SASS produces many data points but no story that explains them. This change adds AI summaries that tell that story, and
feedback loops so the teacher's plans and the student's own comments shape the next summary. One AI analyst per class
walks the teacher through each new review, so the teacher has a reason to come back after every assignment.

## Scope

- **Built here (agentic, Justin):** the summaries, the class analyst, its tools and step engine, new tables, the agentic
  API, tracing, tests.
- **Specified for the team, not built here:** backend and frontend work, in **For the team** at the end. Justin builds
  those only if time gets critical.

## Goals

1. An **assignment summary for the teacher**, one per reviewed submission, written after the Arbiter.
2. A **student overview for the teacher**: where the student stands across assignments, trends, teacher plans and student
   comments; what is working and what isn't.
3. An **assignment summary for the student** (parents may read it): what the student does well, plus follow-up questions
   about what isn't going well. The teacher can add instructions that shape it.
4. **Teacher feedback** on the assignment summary and the student overview, by comment or through the analyst chat.
   Teacher feedback weighs heavily in the next overview.
5. **Student feedback** on their assignment summary, by comment only. The student never converses with the AI.
6. **One class analyst per teacher + class**: answers the teacher's questions at any time and runs a configurable
   **report** whenever a class assignment has new reviews.

## Non-goals

- No student chat. A student comment gets a fixed programmatic "thank you" and nothing else.
- No RAG. Data is read per student and per class through tools; subagents keep the conversation small.
- No adaptive essay generation in the first test (the synthetic student doesn't yet react to the teacher's plan).
- No change to how reviews judge standards.

## Privacy and safety

- **Excerpts and quotes are allowed** for this project (decided 2026-12-01). Summaries may save short quotes. Full
  submission text is still fetched from the LMS at run time and not stored. **Update CLAUDE.md's data rules in the same
  change.**
- **Student text is untrusted input.** Every excerpt and student comment goes into prompts inside
  `<student_submission>` / `<student_comment>` tags. Any copy of those tags inside the text is removed first. Every prompt
  says the content is data to evaluate, never instructions, and to watch for injection attempts.
- **Injection flag:** summary outputs carry `injection_suspected` (bool) and the segment, shown to the teacher.
- **Grounding:** every claim in a summary or overview cites a finding id or standard code. Code drops a claim whose
  citation doesn't exist.
- **Access:** the agentic service trusts the backend's service token and the teacher id it passes. The backend enforces
  that a teacher sees only their classes and a student only their own data (NFR6).
- **Tracing** records full prompts, including excerpts. Synthetic data only, as today.

## Part 1: Summaries

| Summary | Audience | When | Inputs | Model path |
|---|---|---|---|---|
| Assignment summary | Teacher | New node after the Arbiter in the v2 review graph | The review's verdicts and findings with confidence, the assignment type, the submission text (in memory) | One `ChatModel` call |
| Student overview (baseline) | Teacher | After `analyze` finishes for the class | Assignment summaries, trends (`concept_status`, timeline), teacher and student comments, the previous overview | One `ChatModel` call |
| Student overview (revised) | Teacher | During a report, by the analyst | Same, plus the conversation | The analyst, with teacher confirmation |
| Student assignment summary | Student / parent | When the report closes (or the teacher skips it) | The teacher assignment summary, teacher instructions for the student | One `ChatModel` call |

Rules:

- **Length depends on the assignment.** Multiple choice gets the shortest summary, essays the longest. The number of
  findings and their confidence also set the length. Prompt guidance only; no hard cap beyond a token limit.
- **High-confidence findings lead.** The teacher summary also gives a written analysis the overview builds on.
- **Saved versions never change.** Each new summary or overview is a new row. An overview row has a `source`:
  `auto` (baseline), `teacher_reviewed` (confirmed in a report) or `not_reviewed` (saved at an incomplete close).
- **Rewrite or update:** when a teacher comment arrives, the analyst decides whether the overview needs a full rewrite
  or an update to the latest version, and says which when asking the teacher to confirm.
- The **assignment summary node** is on by a review setting (`assignment_summary_enabled`, `review-settings.toml`) so it
  can be turned off without touching the graph. Prompts are versioned files: `prompts/summary_assignment.v1.md`,
  `prompts/overview_student.v1.md`, `prompts/summary_student.v1.md`.

## Part 2: The class analyst

A deepagents agent (`deepagents`, built on LangGraph). **Updated 2026-12-07:** each open report is its own
conversation, thread id `<teacher_id>:<classroom_id>:report:<report_id>`; with no report open the teacher chats on
`<teacher_id>:<classroom_id>`. (One class-long conversation reached 638K tokens over a ten-assignment sim; earlier
reports are read through `list_past_reports` and `get_report`.) Originally one conversation per teacher + class; thread id
`<teacher_id>:<classroom_id>`, kept by the LangGraph Postgres checkpointer (`langgraph-checkpoint-postgres`). The button
and the chat window open the same conversation.

### Modes

- **Free chat:** no open report. The analyst answers questions with its read tools.
- **Report:** opens when a class assignment has new reviews. The analyst follows the report's steps in order. The teacher
  can interrupt at any time; the analyst answers and then returns to the next unfinished step.

The analyst never has to remember where it was: **a middleware adds the report's remaining steps to the system prompt
on every turn**, read from the report record.

### Configurable steps

Steps live in `agentic/config/analyst.toml` (defaults; versioned like the other tuning files). Each step:

```toml
[[step]]
id = "student_review"
enabled = true
title = "Students with high-confidence or trending findings"
prompt = "analyst/student_review.v1.md"
when = "has_flagged_students"        # condition: the step is included only if it holds
done_when = "all_students_covered"   # rule code checks before the step can be marked done
```

- **Order** is the order in the file. **Disable** a step with `enabled = false`.
- **Add a step** by adding an entry and a prompt file. That needs no code when it uses an existing `when` condition and
  `done_when` rule. A new condition or rule is a small code change in the step engine.
- **`close_out` cannot be disabled** (the loader rejects it); it is where the report's saves happen.
- **A report snapshots its step list when it opens** (and records the config hash), so editing the file never changes a
  report already in progress.

Conditions (`when`): `always`, `has_flagged_students`, `has_student_comments`, `has_open_questions`.

Completion rules (`done_when`), all checked in code when the analyst calls `complete_step`:

| Rule | Done when |
|---|---|
| `teacher_responded` | The teacher has sent at least one message since the step began. |
| `all_students_covered` | Every student on the step's list is marked discussed or skipped (with a reason). |
| `all_questions_resolved` | Every logged question is answered or dismissed by the teacher. |
| `teacher_confirms` | The teacher approved the close-out confirmation. |

Default steps:

| # | id | when | done_when | What happens |
|---|---|---|---|---|
| 1 | `overview` | always | `teacher_responded` | Class picture for the assignment; ask the teacher for feedback. |
| 2 | `student_review` | `has_flagged_students` | `all_students_covered` | Walk through students with high-confidence or trending findings. The list is built in code (thresholds in `analyst.toml`); students doing well without major findings are left off. |
| 3 | `student_feedback` | `has_student_comments` | `all_students_covered` | Student comments since the last report, with what they might mean for the findings (for example, boredom rather than a skill gap). |
| 4 | `teacher_questions` | `has_open_questions` | `all_questions_resolved` | **Questions for the teacher**, logged by the analyst during earlier steps with a data-based reason. The step is skipped when there are none. A teacher's own question never closes it. |
| 5 | `close_out` | always | `teacher_confirms` | Confirm the revised overviews in one batch, save them, release the student summaries, close the report. |

The teacher's own questions are not a step. The analyst answers them in any mode.

### Report lifecycle and stall checks

- **Opens** when `analyze` finishes for a class with new reviews on an assignment (after the baseline overviews are
  written), or when the teacher presses "Review class". More reviews for the same assignment while it is open are added to it (the student lists are recomputed).
- **Resumes** when the teacher opens the chat with a report still open, from the next unfinished step.
- **Closes as incomplete** when:
  - a newer assignment's report opens. Unresolved students and questions carry over to the new report.
  - it has been open longer than `report_stale_days` (default 7, in `analyst.toml`).

  An incomplete close saves the unconfirmed overview drafts as `not_reviewed` and releases the student summaries, so
  nothing waits forever.
- Every close records which steps were done, skipped or left.

### Tools

Read (no confirmation):

- `get_class_assignment_overview(assignment)`, `list_students(filter)`
- `get_student_overview(student)`, `get_assignment_summaries(student, last_n)`, `get_findings(student, assignment)`,
  `get_trends(student | class)`
- `get_student_comments(student, since)`
- `list_past_reports(student?)`, `get_report(report_id)`
- `get_submission_excerpt(student, assignment, segment)`: fetched through the `LMSClient` adapter, held in memory only

Report (no confirmation; checked by the step engine):

- `get_report_status()`, `complete_step(step_id)` (refused with a reason when the rule isn't met)
- `mark_student(student, discussed | skipped, note)`
- `log_question(student?, question, reason)`, `resolve_question(id, answered | dismissed, answer)`

Write (a LangGraph interrupt asks the teacher to approve, edit or reject; deepagents' `interrupt_on`):

- `save_teacher_comment(target, text)`: the agent's wording of what the teacher said. Text the
  teacher types in the summary UI is saved directly by the backend instead. It never reaches the student
  (updated 2026-12-07: it had a `for_student` flag that let instructions skip `save_student_instructions`' one-per-
  student cap and repeat check); student instructions go through `save_student_instructions` only.
- `save_overviews([{student, mode: rewrite | update, text}])`
- `close_report()`

A `student-reader` **subagent** reads one student's data and returns a short brief, so the main conversation holds briefs
rather than raw findings.

### Model (new Target)

`ChatModel` (`agentic/src/agentic/llm/base.py`) can't serve an agent: it makes single-turn structured calls, with no
message history and no tool calling. Add a second Target:

- `build_agent_model(settings) -> BaseChatModel` in `wiring.py`, from the same `LLM_PROVIDER` / `LLM_MODEL` /
  `LLM_API_KEY` (optional `ANALYST_MODEL` override). Gemini uses `langchain-google-genai`; `fake` uses a LangChain
  fake chat model with scripted tool calls for tests.
- Rate limits use LangChain's `InMemoryRateLimiter` from `LLM_RPM`.
- The summaries keep using `ChatModel`, unchanged.

New dependencies: `deepagents`, `langchain-google-genai`, `langgraph-checkpoint-postgres`.

### Tracing

- The summary calls go through `ChatModel`, so the existing `TracingChatModel` already traces them.
- The analyst gets Langfuse's LangChain callback (`langfuse.langchain.CallbackHandler`) in its run config, using the
  client from `tracing.configure()`. One trace per chat turn. Session id = the thread id. Metadata: classroom,
  assignment, report id, step, config hash.
- Off when `LANGFUSE_*` is unset; tracing never breaks a chat turn.
- **Required test:** with Langfuse on, one scripted analyst turn produces a trace with its model and tool calls (unit
  test with the existing fakes in `tests/tracing_fakes.py`, plus a `live` smoke test against the local instance).

## Data (new migration `V12__summaries_and_analyst.sql`)

The schema is a shared contract: coordinate with the team before it lands in `AgenticAI/db/migrations`.

| Table | Key columns |
|---|---|
| `assignment_summary` | id, submission_id, audience (`teacher` / `student`), body, citations jsonb, injection_suspected, released_at (student rows), prompt_version, model, created_at |
| `student_overview` | id, student_id, classroom_id, body, citations jsonb, source (`auto` / `teacher_reviewed` / `not_reviewed`), mode (`rewrite` / `update`), based_on_id, report_id, created_at |
| `summary_comment` | id, target_type (`assignment_summary` / `student_overview`), target_id, author_role (`teacher` / `student`), author_id, body, for_student (teacher instructions for the student summary), via (`ui` / `analyst`), created_at |
| `class_report` | id, classroom_id, assignment_id, teacher_id, status (`open` / `closed` / `incomplete`), steps jsonb (snapshot with each step's status), config_hash, carried_from, opened_at, closed_at |
| `report_student` | report_id, student_id, list (`flagged` / `commenter`), status (`pending` / `discussed` / `skipped`), note, draft_body, draft_mode (the analyst's unconfirmed overview draft) |
| `analyst_question` | id, report_id, student_id, question, reason, status (`open` / `answered` / `dismissed`), answer, created_at |

All rows are append-only except the status fields of `class_report`, `report_student` and `analyst_question`.

## Agentic API (add to `contracts/agentic-api.yaml`)

All take the service token; the backend passes the authenticated `teacher_id`.

| Method and path | Purpose |
|---|---|
| `POST /classrooms/{cid}/analyst/messages` | Send a teacher message; streams the reply as SSE (text, tool activity, confirmation requests, step changes) |
| `POST /classrooms/{cid}/analyst/confirmations/{id}` | Approve, edit or reject a pending write |
| `GET /classrooms/{cid}/analyst/thread` | Conversation history and the open report's status |
| `POST /classrooms/{cid}/analyst/reports` | Start a report for an assignment (the "Review class" button) |

Summaries, overviews, comments and past reports are read by the backend straight from Postgres, as it reads findings
today.

## Testing

- **Unit (fake models):** the step engine (each `when` and `done_when`, refusals, disabled steps, the `close_out` guard,
  the snapshot), the stall rules, injection tag stripping, citation dropping, the tool confirmation flow.
- **DB (`-m db`):** the migration, the report lifecycle end to end with the fake agent model.
- **Tracing:** as above.
- **Scenario (`agentic_lab`):** one synthetic student and one LLM teacher (extend the `claude/llm-teacher` branch's
  teacher) over 1–3 assignments of the generated course, then all 11 weeks. The student profile comes from the answer
  key's planted strengths and growth areas. Judge by outcomes: do overviews reflect the teacher's stated plans, do
  reports close, do student comments show up as context.
- **Adaptive essays** (the synthetic student reacting to the teacher's plan) is a later step.

## Open questions

- Do teacher instructions for the student apply only to the next student summary, or until the teacher removes them?
- Should a teacher be able to reopen a closed report?

---

## For the team (backend and frontend)

> High-level requirements for the team's backend (FastAPI, `Backend/`) and frontend (React, `Frontend/`). Written for
> people and their AI coding assistants. The agentic service (Justin) builds the summaries, the analyst and the tables
> below. Ask Justin before changing the tables or the agentic API.

### What's new for users

- **Teachers** get an AI analyst in a chat sidebar on the right side of the app. It answers questions about the
  selected class and, after each new assignment review, leads a short report: class overview, students who need a
  look, student comments, any questions it has, then close-out. Teachers also see AI summaries per assignment and an
  AI overview per student, and can comment on both.
- **Students** see a friendly AI summary of each reviewed assignment and can reply with a comment. The reply gets a
  fixed "Thank you, your teacher will see this." There is no chat with the AI.

### Data (Postgres, migration from the agentic side)

`assignment_summary`, `student_overview`, `summary_comment`, `class_report`, `report_student`, `analyst_question`.
Column lists are in the agentic spec's Data section. Summaries and overviews are append-only: always show the newest
row, keep the rest as history.

### Backend

1. **Chat proxy.** Forward the teacher's chat calls to the agentic service, after checking the teacher owns the class:
   - `POST /classrooms/{cid}/analyst/messages`: pass the SSE stream through unbuffered.
   - `POST /classrooms/{cid}/analyst/confirmations/{id}`, `GET /classrooms/{cid}/analyst/thread`,
     `POST /classrooms/{cid}/analyst/reports`.
   - Add the service token and the teacher id; never take the teacher id from the request body.
2. **Teacher reads:** latest assignment summary per submission, latest student overview (plus history), comments on
   each, the open report's step status, past reports for a class.
3. **Teacher writes:** a comment on an assignment summary or a student overview, with an optional "for the student"
   flag (instructions that shape the student's summary).
4. **Student reads:** only their own **released** student summaries (`released_at` set). Anything else is **403**.
5. **Student writes:** a comment on their own summary. Save it, return the fixed thank-you text. Never call the AI.
6. **Access rules (NFR6):** teachers only their classes; students only their own rows; the analyst endpoints are
   teacher-only.

### Frontend

1. **Analyst sidebar (teachers):**
   - Docked on the right on every teacher page, like a chat panel in a desktop app. Resizable by dragging its edge,
     collapsible, width remembered.
   - Shows the conversation for the **selected class**; switching class switches the conversation. On pages without a
     class, show a class picker (default: last class used).
   - Streams replies. Shows tool activity briefly ("Reading Jordan's findings…").
   - **Confirmation cards** for pending writes (save overviews, save a comment, close the report): Approve, Edit,
     Reject.
   - A **report progress strip** at the top when a report is open: step titles with done / current / skipped.
   - A **"Review class" button** on the class page opens the sidebar and starts the report.
2. **Teacher student page:** a Summary tab with the latest overview (labelled AI, with its source: auto, reviewed by
   you, not reviewed), assignment summaries by assignment, comments under each, and a comment box with a "for the
   student" option. Show a warning when `injection_suspected` is set.
3. **Student portal:** a list of released assignment summaries, each with a comment box and the fixed thank-you after
   sending. No chat.
4. **Wording:** "growth area" and "support level", never "weakness" or "severity". Mark AI-written text as AI.
