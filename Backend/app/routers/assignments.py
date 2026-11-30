"""A class's assignments from the LMS sync,
with how many students submitted and how many of those were reviewed, and one assignment's summary.
Modules and focus standards come from the local `assignment_info` table (scripts/load_assignment_info.py).
"""
from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.access import require_classroom
from app.auth import CurrentUser, current_user
from app.routers.class_views import _META
from app.routers.concepts import _skill_code

router = APIRouter(tags=["assignments"])


@router.get("/classrooms/{classroom_id}/assignments")
def class_assignments(classroom_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """Newest due date first. `submissions` counts current (not superseded) submissions.

    Each assignment also tells its story: `focus` (the teacher's focus skills, named), how many
    reviewed students had a growth area (`students_flagged`), and `top_skills`: the 3 skills with the
    most students with a growth area, one skill name across grade levels ("Revise and Edit" at grades
    5 and 9-10 counts each student once), with the grades it was flagged at."""
    require_classroom(user, classroom_id)
    rows = db.query("""
        SELECT a.id AS assignment_id, a.title, a.submission_type, a.due_at, i.module,
               COALESCE(i.targets, '{}') AS targets,
               COUNT(s.id) AS submissions,
               COUNT(s.id) FILTER (WHERE s.review_status = 'succeeded') AS reviewed
        FROM assignment a
        LEFT JOIN assignment_info i ON i.assignment_id = a.id
        LEFT JOIN submission s ON s.assignment_id = a.id AND s.superseded_at IS NULL
        WHERE a.classroom_id = %s
        GROUP BY a.id, i.module, i.targets
        ORDER BY a.due_at DESC NULLS LAST, a.title
    """, (classroom_id,))
    growth = db.query("""
        WITH ga AS (
            SELECT DISTINCT s.assignment_id, s.student_id, regexp_replace(st.code, '[.][a-z]$', '') AS concept_code
            FROM submission s
            JOIN assignment a ON a.id = s.assignment_id
            JOIN verdict v ON v.submission_id = s.id AND v.verdict = 'growth_area'
            JOIN standard st ON st.id = v.standard_id
            WHERE a.classroom_id = %s AND s.superseded_at IS NULL AND s.review_status = 'succeeded'
        )
        SELECT ga.assignment_id, ga.student_id, ga.concept_code, COALESCE(meta.concept, ga.concept_code) AS concept_name
        FROM ga
    """ + _META.format(col="ga.concept_code", alias="meta"), (classroom_id,))
    # Focus skills by name. One SASS doesn't review (not in `standard`) is named from the full
    # reference (V11 standard_reference) and marked reviewed: false.
    names, reviewed = {}, {}
    for r in db.query("""
        SELECT DISTINCT t.code AS concept_code, meta.concept,
               (SELECT ref.concept FROM standard_reference ref
                 WHERE ref.code = t.code OR ref.code LIKE t.code || '.%%' ORDER BY ref.code LIMIT 1) AS ref_concept
        FROM assignment_info i JOIN assignment a ON a.id = i.assignment_id, unnest(i.targets) AS t(code)
    """ + _META.format(col="t.code", alias="meta") + " WHERE a.classroom_id = %s", (classroom_id,)):
        names[r["concept_code"]] = r["concept"] or r["ref_concept"] or r["concept_code"]
        reviewed[r["concept_code"]] = r["concept"] is not None

    flagged: dict[str, set] = {}
    skills: dict[str, dict[str, dict]] = {}  # assignment -> name -> {students, grades}
    for r in growth:
        flagged.setdefault(r["assignment_id"], set()).add(r["student_id"])
        s = skills.setdefault(r["assignment_id"], {}).setdefault(
            r["concept_name"], {"students": set(), "grades": set()})
        s["students"].add(r["student_id"])
        s["grades"].add(r["concept_code"].split(".", 1)[0])

    def grade_key(g: str) -> int:
        return int(g.split("-")[0]) if g.split("-")[0].isdigit() else 0

    for row in rows:
        aid = row["assignment_id"]
        row["focus"] = [{"concept_code": c, "concept_name": names.get(c, c), "reviewed": reviewed.get(c, False)}
                        for c in row.pop("targets")]
        row["students_flagged"] = len(flagged.get(aid, ()))
        top = sorted(skills.get(aid, {}).items(), key=lambda kv: (-len(kv[1]["students"]), kv[0]))[:3]
        row["top_skills"] = [
            {"concept_name": name, "students": len(v["students"]), "grades": sorted(v["grades"], key=grade_key)}
            for name, v in top
        ]
    return {"classroom_id": classroom_id, "assignments": rows}


@router.get("/classrooms/{classroom_id}/assignments/{assignment_id}/summary")
def assignment_summary(classroom_id: str, assignment_id: str, user: CurrentUser = Depends(current_user)) -> dict:
    """How the class did on one assignment, per skill (concept code, e.g. 9-10.W.3.A), counting students:
    each reviewed student is `growth_area` if any standard in the skill was a growth area, else `meets` if
    any was met, else `not_evident`. Skills no student showed are left out unless they're a focus skill.
    Focus skills come first, then the most students with a growth area."""
    require_classroom(user, classroom_id)
    found = db.query("""
        SELECT a.id AS assignment_id, a.title, a.submission_type, a.due_at,
               i.module, COALESCE(i.targets, '{}') AS targets
        FROM assignment a LEFT JOIN assignment_info i ON i.assignment_id = a.id
        WHERE a.id = %s AND a.classroom_id = %s
    """, (assignment_id, classroom_id))
    if not found:
        raise HTTPException(status_code=404, detail="Assignment not found in this class")
    info = found[0]
    rows = db.query("""
        WITH cur AS (
            SELECT id, student_id FROM submission
            WHERE assignment_id = %s AND superseded_at IS NULL AND review_status = 'succeeded'
        ), per AS (
            SELECT cur.student_id, regexp_replace(st.code, '[.][a-z]$', '') AS concept_code,
                   CASE WHEN bool_or(v.verdict = 'growth_area') THEN 'growth_area'
                        WHEN bool_or(v.verdict = 'meets') THEN 'meets' ELSE 'not_evident' END AS result
            FROM verdict v JOIN cur ON cur.id = v.submission_id JOIN standard st ON st.id = v.standard_id
            GROUP BY 1, 2
        )
        SELECT p.concept_code, meta.strand, meta.concept AS concept_name,
               COUNT(*) FILTER (WHERE result = 'meets') AS meets,
               COUNT(*) FILTER (WHERE result = 'growth_area') AS growth_area,
               COUNT(*) FILTER (WHERE result = 'not_evident') AS not_evident
        FROM per p
    """ + _META.format(col="p.concept_code", alias="meta") + """
        GROUP BY p.concept_code, meta.strand, meta.concept
    """, (assignment_id,))
    students = db.query("""
        SELECT COUNT(DISTINCT s.student_id) AS reviewed,
               COUNT(DISTINCT s.student_id) FILTER (WHERE v.verdict = 'growth_area') AS flagged
        FROM submission s LEFT JOIN verdict v ON v.submission_id = s.id
        WHERE s.assignment_id = %s AND s.superseded_at IS NULL AND s.review_status = 'succeeded'
    """, (assignment_id,))[0]
    targets = set(info["targets"])
    skills = [
        {**r, "skill_code": _skill_code(r["concept_code"]), "focus": r["concept_code"] in targets}
        for r in rows
        if r["concept_code"] in targets or r["meets"] + r["growth_area"] > 0
    ]
    skills.sort(key=lambda s: (not s["focus"], -s["growth_area"], -s["meets"], s["concept_code"]))
    return {
        "assignment": {**info, "targets": list(info["targets"])},
        "students_reviewed": students["reviewed"],
        "students_flagged": students["flagged"],
        "skills": skills,
    }
