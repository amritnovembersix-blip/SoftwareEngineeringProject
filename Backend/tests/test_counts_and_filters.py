"""Bugs found after the v2 demo data (22 assignments per class) arrived:
the classroom "reviewed" count went over the class size, and a student's findings mixed every
assignment with no way to pick one."""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)

V2 = "classroom_2.00-control"


def _has_v2_reviews() -> bool:
    try:
        return bool(db.query("""SELECT 1 FROM submission s JOIN assignment a ON a.id = s.assignment_id
                                WHERE a.classroom_id = %s AND s.review_status = 'succeeded' LIMIT 1""", (V2,)))
    except db.DatabaseUnavailable:
        return False


needs_v2 = pytest.mark.skipif(not _has_v2_reviews(), reason="run `python -m agentic_lab fill-demo` first")


@needs_v2
def test_reviewed_count_is_students_not_submissions():
    for c in client.get("/classrooms").json():
        assert 0 <= c["reviewed_count"] <= c["student_count"], c
    c = next(c for c in client.get("/classrooms").json() if c["id"] == V2)
    reviewed = {s["student_id"] for s in client.get(f"/classrooms/{V2}/students").json()
                if s["review_status"] == "succeeded"}
    assert c["reviewed_count"] == len(reviewed)


@needs_v2
def test_students_row_says_which_assignment():
    row = next(s for s in client.get(f"/classrooms/{V2}/students").json() if s["review_status"] == "succeeded")
    assert row["assignment_id"] and row["assignment_title"]


@needs_v2
def test_findings_filtered_to_the_assignment_on_the_students_page():
    row = next(s for s in client.get(f"/classrooms/{V2}/students").json()
               if s["review_status"] == "succeeded" and s["finding_count"] > 0)
    every = client.get(f"/students/{row['student_id']}/findings").json()
    one = client.get(f"/students/{row['student_id']}/findings",
                     params={"assignment_id": row["assignment_id"]}).json()
    assert len(every) > len(one) > 0                      # the filter really narrows it down
    assert {f["assignment_id"] for f in one} == {row["assignment_id"]}
    assert len(one) == row["finding_count"]               # matches the number on the students page


@needs_v2
def test_findings_come_newest_assignment_first():
    row = next(s for s in client.get(f"/classrooms/{V2}/students").json() if s["finding_count"] > 0)
    dates = [f["submitted_at"] for f in client.get(f"/students/{row['student_id']}/findings").json()]
    assert dates == sorted(dates, reverse=True)


@needs_v2
def test_unknown_assignment_gives_an_empty_list_not_an_error():
    row = next(s for s in client.get(f"/classrooms/{V2}/students").json() if s["finding_count"] > 0)
    r = client.get(f"/students/{row['student_id']}/findings", params={"assignment_id": "nope"})
    assert r.status_code == 200 and r.json() == []


@needs_v2
def test_students_show_their_status_on_the_class_latest_assignment():
    """A student whose essay on the newest assignment isn't reviewed (late work, or un-reviewed for a
    demo) shows "not_reviewed" for that assignment, not their previous reviewed essay; the class's
    reviewed count follows the same rule."""
    a, b = [r["student_id"] for r in db.query(
        "SELECT student_id FROM enrollment WHERE classroom_id = %s ORDER BY student_id LIMIT 2", (V2,))]
    run_id = db.query("""SELECT s.review_run_id FROM submission s JOIN assignment a ON a.id = s.assignment_id
                         WHERE a.classroom_id = %s LIMIT 1""", (V2,))[0]["review_run_id"]
    db.execute("""INSERT INTO assignment (id, lms_assignment_id, classroom_id, title, due_at, submission_type)
                  VALUES ('zz-late@test', 'zz-late@test', %s, 'Late essay', now() + interval '400 days', 'essay')""",
               (V2,))
    db.execute("""INSERT INTO submission (lms_submission_id, attempt, assignment_id, student_id, submitted_at,
                                          review_run_id, review_status, reviewed_at)
                  VALUES ('zz-late-sub', 1, 'zz-late@test', %s, now(), %s, 'succeeded', now())""", (a, run_id))
    try:
        rows = {r["student_id"]: r for r in client.get(f"/classrooms/{V2}/students").json()}
        assert rows[a]["assignment_id"] == "zz-late@test" and rows[a]["review_status"] == "succeeded"
        assert rows[a]["reviewed_at"]
        assert rows[b]["assignment_id"] == "zz-late@test" and rows[b]["assignment_title"] == "Late essay"
        assert rows[b]["review_status"] == "not_reviewed" and rows[b]["finding_count"] == 0
        c = next(c for c in client.get("/classrooms").json() if c["id"] == V2)
        assert c["reviewed_count"] == 1
    finally:
        db.execute("DELETE FROM submission WHERE lms_submission_id = 'zz-late-sub'")
        db.execute("DELETE FROM assignment WHERE id = 'zz-late@test'")
