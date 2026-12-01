"""Screens 1 and 2: the classroom list and the students in one classroom.

Who is in a class comes from `enrollment`. A `submission` row only exists once an essay has been
reviewed, so it is joined in for review status and finding counts, never used to list students.
"""
from fastapi import APIRouter, Depends

from app import db
from app.access import classroom_filter, require_classroom
from app.auth import CurrentUser, current_user

router = APIRouter(tags=["classrooms"])

# An enrollment counts while it has no end date or hasn't ended yet.
_ACTIVE = "(e.end_date IS NULL OR e.end_date >= CURRENT_DATE)"

# The class's latest assignment: the newest (by due date) that anyone has turned in. A student's
# status is their essay on it, so late or not-yet-reviewed work shows as "not reviewed".
_LATEST = """(SELECT la.id FROM assignment la
              WHERE la.classroom_id = {cid}
                AND EXISTS (SELECT 1 FROM submission ls WHERE ls.assignment_id = la.id AND ls.superseded_at IS NULL)
              ORDER BY la.due_at DESC NULLS LAST, la.id DESC LIMIT 1)"""


@router.get("/classrooms")
def list_classrooms(user: CurrentUser = Depends(current_user)) -> list[dict]:
    """Every classroom, with how many students are enrolled and how many of them have their essay on
    the class's latest assignment reviewed. (Counting submissions instead went over the class size once a class
    had more than one assignment: 252 "reviewed" in a class of 18.) A teacher sees only their own.

    `review_source` says where the latest reviews came from, read from `submission.models`:
    "demo" (filled in from the lab's answer key by fill-demo; no AI read the essays), "test_model"
    (the agentic service's fake model, FAKE_LLM=1), "ai" (a real model), or null (nothing reviewed)."""
    where, params = classroom_filter(user)
    return db.query(f"""
        SELECT c.id, c.name, c.grade_level, c.subject,
               (SELECT COUNT(*) FROM enrollment e
                 WHERE e.classroom_id = c.id AND {_ACTIVE}) AS student_count,
               (SELECT COUNT(*) FROM enrollment e
                 WHERE e.classroom_id = c.id AND {_ACTIVE}
                   AND EXISTS (SELECT 1 FROM submission s
                                WHERE s.assignment_id = {_LATEST.format(cid="c.id")}
                                  AND s.student_id = e.student_id AND s.superseded_at IS NULL
                                  AND s.review_status = 'succeeded')) AS reviewed_count,
               (SELECT CASE
                         WHEN s.models ? 'answer-key-demo' THEN 'demo'
                         WHEN EXISTS (SELECT 1 FROM jsonb_each_text(s.models) m WHERE m.value LIKE 'fake%%')
                           THEN 'test_model'
                         ELSE 'ai'
                       END
                  FROM submission s
                  JOIN assignment a ON a.id = s.assignment_id
                 WHERE a.classroom_id = c.id AND s.review_status = 'succeeded'
                 ORDER BY s.reviewed_at DESC
                 LIMIT 1) AS review_source
        FROM classroom c
        WHERE {where}
        ORDER BY c.name
    """, params)


@router.get("/classrooms/{classroom_id}/students")
def list_students(classroom_id: str, user: CurrentUser = Depends(current_user)) -> list[dict]:
    """Every student enrolled in this classroom, with their essay on the class's latest assignment
    (the newest anyone has turned in). A student whose essay on it isn't reviewed yet (late work, or
    not in) shows review_status "not_reviewed", that assignment's title and 0 findings.
    `reviewed_at` says when their essay was reviewed (the UI marks the ones a review just did)."""
    require_classroom(user, classroom_id)
    return db.query(f"""
        WITH latest AS (SELECT la.id, la.title FROM assignment la WHERE la.id = {_LATEST.format(cid="%s")})
        SELECT e.student_id,
               s.lms_submission_id AS submission_id,
               latest.id AS assignment_id,
               latest.title AS assignment_title,
               s.submitted_at,
               s.reviewed_at,
               COALESCE(s.review_status, 'not_reviewed') AS review_status,
               COALESCE(s.finding_count, 0) AS finding_count
        FROM enrollment e
        LEFT JOIN latest ON true
        LEFT JOIN LATERAL (
            -- this student's essay on the latest assignment (newest attempt)
            SELECT sub.lms_submission_id, sub.submitted_at, sub.reviewed_at, sub.review_status,
                   (SELECT COUNT(*) FROM finding f WHERE f.submission_id = sub.id) AS finding_count
            FROM submission sub
            WHERE sub.assignment_id = latest.id AND sub.student_id = e.student_id AND sub.superseded_at IS NULL
            ORDER BY sub.attempt DESC
            LIMIT 1
        ) s ON true
        WHERE e.classroom_id = %s AND {_ACTIVE}
        ORDER BY e.student_id
    """, (classroom_id, classroom_id))
