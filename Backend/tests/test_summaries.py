"""AI summaries and comments (spec 2026-12-03). Teachers read summaries and overviews of their own
students. Students may not read the teacher views."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app import agentic_client, db
from app.config import settings
from app.main import app
from summary_tables import ensure_tables, make_token

pytestmark = pytest.mark.real_auth
settings.jwt_secret = settings.jwt_secret or "test-secret-" + "x" * 40
client = TestClient(app)
TAG = uuid.uuid4().hex[:8]
OTHER_TEACHER = f"test-teacher-{TAG}"
CLS = "classroom_2.00-control"

if not ensure_tables():
    pytest.skip("needs the demo data (seed-demo, fill-demo)", allow_module_level=True)


def _summary(sub, audience, body, released=False, minutes_ago=0, injection=False):
    return str(db.execute("""
        INSERT INTO assignment_summary (submission_id, audience, body, citations, injection_suspected,
                                        released_at, prompt_version, model, created_at)
        VALUES (%s, %s, %s, %s, %s, CASE WHEN %s THEN now() END, 'summary_assignment.v1', 'fake',
                now() - make_interval(mins => %s))
        RETURNING id
    """, (sub, audience, body, json.dumps([{"standard": "9-10.W.3.A"}]), injection, released,
          minutes_ago))[0]["id"])


def _subs(student, n):
    return db.query("""
        SELECT s.id, s.assignment_id FROM submission s JOIN assignment a ON a.id = s.assignment_id
        WHERE s.student_id = %s AND a.classroom_id = %s AND s.review_status = 'succeeded'
          AND s.superseded_at IS NULL
        ORDER BY a.due_at DESC NULLS LAST LIMIT %s
    """, (student, CLS, n))


@pytest.fixture(scope="module")
def world():
    kids = [r["student_id"] for r in db.query("""
        SELECT e.student_id FROM enrollment e WHERE e.classroom_id = %s
          AND (SELECT count(*) FROM submission s JOIN assignment a ON a.id = s.assignment_id
               WHERE s.student_id = e.student_id AND a.classroom_id = e.classroom_id
                 AND s.review_status = 'succeeded' AND s.superseded_at IS NULL) >= 2
        ORDER BY e.student_id LIMIT 2""", (CLS,))]
    kid, kid2 = kids
    sub1, sub2 = _subs(kid, 2)
    other_sub = _subs(kid2, 1)[0]
    db.execute("INSERT INTO teacher (id, name) VALUES (%s, 'Other Teacher')", (OTHER_TEACHER,))
    w = {
        "kid": kid, "kid2": kid2, "sub1": sub1, "sub2": sub2,
        # sub1: two teacher versions (newest wins) and a released student version
        "t1_old": _summary(sub1["id"], "teacher", "Old teacher summary.", minutes_ago=30),
        "t1": _summary(sub1["id"], "teacher", "Strong claims; transitions need work.", minutes_ago=5,
                       injection=True),
        "s1": _summary(sub1["id"], "student", "You state your claim clearly! What made transitions hard?",
                       released=True),
        # sub2: a teacher version and a student version that is not released yet
        "t2": _summary(sub2["id"], "teacher", "Short answers lacked evidence."),
        "s2": _summary(sub2["id"], "student", "Not released yet."),
        # another student's released summary
        "other": _summary(other_sub["id"], "student", "Someone else's summary.", released=True),
        "teacher": make_token(TAG, "teacher", "teacher", teacher_id="demo-teacher"),
        "other_teacher": make_token(TAG, "other", "teacher", teacher_id=OTHER_TEACHER),
        "admin": make_token(TAG, "admin", "admin"),
        "student": make_token(TAG, "student", "student", student_id=kid),
    }
    w["ov_old"] = str(db.execute("""INSERT INTO student_overview (student_id, classroom_id, body, source, created_at)
        VALUES (%s, %s, 'Baseline overview.', 'auto', now() - interval '1 hour') RETURNING id""", (kid, CLS))[0]["id"])
    w["ov"] = str(db.execute("""INSERT INTO student_overview (student_id, classroom_id, body, source, mode, based_on_id)
        VALUES (%s, %s, 'Reviewed overview.', 'teacher_reviewed', 'update', %s) RETURNING id""",
                             (kid, CLS, w["ov_old"]))[0]["id"])
    yield w
    summaries = [w[k] for k in ("t1_old", "t1", "s1", "t2", "s2", "other")]
    db.execute("DELETE FROM summary_comment WHERE target_id = ANY(%s::uuid[])", (summaries + [w["ov"], w["ov_old"]],))
    db.execute("DELETE FROM assignment_summary WHERE id = ANY(%s::uuid[])", (summaries,))
    db.execute("DELETE FROM student_overview WHERE id = ANY(%s::uuid[])", ([w["ov"], w["ov_old"]],))
    db.execute("DELETE FROM app_user WHERE email LIKE %s", (f"%-{TAG}@sass.test",))
    db.execute("DELETE FROM teacher WHERE id = %s", (OTHER_TEACHER,))


@pytest.fixture(autouse=True)
def _ai_never_called(monkeypatch):
    """None of these endpoints may call the agentic service."""
    def boom(*_a, **_k):
        raise AssertionError("the AI must not be called")
    for name in ("analyst_stream", "analyst_confirm", "analyst_thread", "analyst_start_report", "start_sweep"):
        if hasattr(agentic_client, name):
            monkeypatch.setattr(agentic_client, name, boom)


def _by_assignment(data, assignment_id):
    return next(a for a in data["assignments"] if a["assignment_id"] == assignment_id)


# ---------------------------------------------------------------- teacher reads


def test_teacher_sees_latest_summary_per_assignment(world):
    r = client.get(f"/students/{world['kid']}/assignment-summaries?classroom_id={CLS}", headers=world["teacher"])
    assert r.status_code == 200, r.text
    a1 = _by_assignment(r.json(), world["sub1"]["assignment_id"])
    assert a1["teacher_summary"]["summary_id"] == world["t1"]
    assert a1["teacher_summary"]["injection_suspected"] is True and a1["teacher_summary"]["ai_written"]
    assert a1["teacher_versions"] == 2
    assert a1["student_summary"]["summary_id"] == world["s1"] and a1["student_summary_released"] is True
    a2 = _by_assignment(r.json(), world["sub2"]["assignment_id"])
    assert a2["teacher_summary"]["summary_id"] == world["t2"] and a2["student_summary_released"] is False


def test_filter_by_assignment(world):
    r = client.get(f"/students/{world['kid']}/assignment-summaries?assignment_id={world['sub2']['assignment_id']}",
                   headers=world["teacher"])
    assert [a["assignment_id"] for a in r.json()["assignments"]] == [world["sub2"]["assignment_id"]]


def test_teacher_sees_latest_overview_and_history(world):
    r = client.get(f"/students/{world['kid']}/overview?classroom_id={CLS}", headers=world["teacher"])
    assert r.status_code == 200, r.text
    [ov] = r.json()["overviews"]
    assert ov["latest"]["overview_id"] == world["ov"]
    assert ov["latest"]["source_label"] == "Reviewed by you" and ov["latest"]["based_on_id"] == world["ov_old"]
    assert [h["overview_id"] for h in ov["history"]] == [world["ov_old"]]
    assert ov["history"][0]["source_label"] == "Auto"


@pytest.mark.parametrize("path", ["assignment-summaries", "overview"])
def test_teacher_views_are_closed_to_others(world, path):
    url = f"/students/{world['kid']}/{path}"
    assert client.get(url, headers=world["other_teacher"]).status_code == 403
    assert client.get(url, headers=world["student"]).status_code == 403  # even their own
    assert client.get(url, headers=world["admin"]).status_code == 200
    assert client.get(url).status_code == 401
