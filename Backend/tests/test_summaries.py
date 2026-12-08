"""AI summaries and comments (spec 2026-12-03). Teachers read summaries and overviews of their own
students and comment on them; students read only their own released summaries and reply, getting a
fixed thank-you and never an AI answer."""
import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app import agentic_client, db
from app.config import settings
from app.main import app
from app.routers.summaries import STUDENT_THANKS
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
        INSERT INTO assignment_summary (submission_id, student_id, classroom_id, assignment_id, audience, body,
                                        citations, injection_suspected, released_at, prompt_version, model,
                                        created_at)
        SELECT s.id, s.student_id, a.classroom_id, a.id, %s, %s, %s, %s, CASE WHEN %s THEN now() END,
               'summary_assignment.v1', 'fake', now() - make_interval(mins => %s)
        FROM submission s JOIN assignment a ON a.id = s.assignment_id WHERE s.id = %s
        RETURNING id
    """, (audience, body, json.dumps(["9-10.W.3.A"]), injection, released, minutes_ago, sub))[0]["id"])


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
    w["ov_old"] = str(db.execute("""INSERT INTO student_overview (student_id, classroom_id, body, source, mode, created_at)
        VALUES (%s, %s, 'Baseline overview.', 'auto', 'rewrite', now() - interval '1 hour') RETURNING id""", (kid, CLS))[0]["id"])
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


# ---------------------------------------------------------------- teacher writes


def test_teacher_comments_on_summary_and_it_shows(world):
    r = client.post(f"/assignment-summaries/{world['t1']}/comments",
                    json={"text": "  He was out sick that week.  ", "for_student": True}, headers=world["teacher"])
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["body"] == "He was out sick that week." and c["for_student"] is True
    assert c["author_role"] == "teacher" and c["author_id"] == "demo-teacher" and c["via"] == "ui"
    data = client.get(f"/students/{world['kid']}/assignment-summaries", headers=world["teacher"]).json()
    assert c["comment_id"] in [x["comment_id"] for x in _by_assignment(data, world["sub1"]["assignment_id"])["comments"]]


def test_comment_on_older_version_still_listed(world):
    c = client.post(f"/assignment-summaries/{world['t1_old']}/comments", json={"text": "Noted."},
                    headers=world["teacher"]).json()
    data = client.get(f"/students/{world['kid']}/assignment-summaries", headers=world["teacher"]).json()
    assert c["comment_id"] in [x["comment_id"] for x in _by_assignment(data, world["sub1"]["assignment_id"])["comments"]]


def test_teacher_comment_rules(world):
    url = f"/assignment-summaries/{world['t1']}/comments"
    assert client.post(url, json={"text": "x"}, headers=world["other_teacher"]).status_code == 403
    assert client.post(url, json={"text": "x"}, headers=world["admin"]).status_code == 403
    assert client.post(url, json={"text": "x"}, headers=world["student"]).status_code == 403
    assert client.post(url, json={"text": "   "}, headers=world["teacher"]).status_code == 422
    assert client.post(url, json={"text": "x" * 2001}, headers=world["teacher"]).status_code == 422
    # the student version is answered by the student, not commented on by the teacher
    assert client.post(f"/assignment-summaries/{world['s1']}/comments", json={"text": "x"},
                       headers=world["teacher"]).status_code == 422
    assert client.post(f"/assignment-summaries/{uuid.uuid4()}/comments", json={"text": "x"},
                       headers=world["teacher"]).status_code == 404
    assert client.post("/assignment-summaries/not-a-uuid/comments", json={"text": "x"},
                       headers=world["teacher"]).status_code == 404


def test_teacher_comments_on_overview(world):
    r = client.post(f"/student-overviews/{world['ov']}/comments",
                    json={"text": "Bored by the story, not a skill gap."}, headers=world["teacher"])
    assert r.status_code == 201, r.text
    [ov] = client.get(f"/students/{world['kid']}/overview", headers=world["teacher"]).json()["overviews"]
    assert r.json()["comment_id"] in [c["comment_id"] for c in ov["comments"]]
    assert client.post(f"/student-overviews/{world['ov']}/comments", json={"text": "x"},
                       headers=world["other_teacher"]).status_code == 403
    assert client.post(f"/student-overviews/{uuid.uuid4()}/comments", json={"text": "x"},
                       headers=world["teacher"]).status_code == 404


# ---------------------------------------------------------------- student portal


def test_student_sees_only_own_released_summaries(world):
    r = client.get(f"/students/{world['kid']}/student-summaries", headers=world["student"])
    assert r.status_code == 200, r.text
    ids = [s["summary_id"] for s in r.json()["summaries"]]
    assert world["s1"] in ids
    assert world["s2"] not in ids  # not released
    assert not {world["t1"], world["t2"], world["other"]} & set(ids)
    assert "injection_suspected" not in r.json()["summaries"][0]
    assert client.get(f"/students/{world['kid2']}/student-summaries", headers=world["student"]).status_code == 403


def test_teacher_sees_what_the_student_sees(world):
    r = client.get(f"/students/{world['kid']}/student-summaries", headers=world["teacher"])
    assert world["s2"] not in [s["summary_id"] for s in r.json()["summaries"]]
    assert client.get(f"/students/{world['kid']}/student-summaries",
                      headers=world["other_teacher"]).status_code == 403


def test_student_reply_gets_fixed_thanks(world):
    r = client.post(f"/student-summaries/{world['s1']}/comments",
                    json={"text": "I didn't like the story."}, headers=world["student"])
    assert r.status_code == 201, r.text
    assert r.json()["message"] == STUDENT_THANKS
    mine = client.get(f"/students/{world['kid']}/student-summaries", headers=world["student"]).json()["summaries"]
    s1 = next(s for s in mine if s["summary_id"] == world["s1"])
    assert [c["body"] for c in s1["my_comments"]] == ["I didn't like the story."]
    # the teacher sees the reply under that assignment
    data = client.get(f"/students/{world['kid']}/assignment-summaries", headers=world["teacher"]).json()
    replies = [c for c in _by_assignment(data, world["sub1"]["assignment_id"])["comments"] if c["author_role"] == "student"]
    assert replies and replies[-1]["body"] == "I didn't like the story."


def test_student_never_sees_teacher_comments(world):
    client.post(f"/assignment-summaries/{world['t1']}/comments", json={"text": "Private note", "for_student": True},
                headers=world["teacher"])
    mine = client.get(f"/students/{world['kid']}/student-summaries", headers=world["student"]).json()["summaries"]
    assert all(c["body"] != "Private note" for s in mine for c in s["my_comments"])


def test_student_reply_rules(world):
    body = {"text": "hi"}
    assert client.post(f"/student-summaries/{world['s2']}/comments", json=body,
                       headers=world["student"]).status_code == 403  # not released
    assert client.post(f"/student-summaries/{world['other']}/comments", json=body,
                       headers=world["student"]).status_code == 403  # someone else's
    assert client.post(f"/student-summaries/{world['t1']}/comments", json=body,
                       headers=world["student"]).status_code == 403  # the teacher version
    assert client.post(f"/student-summaries/{world['s1']}/comments", json=body,
                       headers=world["teacher"]).status_code == 403  # only the student replies
    assert client.post(f"/student-summaries/{world['s1']}/comments", json={"text": " "},
                       headers=world["student"]).status_code == 422
    assert client.post(f"/student-summaries/{uuid.uuid4()}/comments", json=body,
                       headers=world["student"]).status_code == 404
