"""Lab only: score reviews already saved in Postgres, without calling a model.

`evaluate --course X --saved-db` passes `saved_review_fn` to `eval_v2.evaluate_course` in place of `review_one`, so a
saved run (for example the full-semester run) is scored by the same code as a live one. Only what the database keeps
is rebuilt: verdicts (codes, levels, support levels, working grades, confidence, reviewer), the submission type and the
models. The trace is not saved, so a rescored report has no "By stage" rows, step counts or root-cause link checks.
Never reads or returns submission text.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentic.models import ReviewResult, SubmissionRef, Verdict, Verification

_SQL = """
select s.id::text as submission_id, s.lms_submission_id, s.attempt, s.pipeline, s.submission_type, s.models,
       c.grade_level as course_grade, st.code, v.verdict, v.support_level, v.working_grade, v.notable_strength,
       v.strength_note, v.confidence, v.reviewer
from submission s
join assignment a on a.id = s.assignment_id
join classroom c on c.id = a.classroom_id
join student p on p.id = s.student_id
left join verdict v on v.submission_id = s.id
left join standard st on st.id = v.standard_id
where a.lms_assignment_id = %s and p.lms_user_id = %s
  and s.review_status = 'succeeded' and s.superseded_at is null
  and s.attempt = (select max(s2.attempt) from submission s2
                   where s2.assignment_id = s.assignment_id and s2.student_id = s.student_id
                     and s2.review_status = 'succeeded' and s2.superseded_at is null)
"""


def result_from_rows(course_id: str, assignment_id: str, user_id: str, rows: list[dict[str, Any]]) -> ReviewResult:
    """One saved review, rebuilt from its rows (one per verdict; a review with no verdicts has one row of Nones)."""
    if not rows:
        raise LookupError("no saved review for this submission")
    first = rows[0]
    verdicts = [Verdict(standard_code=r["code"], verdict=r["verdict"], support_level=r["support_level"],
                        working_grade=r["working_grade"], notable_strength=bool(r["notable_strength"]),
                        strength_note=r["strength_note"], confidence=r["confidence"], reviewer=r["reviewer"])
                for r in rows if r["code"] is not None]
    return ReviewResult(
        submission_ref=SubmissionRef(course_id=course_id, assignment_id=assignment_id, user_id=user_id,
                                     submission_id=first["lms_submission_id"], attempt=first["attempt"]),
        course_grade=first["course_grade"], strategy="full", standards=[], observations=[], findings=[],
        met_standards=[], dropped=[], verification=Verification(status="disabled"),
        pipeline=first["pipeline"] or "v2", submission_type=first["submission_type"] or "essay",
        verdicts=verdicts, models=first["models"] or {}, trace={"source": "saved"})


def saved_review_fn(dsn: str, connect: Callable | None = None) -> Callable:
    """A `review_fn` for `evaluate_course` that reads each submission's saved review from the database at `dsn`."""
    if connect is None:
        import psycopg
        from psycopg.rows import dict_row

        def connect():  # noqa: E306 - one connection for the whole rescoring
            return psycopg.connect(dsn, row_factory=dict_row)
    conn = connect()

    def review_fn(_settings, course_id: str, assignment_id: str, user_id: str, _options) -> ReviewResult:
        with conn.cursor() as cur:
            cur.execute(_SQL, (assignment_id, user_id))
            rows = cur.fetchall()
        return result_from_rows(course_id, assignment_id, user_id, rows)

    review_fn.close = conn.close
    return review_fn
