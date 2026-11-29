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


@router.get("/classrooms")
def list_classrooms(user: CurrentUser = Depends(current_user)) -> list[dict]:
    """Every classroom, with how many students are enrolled and how many of them have at least one
    reviewed submission. (Counting submissions instead went over the class size once a class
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
                                 JOIN assignment a ON a.id = s.assignment_id
                                WHERE a.classroom_id = c.id AND s.student_id = e.student_id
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
    """Every student enrolled in this classroom. Students whose essay hasn't been reviewed yet are
    listed too, with review_status "not_reviewed" and 0 findings."""
    require_classroom(user, classroom_id)
    return db.query(f"""
        SELECT e.student_id,
               s.lms_submission_id AS submission_id,
               s.assignment_id,
               s.assignment_title,
               s.submitted_at,
               COALESCE(s.review_status, 'not_reviewed') AS review_status,
               COALESCE(s.finding_count, 0) AS finding_count
        FROM enrollment e
        LEFT JOIN LATERAL (
            -- this student's most recent reviewed-or-in-progress essay in this classroom
            SELECT sub.lms_submission_id, sub.submitted_at, sub.review_status,
                   a.id AS assignment_id, a.title AS assignment_title,
                   (SELECT COUNT(*) FROM finding f WHERE f.submission_id = sub.id) AS finding_count
            FROM submission sub
            JOIN assignment a ON a.id = sub.assignment_id
            WHERE a.classroom_id = e.classroom_id AND sub.student_id = e.student_id
            ORDER BY sub.submitted_at DESC, sub.attempt DESC
            LIMIT 1
        ) s ON true
        WHERE e.classroom_id = %s AND {_ACTIVE}
        ORDER BY e.student_id
    """, (classroom_id,))
