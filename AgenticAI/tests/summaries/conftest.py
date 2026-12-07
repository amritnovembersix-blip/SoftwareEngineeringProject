"""Shared fixtures: a classroom with students, an assignment and submissions, in memory or in Postgres."""
import uuid
from dataclasses import dataclass, field

import pytest

from agentic.summaries.store import MemorySummaryStore, PostgresSummaryStore


@dataclass
class ClassFixture:
    classroom_id: str
    assignment_id: str
    assignment2_id: str
    students: list[str]
    submissions: dict[tuple[str, str], uuid.UUID] = field(default_factory=dict)  # (student, assignment) -> id


def seed_postgres(conn, n_students: int = 2) -> ClassFixture:
    """Rows the summary tables reference, with unique ids; the db_conn transaction rolls them back."""
    tag = uuid.uuid4().hex[:8]
    t, c = f"t-{tag}", f"c-{tag}"
    fx = ClassFixture(c, f"a1-{tag}", f"a2-{tag}", [f"s{i}-{tag}" for i in range(n_students)])
    run = uuid.uuid4()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO teacher (id, name) VALUES (%s, 'T')", (t,))
        cur.execute("INSERT INTO classroom (id, lms_course_id, teacher_id, subject, grade_level, name) "
                    "VALUES (%s, %s, %s, 'ela', 9, 'ELA 9')", (c, f"lms-{c}", t))
        for a in (fx.assignment_id, fx.assignment2_id):
            cur.execute("INSERT INTO assignment (id, lms_assignment_id, classroom_id, title, submission_type) "
                        "VALUES (%s, %s, %s, 'Essay', 'essay')", (a, f"lms-{a}", c))
        cur.execute("INSERT INTO review_run (id, run_type, trigger_type) VALUES (%s, 'submission_review', 'manual')",
                    (run,))
        for s in fx.students:
            cur.execute("INSERT INTO student (id, lms_user_id) VALUES (%s, %s)", (s, f"lms-{s}"))
            for a in (fx.assignment_id, fx.assignment2_id):
                sid = uuid.uuid4()
                cur.execute("INSERT INTO submission (id, lms_submission_id, attempt, assignment_id, student_id, "
                            "submitted_at, review_run_id) VALUES (%s, %s, 1, %s, %s, now(), %s)",
                            (sid, f"lms-{sid}", a, s, run))
                fx.submissions[(s, a)] = sid
    return fx


def seed_memory(n_students: int = 2) -> ClassFixture:
    fx = ClassFixture("c1", "a1", "a2", [f"s{i}" for i in range(n_students)])
    for s in fx.students:
        for a in (fx.assignment_id, fx.assignment2_id):
            fx.submissions[(s, a)] = uuid.uuid4()
    return fx


@pytest.fixture(params=["memory", pytest.param("postgres", marks=pytest.mark.db)])
def store_and_class(request):
    if request.param == "memory":
        return MemorySummaryStore(), seed_memory()
    conn = request.getfixturevalue("db_conn")
    return PostgresSummaryStore(conn), seed_postgres(conn)
