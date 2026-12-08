"""The class analyst (spec 2026-12-03, "For the team", backend items 1, 2 and 6).

One AI analyst conversation per teacher and class, run by the agentic service. The backend:

- **proxies the chat** to the agentic service after checking the user is the class's own teacher,
  adding the service token and the teacher id from the login token (never from the request body).
  Replies stream back as server-sent events (SSE), passed through without buffering;
- **reads class reports** (the analyst's walk-through after each assignment review) straight from
  Postgres: the open report's steps, past reports, and each report's students and questions.

Tables `class_report`, `report_student` and `analyst_question` come from the agentic side's migration.
"""
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from app import agentic_client, db
from app.access import require_class_teacher, require_classroom
from app.agentic_client import AgenticError
from app.auth import CurrentUser, current_user

router = APIRouter(tags=["analyst"])

_CHAT = "use the class analyst"


def _proxy_error(err: AgenticError) -> HTTPException:
    return HTTPException(status_code=err.status, detail=err.message)


# ---------------------------------------------------------------- chat proxy


class Message(BaseModel):
    text: str = Field(..., max_length=8000)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("write a message")
        return v.strip()


def _sse(chunks) -> StreamingResponse:
    return StreamingResponse(chunks, media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/classrooms/{classroom_id}/analyst/messages")
def send_message(classroom_id: str, body: Message, user: CurrentUser = Depends(current_user)):
    """Send the teacher's message to the class analyst. The reply streams back as SSE, exactly as
    the agentic service sends it: `text` ({"delta"}), `tool` ({"name"}, e.g. to show "Reading
    findings…"), `confirm` ({"id", "tool", "args", "count"}), `step` ({"steps"}), `error` ({"type"})
    and finally `done`. Teacher of the class only: 403 for admins, students, other teachers;
    409 while the analyst is still answering an earlier message."""
    require_class_teacher(user, classroom_id, _CHAT)
    try:
        return _sse(agentic_client.analyst_stream(classroom_id, user.teacher_id, body.text))
    except AgenticError as err:
        raise _proxy_error(err) from None


class Confirmation(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    args: dict[str, Any] | None = Field(None, description="For 'edit': the write's new arguments "
                                        "(the `args` of the confirm event, changed by the teacher)")
    message: str | None = Field(None, max_length=2000, description="For 'reject': why, for the analyst")

    @model_validator(mode="after")
    def _edit_needs_args(self):
        if self.decision == "edit" and not self.args:
            raise ValueError("an edit needs the changed args")
        return self


@router.post("/classrooms/{classroom_id}/analyst/confirmations/{confirmation_id}")
def answer_confirmation(classroom_id: str, confirmation_id: str, body: Confirmation,
                        user: CurrentUser = Depends(current_user)):
    """Approve, edit or reject a write the analyst asked to make (save overviews, save a comment,
    close the report). The analyst then carries on, so the answer streams back as SSE like a
    message; 409 if that confirmation is not waiting any more."""
    require_class_teacher(user, classroom_id, _CHAT)
    try:
        return _sse(agentic_client.analyst_confirm(classroom_id, user.teacher_id, confirmation_id,
                                                   body.decision, body.args, body.message))
    except AgenticError as err:
        raise _proxy_error(err) from None


@router.get("/classrooms/{classroom_id}/analyst/thread")
def get_thread(classroom_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """The teacher's conversation with this class's analyst (`messages`), the open report's steps
    (`report`) and any write waiting for approval (`pending_confirmation`)."""
    require_class_teacher(user, classroom_id, _CHAT)
    try:
        return agentic_client.analyst_thread(classroom_id, user.teacher_id)
    except AgenticError as err:
        raise _proxy_error(err) from None


class StartReport(BaseModel):
    assignment_id: str


@router.post("/classrooms/{classroom_id}/analyst/reports", status_code=201)
def start_report(classroom_id: str, body: StartReport, user: CurrentUser = Depends(current_user)) -> dict:
    """Start a class report for one assignment (the "Review class" button opens the sidebar and
    calls this). 422 if the assignment isn't in this class."""
    require_class_teacher(user, classroom_id, _CHAT)
    if not db.query("SELECT 1 FROM assignment WHERE id = %s AND classroom_id = %s",
                    (body.assignment_id, classroom_id)):
        raise HTTPException(422, "that assignment isn't in this class")
    try:
        return agentic_client.analyst_start_report(classroom_id, user.teacher_id, body.assignment_id)
    except AgenticError as err:
        raise _proxy_error(err) from None


# ---------------------------------------------------------------- report reads (from Postgres)

_REPORT = """
    SELECT r.id, r.classroom_id, r.assignment_id, a.title AS assignment_title, r.teacher_id, r.status,
           r.steps, r.config_hash, r.carried_from, r.opened_at, r.closed_at
    FROM class_report r JOIN assignment a ON a.id = r.assignment_id
"""
STATUS_LABELS = {"open": "In progress", "closed": "Done", "incomplete": "Closed unfinished"}


def _report(r: dict) -> dict:
    return {
        "report_id": str(r["id"]), "classroom_id": r["classroom_id"], "assignment_id": r["assignment_id"],
        "assignment_title": r["assignment_title"], "teacher_id": r["teacher_id"],
        "status": r["status"], "status_label": STATUS_LABELS[r["status"]], "steps": r["steps"],
        "config_hash": r["config_hash"],
        "carried_from": str(r["carried_from"]) if r["carried_from"] else None,
        "opened_at": r["opened_at"], "closed_at": r["closed_at"],
    }


def _detail(r: dict) -> dict:
    """A report with its student lists and the analyst's questions for the teacher."""
    students = db.query("""
        SELECT student_id, list, status, note FROM report_student
        WHERE report_id = %s ORDER BY list, student_id
    """, (r["id"],))
    questions = db.query("""
        SELECT id, student_id, question, reason, status, answer, created_at FROM analyst_question
        WHERE report_id = %s ORDER BY created_at, id
    """, (r["id"],))
    return _report(r) | {
        "students": students,
        "questions": [q | {"question_id": str(q.pop("id"))} for q in questions],
    }


@router.get("/classrooms/{classroom_id}/analyst/report")
def open_report(classroom_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """The class's open report, for the progress strip at the top of the sidebar: each step with
    its status (from the report's snapshot), the students to cover and the open questions.
    `report` is null when no report is open."""
    require_classroom(user, classroom_id)
    rows = db.query(_REPORT + " WHERE r.classroom_id = %s AND r.status = 'open' ORDER BY r.opened_at DESC LIMIT 1",
                    (classroom_id,))
    return {"classroom_id": classroom_id, "report": _detail(rows[0]) if rows else None}


@router.get("/classrooms/{classroom_id}/reports")
def past_reports(classroom_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """Every class report, newest first, with how many students and questions each covered."""
    require_classroom(user, classroom_id)
    rows = db.query(f"""
        SELECT x.*,
               (SELECT count(*) FROM report_student s WHERE s.report_id = x.id) AS student_count,
               (SELECT count(*) FROM report_student s WHERE s.report_id = x.id AND s.status = 'pending')
                   AS students_pending,
               (SELECT count(*) FROM analyst_question q WHERE q.report_id = x.id) AS question_count
        FROM ({_REPORT} WHERE r.classroom_id = %s) x
        ORDER BY x.opened_at DESC
    """, (classroom_id,))
    return {"classroom_id": classroom_id, "reports": [
        _report(r) | {"student_count": r["student_count"], "students_pending": r["students_pending"],
                      "question_count": r["question_count"]}
        for r in rows
    ]}


@router.get("/classrooms/{classroom_id}/reports/{report_id}")
def report_detail(classroom_id: str, report_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """One report in full: steps, students (discussed, skipped with a note, or pending) and questions."""
    require_classroom(user, classroom_id)
    try:
        uuid.UUID(report_id)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "report not found") from None
    rows = db.query(_REPORT + " WHERE r.id = %s AND r.classroom_id = %s", (report_id, classroom_id))
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "report not found")
    return _detail(rows[0])
