"""The principal's view of the school:
totals first, a row per grade and subject, and every class in one grade side by side.

Counts only, built from the same queries as the dashboard (`dashboard._class_summaries`) and the
two-class comparison (`class_views._class_summary`), so every page agrees.
"""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app import db
from app.access import classroom_filter
from app.auth import CurrentUser, current_user, require_admin
from app.routers.class_views import _class_summary
from app.routers.dashboard import _class_summaries

router = APIRouter(tags=["principal"])


@router.get("/principal/overview")
def overview(user: CurrentUser = Depends(require_admin)) -> dict:
    """School totals, one row per grade and subject, and each class's counts and trend split."""
    classes = _class_summaries(user)
    subjects = {r["id"]: r["subject"] for r in db.query("SELECT id, subject FROM classroom")}
    trends = defaultdict(dict)
    for r in db.query("""SELECT classroom_id, trend, COUNT(*) AS n FROM concept_status_latest
                         WHERE trend IN ('improving', 'declining') GROUP BY classroom_id, trend"""):
        trends[r["classroom_id"]][r["trend"]] = r["n"]
    meetings = db.query("""SELECT COUNT(*) AS n FROM meeting WHERE status = 'scheduled'
                           AND starts_at >= now() AND starts_at < now() + interval '7 days'""")[0]["n"]
    rows = [{
        "classroom_id": c["classroom_id"], "name": c["name"], "grade_level": c["grade_level"],
        "subject": subjects.get(c["classroom_id"]), "students": c["student_count"],
        "students_need_attention": c["students_needing_attention"], "pending_pairs": c["pending_pairs"],
        "improving": trends[c["classroom_id"]].get("improving", 0),
        "declining": trends[c["classroom_id"]].get("declining", 0),
    } for c in classes]
    grades = defaultdict(lambda: {"classes": 0, "students": 0, "students_need_attention": 0})
    for c in rows:
        g = grades[(c["grade_level"], c["subject"])]
        g["classes"] += 1
        g["students"] += c["students"]
        g["students_need_attention"] += c["students_need_attention"]
    return {
        "totals": {
            "classes": len(rows),
            "students": sum(c["students"] for c in rows),
            "students_need_attention": sum(c["students_need_attention"] for c in rows),
            "pending_pairs": sum(c["pending_pairs"] for c in rows),
            "meetings_this_week": meetings,
        },
        "by_grade": [{"grade_level": gl, "subject": subj, **g} for (gl, subj), g in sorted(grades.items())],
        "classes": rows,
    }


@router.get("/grade-levels/{grade}/classes")
def grade_classes(grade: int, subject: str = Query("ela"), user: CurrentUser = Depends(current_user)) -> dict:
    """Every class in this grade and subject the user may see (a teacher: their own), side by side with
    the same counts the two-class comparison gives. A grade with no classes is an empty list."""
    if user.is_student:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "teachers and principals only")
    where, params = classroom_filter(user)
    ids = [r["id"] for r in db.query(
        f"SELECT c.id FROM classroom c WHERE c.grade_level = %s AND c.subject = %s AND {where} ORDER BY c.name",
        (grade, subject, *params))]
    classes = []
    for cid in ids:
        summary = _class_summary(cid)
        summary.pop("weekly")
        classes.append(summary)
    return {"grade_level": grade, "subject": subject, "classes": classes}
