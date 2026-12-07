"""AI summaries and comments (spec 2026-12-03, "For the team", backend items 2 to 6).

The agentic service writes the summaries; the backend only reads them and saves comments.

- **Teachers** read the AI summary of each reviewed assignment and the AI overview of each student,
  with every comment on them, and comment on both. A comment can be marked "for the student": an
  instruction that shapes the student's own summary.
- **Students** read only their own **released** student summaries (`released_at` set) and reply
  with a comment. The reply is saved and answered with a fixed thank-you. The AI is never called.

Tables (`assignment_summary`, `student_overview`, `summary_comment`) come from the agentic side's
migration. Summaries and overviews are append-only: the newest row is shown, older rows are history.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from app import db
from app.access import own_classrooms, require_class_teacher, require_student
from app.auth import CurrentUser, current_user

router = APIRouter(tags=["summaries"])

STUDENT_THANKS = "Thank you, your teacher will see this."
SOURCE_LABELS = {"auto": "Auto", "teacher_reviewed": "Reviewed by you", "not_reviewed": "Not reviewed"}


def _uuid_or_404(value: str, what: str) -> None:
    try:
        uuid.UUID(value)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found") from None


def _teachers_only(user: CurrentUser) -> None:
    """The teacher views (findings behind the summary, overviews, every comment) are not for students."""
    if user.is_student:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "students see only their own released summaries")


def _comment(r: dict) -> dict:
    return {
        "comment_id": str(r["id"]), "target_type": r["target_type"], "target_id": str(r["target_id"]),
        "author_role": r["author_role"], "author_id": r["author_id"], "body": r["body"],
        "for_student": r["for_student"], "via": r["via"], "created_at": r["created_at"],
    }


def _comments(target_type: str, target_ids: list) -> list[dict]:
    if not target_ids:
        return []
    rows = db.query("""
        SELECT id, target_type, target_id, author_role, author_id, body, for_student, via, created_at
        FROM summary_comment WHERE target_type = %s AND target_id = ANY(%s::uuid[])
        ORDER BY created_at, id
    """, (target_type, [str(t) for t in target_ids]))
    return [_comment(r) for r in rows]


def _summary(r: dict | None) -> dict | None:
    if r is None:
        return None
    return {
        "summary_id": str(r["id"]), "audience": r["audience"], "body": r["body"],
        "citations": r["citations"], "injection_suspected": r["injection_suspected"],
        "released_at": r["released_at"], "prompt_version": r["prompt_version"], "model": r["model"],
        "created_at": r["created_at"], "ai_written": True,
    }


# ---------------------------------------------------------------- teacher reads


@router.get("/students/{student_id}/assignment-summaries")
def assignment_summaries(
    student_id: str,
    classroom_id: str | None = Query(None, description="Only this classroom's assignments"),
    assignment_id: str | None = Query(None, description="Only this assignment"),
    user: CurrentUser = Depends(current_user),
) -> dict:
    """The AI summary of each reviewed assignment, newest assignment first (teachers and admins).

    Per assignment: the latest teacher summary (`teacher_summary`), the latest student version and
    whether it has been released (`student_summary`), how many versions exist, and every comment on
    either (teacher comments, teacher instructions `for_student`, and the student's replies).
    Show a warning when `injection_suspected` is true: the student's text may have tried to steer the AI.
    """
    _teachers_only(user)
    require_student(user, student_id)
    scope, params = own_classrooms(user, "a.classroom_id")
    subs = db.query(f"""
        SELECT s.id AS submission_id, s.attempt, s.submitted_at, s.reviewed_at,
               a.id AS assignment_id, a.title AS assignment_title, a.submission_type, a.due_at,
               a.classroom_id
        FROM submission s JOIN assignment a ON a.id = s.assignment_id
        WHERE s.student_id = %s AND s.review_status = 'succeeded' AND s.superseded_at IS NULL
          AND (%s::text IS NULL OR a.classroom_id = %s)
          AND (%s::text IS NULL OR a.id = %s)
          AND {scope}
          AND EXISTS (SELECT 1 FROM assignment_summary x WHERE x.submission_id = s.id)
        ORDER BY a.due_at DESC NULLS LAST, s.submitted_at DESC
    """, (student_id, classroom_id, classroom_id, assignment_id, assignment_id, *params))
    if not subs:
        return {"student_id": student_id, "assignments": []}

    rows = db.query("""
        SELECT id, submission_id, audience, body, citations, injection_suspected, released_at,
               prompt_version, model, created_at
        FROM assignment_summary WHERE submission_id = ANY(%s::uuid[])
        ORDER BY created_at DESC, id DESC
    """, ([str(s["submission_id"]) for s in subs],))
    by_sub: dict = {}
    for r in rows:
        by_sub.setdefault(r["submission_id"], []).append(r)

    out = []
    for s in subs:
        versions = by_sub.get(s["submission_id"], [])
        teacher = next((v for v in versions if v["audience"] == "teacher"), None)
        student = next((v for v in versions if v["audience"] == "student"), None)
        out.append({
            "assignment_id": s["assignment_id"], "assignment_title": s["assignment_title"],
            "submission_type": s["submission_type"], "classroom_id": s["classroom_id"],
            "due_at": s["due_at"], "attempt": s["attempt"], "reviewed_at": s["reviewed_at"],
            "teacher_summary": _summary(teacher),
            "student_summary": _summary(student),
            "student_summary_released": bool(student and student["released_at"]),
            "teacher_versions": sum(v["audience"] == "teacher" for v in versions),
            "comments": _comments("assignment_summary", [v["id"] for v in versions]),
        })
    return {"student_id": student_id, "assignments": out}


def _overview(r: dict) -> dict:
    return {
        "overview_id": str(r["id"]), "body": r["body"], "citations": r["citations"],
        "source": r["source"], "source_label": SOURCE_LABELS[r["source"]], "mode": r["mode"],
        "based_on_id": str(r["based_on_id"]) if r["based_on_id"] else None,
        "report_id": str(r["report_id"]) if r["report_id"] else None,
        "created_at": r["created_at"], "ai_written": True,
    }


@router.get("/students/{student_id}/overview")
def student_overview(
    student_id: str,
    classroom_id: str | None = Query(None, description="Only this classroom's overview"),
    user: CurrentUser = Depends(current_user),
) -> dict:
    """The AI overview of a student, one per class the user may see (teachers and admins).

    `latest` is the newest version; `history` the older ones, newest first. `source_label` says who
    has seen it: Auto (written after analysis), Reviewed by you (confirmed in a class report) or
    Not reviewed (saved when a report closed unfinished). `comments` covers every version.
    """
    _teachers_only(user)
    require_student(user, student_id)
    scope, params = own_classrooms(user, "o.classroom_id")
    rows = db.query(f"""
        SELECT o.id, o.classroom_id, c.name AS classroom_name, o.body, o.citations, o.source, o.mode,
               o.based_on_id, o.report_id, o.created_at
        FROM student_overview o JOIN classroom c ON c.id = o.classroom_id
        WHERE o.student_id = %s AND (%s::text IS NULL OR o.classroom_id = %s) AND {scope}
        ORDER BY c.name, o.created_at DESC, o.id DESC
    """, (student_id, classroom_id, classroom_id, *params))
    classes: dict = {}
    for r in rows:
        classes.setdefault(r["classroom_id"], {"name": r["classroom_name"], "rows": []})["rows"].append(r)
    return {"student_id": student_id, "overviews": [
        {
            "classroom_id": cid, "classroom_name": c["name"],
            "latest": _overview(c["rows"][0]),
            "history": [_overview(r) for r in c["rows"][1:]],
            "comments": _comments("student_overview", [r["id"] for r in c["rows"]]),
        }
        for cid, c in classes.items()
    ]}


# ---------------------------------------------------------------- teacher writes


class TeacherComment(BaseModel):
    text: str = Field(..., max_length=2000)
    for_student: bool = Field(False, description="An instruction that shapes the student's summary")

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("write a comment")
        return v.strip()


def _save_comment(target_type: str, target_id: str, role: str, author_id: str, text: str,
                  for_student: bool) -> dict:
    row = db.execute("""
        INSERT INTO summary_comment (target_type, target_id, author_role, author_id, body, for_student, via)
        VALUES (%s, %s, %s, %s, %s, %s, 'ui')
        RETURNING id, target_type, target_id, author_role, author_id, body, for_student, via, created_at
    """, (target_type, target_id, role, author_id, text, for_student))[0]
    return _comment(row)


@router.post("/assignment-summaries/{summary_id}/comments", status_code=201)
def comment_on_assignment_summary(summary_id: str, body: TeacherComment,
                                  user: CurrentUser = Depends(current_user)) -> dict:
    """The class's teacher comments on the teacher summary of an assignment. 404 unknown, 403 not
    your class (or not a teacher), 422 if it is the student version (students reply to that one)."""
    _uuid_or_404(summary_id, "summary")
    found = db.query("""
        SELECT x.audience, a.classroom_id FROM assignment_summary x
        JOIN submission s ON s.id = x.submission_id JOIN assignment a ON a.id = s.assignment_id
        WHERE x.id = %s
    """, (summary_id,))
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "summary not found")
    require_class_teacher(user, found[0]["classroom_id"], "comment on its summaries")
    if found[0]["audience"] != "teacher":
        raise HTTPException(422, "comment on the teacher summary; mark it 'for the student' to shape theirs")
    return _save_comment("assignment_summary", summary_id, "teacher", user.teacher_id, body.text,
                         body.for_student)


@router.post("/student-overviews/{overview_id}/comments", status_code=201)
def comment_on_student_overview(overview_id: str, body: TeacherComment,
                                user: CurrentUser = Depends(current_user)) -> dict:
    """The class's teacher comments on a student overview. Teacher comments weigh heavily in the
    next overview. 404 unknown, 403 not your class (or not a teacher)."""
    _uuid_or_404(overview_id, "overview")
    found = db.query("SELECT classroom_id FROM student_overview WHERE id = %s", (overview_id,))
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "overview not found")
    require_class_teacher(user, found[0]["classroom_id"], "comment on its overviews")
    return _save_comment("student_overview", overview_id, "teacher", user.teacher_id, body.text,
                         body.for_student)


# ---------------------------------------------------------------- student portal


@router.get("/students/{student_id}/student-summaries")
def released_student_summaries(student_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """What the student sees: their released assignment summaries, newest first, each with the
    student's own replies. Unreleased summaries and teacher comments are never included, so a teacher
    calling this sees exactly what the student sees. A student asking for another student gets 403."""
    require_student(user, student_id)
    scope, params = own_classrooms(user, "a.classroom_id")
    rows = db.query(f"""
        SELECT DISTINCT ON (x.submission_id)
               x.id, x.body, x.released_at, a.id AS assignment_id, a.title AS assignment_title,
               a.submission_type, a.classroom_id, c.name AS classroom_name
        FROM assignment_summary x
        JOIN submission s ON s.id = x.submission_id
        JOIN assignment a ON a.id = s.assignment_id
        JOIN classroom c  ON c.id = a.classroom_id
        WHERE s.student_id = %s AND x.audience = 'student' AND x.released_at IS NOT NULL
          AND s.superseded_at IS NULL AND {scope}
        ORDER BY x.submission_id, x.created_at DESC, x.id DESC
    """, (student_id, *params))
    rows.sort(key=lambda r: r["released_at"], reverse=True)
    replies = db.query("""
        SELECT id, target_type, target_id, author_role, author_id, body, for_student, via, created_at
        FROM summary_comment
        WHERE target_type = 'assignment_summary' AND target_id = ANY(%s::uuid[])
          AND author_role = 'student' AND author_id = %s
        ORDER BY created_at, id
    """, ([str(r["id"]) for r in rows], student_id)) if rows else []
    by_target: dict = {}
    for c in replies:
        by_target.setdefault(str(c["target_id"]), []).append(
            {"comment_id": str(c["id"]), "body": c["body"], "created_at": c["created_at"]})
    return {"student_id": student_id, "summaries": [
        {
            "summary_id": str(r["id"]), "assignment_id": r["assignment_id"],
            "assignment_title": r["assignment_title"], "submission_type": r["submission_type"],
            "classroom_id": r["classroom_id"], "classroom_name": r["classroom_name"],
            "body": r["body"], "released_at": r["released_at"], "ai_written": True,
            "my_comments": by_target.get(str(r["id"]), []),
        }
        for r in rows
    ]}


class StudentComment(BaseModel):
    text: str = Field(..., max_length=1000)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("write a comment")
        return v.strip()


@router.post("/student-summaries/{summary_id}/comments", status_code=201)
def student_reply(summary_id: str, body: StudentComment, user: CurrentUser = Depends(current_user)) -> dict:
    """A student replies to their own released summary. The reply is saved for the teacher and the
    answer is always the same thank-you: the AI is never called and never chats with the student.
    404 unknown; 403 for anyone but that student, or a summary not released yet."""
    _uuid_or_404(summary_id, "summary")
    found = db.query("""
        SELECT x.audience, x.released_at, s.student_id FROM assignment_summary x
        JOIN submission s ON s.id = x.submission_id WHERE x.id = %s
    """, (summary_id,))
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "summary not found")
    row = found[0]
    if not user.is_student:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only the student can reply to their summary")
    if (row["student_id"] != user.student_id or row["audience"] != "student"
            or row["released_at"] is None):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "this summary is not yours to reply to")
    saved = _save_comment("assignment_summary", summary_id, "student", user.student_id, body.text, False)
    return {"comment_id": saved["comment_id"], "created_at": saved["created_at"], "message": STUDENT_THANKS}
