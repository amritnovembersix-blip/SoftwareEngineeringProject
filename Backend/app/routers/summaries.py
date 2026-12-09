"""AI summaries for teachers (spec 2026-12-03, "For the team", backend items 2 and 6).

The agentic service writes the summaries; the backend reads them.

- **Teachers** read the AI summary of each reviewed assignment and the AI overview of each student,
  with every comment on them.

Tables (`assignment_summary`, `student_overview`, `summary_comment`) come from the agentic side's
migration. Summaries and overviews are append-only: the newest row is shown, older rows are history.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app import db
from app.access import own_classrooms, require_student
from app.auth import CurrentUser, current_user

router = APIRouter(tags=["summaries"])

SOURCE_LABELS = {"auto": "Auto", "teacher_reviewed": "Reviewed by you", "not_reviewed": "Not reviewed"}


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
