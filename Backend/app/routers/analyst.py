"""The class analyst chat (spec 2026-12-03, "For the team", backend items 1 and 6).

One AI analyst conversation per teacher and class, run by the agentic service. The backend:

- **proxies the chat** to the agentic service after checking the user is the class's own teacher,
  adding the service token and the teacher id from the login token (never from the request body).
  Replies stream back as server-sent events (SSE), passed through without buffering.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from app import agentic_client, db
from app.access import require_class_teacher
from app.agentic_client import AgenticError
from app.auth import CurrentUser, current_user

router = APIRouter(tags=["analyst"])

_CHAT = "use the class analyst"


def _proxy_error(err: AgenticError) -> HTTPException:
    return HTTPException(status_code=err.status, detail=err.message)


# ---------------------------------------------------------------- chat proxy


class Message(BaseModel):
    message: str = Field(..., max_length=4000)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("write a message")
        return v.strip()


@router.post("/classrooms/{classroom_id}/analyst/messages")
def send_message(classroom_id: str, body: Message, user: CurrentUser = Depends(current_user)):
    """Send the teacher's message to the class analyst. The reply streams back as SSE (text, tool
    activity such as "Reading Jordan's findings…", confirmation requests, step changes), exactly as
    the agentic service sends it. Teacher of the class only: 403 for admins, students, other teachers."""
    require_class_teacher(user, classroom_id, _CHAT)
    try:
        chunks = agentic_client.analyst_stream(classroom_id, user.teacher_id, {"message": body.message})
    except AgenticError as err:
        raise _proxy_error(err) from None
    return StreamingResponse(chunks, media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class Confirmation(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    text: str | None = Field(None, max_length=8000, description="The teacher's edited text, for 'edit'")

    @model_validator(mode="after")
    def _edit_needs_text(self):
        if self.decision == "edit" and not (self.text or "").strip():
            raise ValueError("an edit needs the edited text")
        return self


@router.post("/classrooms/{classroom_id}/analyst/confirmations/{confirmation_id}")
def answer_confirmation(classroom_id: str, confirmation_id: str, body: Confirmation,
                        user: CurrentUser = Depends(current_user)) -> dict:
    """Approve, edit or reject a write the analyst asked to make (save overviews, save a comment,
    close the report). The agentic service's answer is passed back; 409 if it was already answered."""
    require_class_teacher(user, classroom_id, _CHAT)
    try:
        return agentic_client.analyst_confirm(classroom_id, user.teacher_id, confirmation_id,
                                              body.model_dump(exclude_none=True))
    except AgenticError as err:
        raise _proxy_error(err) from None


@router.get("/classrooms/{classroom_id}/analyst/thread")
def get_thread(classroom_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """The teacher's conversation with this class's analyst, and the open report's status."""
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
