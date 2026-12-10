"""PostgresClassData against rows this test inserts (CI's database may have no standards)."""
import uuid

import pytest
from summaries.conftest import seed_postgres

from agentic.analyst.data import PostgresClassData

pytestmark = pytest.mark.db


def _standard(conn, tag):
    code = f"9.W.9.Z.{tag}"
    sid = conn.execute("INSERT INTO standard (code, grade, grade_min, grade_max, strand_code, strand, description) "
                       "VALUES (%s, '9 to 10', 9, 10, 'W', 'Writing', 'Test standard') RETURNING id",
                       (code,)).fetchone()[0]
    return sid, code


def _reviewed(conn, submission_id, at="2026-12-01T10:00:00Z"):
    conn.execute("UPDATE submission SET review_status = 'succeeded', reviewed_at = %s WHERE id = %s",
                 (at, submission_id))


def _finding(conn, submission_id, standard_id, confidence):
    fid = conn.execute("INSERT INTO finding (submission_id, summary, observation_count, support_level, confidence) "
                       "VALUES (%s, 'Claims lack support', 1, 'developing', %s) RETURNING id",
                       (submission_id, confidence)).fetchone()[0]
    conn.execute("INSERT INTO finding_standard (finding_id, standard_id) VALUES (%s, %s)", (fid, standard_id))
    conn.execute("INSERT INTO verdict (submission_id, standard_id, verdict, support_level, segments, confidence) "
                 "VALUES (%s, %s, 'growth_area', 'developing', '{2}', %s)", (submission_id, standard_id, confidence))


@pytest.fixture
def env(db_conn):
    fx = seed_postgres(db_conn, 3)
    tag = fx.classroom_id[2:]
    std, code = _standard(db_conn, tag)
    for s in fx.students:
        db_conn.execute("INSERT INTO enrollment (classroom_id, student_id, start_date) VALUES (%s, %s, '2026-09-01')",
                        (fx.classroom_id, s))
    return fx, std, code, PostgresClassData(db_conn)


def test_postgres_class_data_flagged_students(db_conn, env):
    fx, std, code, data = env
    s0, s1, s2 = fx.students
    for s in fx.students:
        _reviewed(db_conn, fx.submissions[(s, fx.assignment_id)])
    _finding(db_conn, fx.submissions[(s0, fx.assignment_id)], std, 0.9)
    _finding(db_conn, fx.submissions[(s1, fx.assignment_id)], std, 0.5)  # below the bar
    run = uuid.uuid4()
    db_conn.execute("INSERT INTO review_run (id, run_type, trigger_type, status, finished_at) "
                    "VALUES (%s, 'trend_analysis', 'manual', 'succeeded', now())", (run,))
    db_conn.execute("INSERT INTO concept_status (review_run_id, student_id, classroom_id, concept_code, status, "
                    "current_level, basis, points, trend, as_of) VALUES (%s, %s, %s, '9.W.9.Z', 'emerging', 1, "
                    "'1/3', '{1,1,2}', 'declining', now())", (run, s2, fx.classroom_id))
    assert data.flagged_students(fx.classroom_id, fx.assignment_id, 0.8) == sorted([s0, s2])
    assert data.latest_reviewed_assignment(fx.classroom_id)[0] == fx.assignment_id
    assert [(f["code"], f["confidence"], f["segments"]) for f in data.findings(fx.classroom_id, s0, fx.assignment_id)] == [
        (code, pytest.approx(0.9), [2])]
    assert data.concepts(fx.classroom_id, s2)[0]["trend"] == "declining"
    over = data.class_assignment_overview(fx.classroom_id, fx.assignment_id)
    assert over["reviewed"] == 3 and over["growth_areas"][0]["code"] == code and over["growth_areas"][0]["students"] == 2


def test_postgres_class_data_lookups(db_conn, env):
    fx, _std, _code, data = env
    s0 = fx.students[0]
    assert data.teacher_of(fx.classroom_id).startswith("t-")
    assert data.latest_reviewed_assignment(fx.classroom_id) is None
    assert data.enrolled(fx.classroom_id, s0) and not data.enrolled(fx.classroom_id, "nobody")
    assert [s["student_id"] for s in data.students(fx.classroom_id)] == sorted(fx.students)
    ref = data.submission_ref(fx.classroom_id, s0, fx.assignment_id)
    assert (ref.user_id, ref.assignment_id, ref.attempt) == (f"lms-{s0}", f"lms-{fx.assignment_id}", 1)
    assert data.submission_ref(fx.classroom_id, "nobody", fx.assignment_id) is None


