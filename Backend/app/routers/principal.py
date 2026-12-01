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
from app.routers.findings import confidence_label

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


SIMULATED_PREFIX = "[LLM teacher]"  # reasons from the lab's simulated teacher start with this
_LEVELS = ("High", "Medium", "Low")


def _blank() -> dict:
    return {"findings": 0, "answered": 0, "agree": 0, "disagree": 0, "dismiss": 0}


@router.get("/principal/review-quality")
def review_quality(
    classroom_id: str | None = Query(None, description="Only this class"),
    user: CurrentUser = Depends(require_admin),
) -> dict:
    """How sure the AI reviewer is, and how teachers answered it. Current submissions' findings only;
    each finding counts once, with its latest teacher answer.

    - `confidence`: findings per confidence level (High ≥ 0.8, Medium ≥ 0.7, Low) with the answers
      in each level: the calibration chart (is a High finding agreed with more often?).
    - `skills`: per skill name, across grade levels: findings, average confidence, Low count and
      answers: the trust quadrant (average confidence x agreement).
    - `simulated_answers`: answers whose reason starts with "[LLM teacher]" (lab simulation).
    """
    rows = db.query("""
        SELECT DISTINCT ON (f.id) f.id, f.confidence, st.concept, st.strand,
               tr.stance, tr.reason
        FROM finding f
        JOIN submission s ON s.id = f.submission_id
        JOIN assignment a ON a.id = s.assignment_id
        JOIN finding_standard fs ON fs.finding_id = f.id
        JOIN standard st ON st.id = fs.standard_id
        LEFT JOIN LATERAL (
            SELECT r.stance, r.reason FROM teacher_response r
            WHERE r.finding_id = f.id ORDER BY r.responded_at DESC, r.id DESC LIMIT 1
        ) tr ON true
        WHERE s.superseded_at IS NULL AND s.review_status = 'succeeded'
          AND (%s::text IS NULL OR a.classroom_id = %s)
        ORDER BY f.id, st.code
    """, (classroom_id, classroom_id))

    levels = {k: {"label": k, **_blank()} for k in _LEVELS}
    skills: dict[str, dict] = {}
    stances = {"agree": 0, "disagree": 0, "dismiss": 0}
    simulated = 0
    for r in rows:
        label = confidence_label(r["confidence"]) or "Low"
        name = r["concept"] or "Other"
        sk = skills.setdefault(name, {"concept_name": name, "strand": r["strand"], "low": 0,
                                      "_sum": 0.0, "_n": 0, **_blank()})
        for bucket in (levels[label], sk):
            bucket["findings"] += 1
            if r["stance"]:
                bucket["answered"] += 1
                bucket[r["stance"]] += 1
        if r["confidence"] is not None:
            sk["_sum"] += r["confidence"]
            sk["_n"] += 1
        if label == "Low":
            sk["low"] += 1
        if r["stance"]:
            stances[r["stance"]] += 1
            if (r["reason"] or "").startswith(SIMULATED_PREFIX):
                simulated += 1
    out_skills = []
    for sk in skills.values():
        n, total = sk.pop("_n"), sk.pop("_sum")
        sk["avg_confidence"] = round(total / n, 3) if n else None
        out_skills.append(sk)
    out_skills.sort(key=lambda s: (-s["findings"], s["concept_name"]))
    return {
        "classroom_id": classroom_id,
        "findings": len(rows),
        "answered": sum(stances.values()),
        "simulated_answers": simulated,
        "stances": stances,
        "confidence": [levels[k] for k in _LEVELS],
        "skills": out_skills,
    }
