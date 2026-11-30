"""FR6, teacher side: a teacher schedules a
meeting with a student in their class, about a skill, and can cancel it. Students read their own.

Table `meeting` comes from Backend/migrations/002_backend_additions.sql. Notes are short teacher notes
(at most 200 characters), never student work.
"""
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app import db
from app.access import own_classrooms, require_classroom, require_student
from app.auth import CurrentUser, current_user
from app.routers.concepts import _skill_code

router = APIRouter(tags=["meetings"])

STATUS_LABELS = {"scheduled": "Scheduled", "cancelled": "Cancelled"}

_SQL = """
    SELECT m.id, m.classroom_id, m.student_id, m.teacher_id, m.concept_code, m.starts_at, m.note,
           m.status, m.created_by, m.created_at, meta.concept AS concept_name
    FROM meeting m
    LEFT JOIN LATERAL (
        SELECT st.concept FROM standard st
        WHERE st.code = m.concept_code OR st.code LIKE m.concept_code || '.%%'
        ORDER BY st.code LIMIT 1
    ) meta ON true
"""
# upcoming meetings first (soonest first), then past and cancelled ones (latest first)
_ORDER = " ORDER BY (m.status = 'scheduled' AND m.starts_at >= now()) DESC, " \
         "CASE WHEN m.status = 'scheduled' AND m.starts_at >= now() THEN m.starts_at END, m.starts_at DESC"


def _shape(r: dict) -> dict:
    return {
        "meeting_id": str(r["id"]), "classroom_id": r["classroom_id"], "student_id": r["student_id"],
        "teacher_id": r["teacher_id"], "concept_code": r["concept_code"],
        "skill_code": _skill_code(r["concept_code"]) if r["concept_code"] else None,
        "concept_name": r["concept_name"], "starts_at": r["starts_at"], "note": r["note"],
        "status": r["status"], "status_label": STATUS_LABELS[r["status"]],
        "created_by": r["created_by"], "created_at": r["created_at"],
    }


def _teacher_of(user: CurrentUser, classroom_id: str) -> None:
    """Only the class's own teacher schedules or cancels (a principal can look, not book)."""
    require_classroom(user, classroom_id)
    if user.is_admin or not user.teacher_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only the class's teacher can schedule meetings")


class NewMeeting(BaseModel):
    classroom_id: str
    student_id: str
    starts_at: datetime
    concept_code: str | None = None
    note: str = Field("", max_length=200)


@router.post("/meetings", status_code=201)
def schedule(body: NewMeeting, user: CurrentUser = Depends(current_user)) -> dict:
    """Schedule a meeting. 403 unless you teach the class; 422 if the student isn't in it, or the time
    isn't in the future."""
    _teacher_of(user, body.classroom_id)
    if not db.query("SELECT 1 FROM enrollment WHERE classroom_id = %s AND student_id = %s",
                    (body.classroom_id, body.student_id)):
        raise HTTPException(422, "that student isn't in this class")
    starts = body.starts_at if body.starts_at.tzinfo else body.starts_at.replace(tzinfo=timezone.utc)
    if starts <= datetime.now(timezone.utc):
        raise HTTPException(422, "pick a time in the future")
    new_id = db.execute("""
        INSERT INTO meeting (classroom_id, student_id, teacher_id, concept_code, starts_at, note, created_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
    """, (body.classroom_id, body.student_id, user.teacher_id, body.concept_code or None, starts,
          body.note.strip(), user.email))[0]["id"]
    return _shape(db.query(_SQL + " WHERE m.id = %s", (new_id,))[0])


@router.get("/classrooms/{classroom_id}/meetings")
def class_meetings(classroom_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """Every meeting in this class, upcoming first."""
    require_classroom(user, classroom_id)
    rows = db.query(_SQL + " WHERE m.classroom_id = %s" + _ORDER, (classroom_id,))
    return {"classroom_id": classroom_id, "meetings": [_shape(r) for r in rows]}


@router.get("/students/{student_id}/meetings")
def student_meetings(student_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """One student's meetings, in the classes the user may see (a student reads their own)."""
    require_student(user, student_id)
    scope, params = own_classrooms(user, "m.classroom_id")
    rows = db.query(_SQL + f" WHERE m.student_id = %s AND {scope}" + _ORDER, (student_id, *params))
    return {"student_id": student_id, "meetings": [_shape(r) for r in rows]}


class Change(BaseModel):
    status: Literal["cancelled"]


@router.patch("/meetings/{meeting_id}")
def cancel(meeting_id: str, change: Change, user: CurrentUser = Depends(current_user)) -> dict:
    """Cancel a meeting. 404 unknown, 403 not your class, 409 already cancelled."""
    try:
        uuid.UUID(meeting_id)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "meeting not found") from None
    found = db.query("SELECT classroom_id FROM meeting WHERE id = %s", (meeting_id,))
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "meeting not found")
    _teacher_of(user, found[0]["classroom_id"])
    if not db.execute("UPDATE meeting SET status = %s WHERE id = %s AND status = 'scheduled' RETURNING id",
                      (change.status, meeting_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "this meeting was already cancelled")
    return _shape(db.query(_SQL + " WHERE m.id = %s", (meeting_id,))[0])