def test_latest_reviewed_assignment_goes_by_due_date(db_conn, env):
    """A late review of an earlier assignment must not become the class's latest assignment."""
    fx, _std, _code, data = env
    s0 = fx.students[0]
    db_conn.execute("UPDATE assignment SET due_at = '2026-11-01' WHERE id = %s", (fx.assignment_id,))
    db_conn.execute("UPDATE assignment SET due_at = '2026-11-15' WHERE id = %s", (fx.assignment2_id,))
    _reviewed(db_conn, fx.submissions[(s0, fx.assignment2_id)], at="2026-11-16T10:00:00Z")
    _reviewed(db_conn, fx.submissions[(s0, fx.assignment_id)], at="2026-11-20T10:00:00Z")  # late, earlier assignment
    assert data.latest_reviewed_assignment(fx.classroom_id)[0] == fx.assignment2_id


def test_findings_and_submission_ref_stay_in_the_class(db_conn, env):
    """A student in two classes: one class's analyst must not read the other class's findings or work."""
    fx, std, _code, data = env
    s0 = fx.students[0]
    _reviewed(db_conn, fx.submissions[(s0, fx.assignment_id)])
    _finding(db_conn, fx.submissions[(s0, fx.assignment_id)], std, 0.9)
    assert data.findings(fx.classroom_id, s0, fx.assignment_id)
    assert data.submission_ref(fx.classroom_id, s0, fx.assignment_id) is not None
    assert data.findings("another-class", s0, fx.assignment_id) == []
    assert data.submission_ref("another-class", s0, fx.assignment_id) is None


def test_describe_gives_each_code_its_standard_text(env):
    _fx, _std, code, data = env
    assert data.describe([code, "no.such.code"]) == {code: "Test standard"}


def test_teacher_response_is_recorded_and_read_back(db_conn, env):
    fx, std, _code, data = env
    s0 = fx.students[0]
    _reviewed(db_conn, fx.submissions[(s0, fx.assignment_id)])
    _finding(db_conn, fx.submissions[(s0, fx.assignment_id)], std, 0.9)
    fid = data.findings(fx.classroom_id, s0, fx.assignment_id)[0]["id"]
    teacher = data.teacher_of(fx.classroom_id)
    assert data.findings(fx.classroom_id, s0, fx.assignment_id)[0]["stance"] is None
    assert data.respond(fx.classroom_id, fid, teacher, "disagree", "misread the quote")
    assert data.respond(fx.classroom_id, fid, teacher, "dismiss", "not worth acting on")  # the latest counts
    got = data.findings(fx.classroom_id, s0, fx.assignment_id)[0]
    assert (got["stance"], got["response_reason"]) == ("dismiss", "not worth acting on")
    assert not data.respond("another-class", fid, teacher, "agree", None)
    assert not data.respond(fx.classroom_id, "not-a-uuid", teacher, "agree", None)


def test_assignments_list_the_class_with_reviewed_counts(db_conn, env):
    # The analyst asked a teacher for an assignment id; it now looks them up.
    fx, _std, _code, data = env
    db_conn.execute("UPDATE assignment SET due_at = '2026-11-01' WHERE id = %s", (fx.assignment_id,))
    db_conn.execute("UPDATE assignment SET due_at = '2026-11-15' WHERE id = %s", (fx.assignment2_id,))
    for s in fx.students[:2]:
        _reviewed(db_conn, fx.submissions[(s, fx.assignment_id)])
    rows = data.assignments(fx.classroom_id)
    assert [(r["assignment_id"], r["reviewed"]) for r in rows] == [(fx.assignment2_id, 0), (fx.assignment_id, 2)]
    assert rows[0]["due_at"].startswith("2026-11-15") and rows[0]["title"]
    assert data.assignments("another-class") == []


def test_findings_carry_the_reviews_short_reasons(db_conn, env):
    fx, std, _code, data = env
    s0 = fx.students[0]
    sub = fx.submissions[(s0, fx.assignment_id)]
    _reviewed(db_conn, sub)
    _finding(db_conn, sub, std, 0.9)
    fid = data.findings(fx.classroom_id, s0, fx.assignment_id)[0]["id"]
    for i, reason in ((1, "Second claim is vague"), (0, "Claim lacks support")):
        oid = db_conn.execute("INSERT INTO observation (submission_id, chunk_index, level, standard_id, reason) "
                              "VALUES (%s, %s, 'paragraph', %s, %s) RETURNING id", (sub, i, std, reason)).fetchone()[0]
        db_conn.execute("INSERT INTO finding_observation (finding_id, observation_id) VALUES (%s, %s)", (fid, oid))
    assert data.findings(fx.classroom_id, s0, fx.assignment_id)[0]["reasons"] == [
        "Claim lacks support", "Second claim is vague"]
