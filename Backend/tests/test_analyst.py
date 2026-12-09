"""The class analyst (spec 2026-12-03): the backend proxies the teacher's chat to the agentic service
(SSE passed through, teacher id from the login token) and reads class reports from Postgres.
Only the class's own teacher may use the chat."""
import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app import agentic_client, db
from app.agentic_client import AgenticError
from app.config import settings
from app.main import app
from summary_tables import ensure_tables, make_token

pytestmark = pytest.mark.real_auth
settings.jwt_secret = settings.jwt_secret or "test-secret-" + "x" * 40
client = TestClient(app)
TAG = uuid.uuid4().hex[:8]
OTHER_TEACHER = f"test-teacher-{TAG}"
CLS = "classroom_2.00-control"
OTHER_CLS = "classroom_2.00-intervention"

if not ensure_tables():
    pytest.skip("needs the demo data (seed-demo, fill-demo)", allow_module_level=True)

SSE = [b'event: text\ndata: {"delta": "Hello"}\n\n', b'event: step\ndata: {"steps": []}\n\n',
       b'event: done\ndata: {}\n\n']


@pytest.fixture(scope="module")
def world():
    assignments = [r["id"] for r in db.query(
        "SELECT id FROM assignment WHERE classroom_id = %s ORDER BY due_at NULLS LAST, id LIMIT 2", (CLS,))]
    other_assignment = db.query("SELECT id FROM assignment WHERE classroom_id = %s LIMIT 1", (OTHER_CLS,))[0]["id"]
    kids = [r["student_id"] for r in db.query(
        "SELECT student_id FROM enrollment WHERE classroom_id = %s ORDER BY student_id LIMIT 2", (CLS,))]
    db.execute("INSERT INTO teacher (id, name) VALUES (%s, 'Other Teacher')", (OTHER_TEACHER,))
    steps = [{"id": "overview", "title": "Class overview", "status": "done"},
             {"id": "student_review", "title": "Students to look at", "status": "current"},
             {"id": "close_out", "title": "Close out", "status": "pending"}]
    closed = str(db.execute("""INSERT INTO class_report (classroom_id, assignment_id, teacher_id, status, steps,
                                   config_hash, opened_at, closed_at)
        VALUES (%s, %s, 'demo-teacher', 'incomplete', '[]', %s, now() - interval '9 days', now() - interval '2 days')
        RETURNING id""", (CLS, assignments[0], f"hash-{TAG}"))[0]["id"])
    opened = str(db.execute("""INSERT INTO class_report (classroom_id, assignment_id, teacher_id, status, steps,
                                   config_hash, carried_from)
        VALUES (%s, %s, 'demo-teacher', 'open', %s, %s, %s) RETURNING id""",
                            (CLS, assignments[1], json.dumps(steps), f"hash-{TAG}", closed))[0]["id"])
    db.execute("""INSERT INTO report_student (report_id, student_id, list, status, note) VALUES
                  (%s, %s, 'flagged', 'discussed', 'Plan: transitions mini-lesson'),
                  (%s, %s, 'commenter', 'pending', NULL)""", (opened, kids[0], opened, kids[1]))
    q = str(db.execute("""INSERT INTO analyst_question (report_id, student_id, question, reason)
        VALUES (%s, %s, 'Was the story the problem?', 'Shorter essays since week 4') RETURNING id""",
                       (opened, kids[1]))[0]["id"])
    yield {
        "assignment": assignments[1], "other_assignment": other_assignment, "kids": kids,
        "open": opened, "closed": closed, "question": q,
        "teacher": make_token(TAG, "teacher", "teacher", teacher_id="demo-teacher"),
        "other_teacher": make_token(TAG, "other", "teacher", teacher_id=OTHER_TEACHER),
        "admin": make_token(TAG, "admin", "admin"),
        "student": make_token(TAG, "student", "student", student_id=kids[0]),
    }
    db.execute("DELETE FROM analyst_question WHERE report_id = ANY(%s::uuid[])", ([opened, closed],))
    db.execute("DELETE FROM report_student WHERE report_id = ANY(%s::uuid[])", ([opened, closed],))
    db.execute("DELETE FROM class_report WHERE id = %s", (opened,))
    db.execute("DELETE FROM class_report WHERE id = %s", (closed,))
    db.execute("DELETE FROM app_user WHERE email LIKE %s", (f"%-{TAG}@sass.test",))
    db.execute("DELETE FROM teacher WHERE id = %s", (OTHER_TEACHER,))


@pytest.fixture
def calls(monkeypatch):
    """Fake agentic service: records every call; tests can make the next one fail."""
    log = {"calls": [], "fail": None}

    def record(name, result):
        def fn(*args):
            log["calls"].append((name, args))  # positional, as the router calls them
            if log["fail"]:
                raise log["fail"]
            return result(*args) if callable(result) else result
        return fn

    monkeypatch.setattr(agentic_client, "analyst_stream", record("stream", lambda *a: iter(SSE)))
    monkeypatch.setattr(agentic_client, "analyst_confirm", record("confirm", lambda *a: iter(SSE)))
    monkeypatch.setattr(agentic_client, "analyst_thread", record("thread", {"messages": [], "report": None}))
    monkeypatch.setattr(agentic_client, "analyst_start_report",
                        record("report", lambda cid, tid, aid: {"report_id": "r1", "assignment_id": aid}))
    return log


# ---------------------------------------------------------------- chat proxy


def test_message_streams_sse_through(world, calls):
    r = client.post(f"/classrooms/{CLS}/analyst/messages",
                    json={"text": " How is Jordan doing? ", "teacher_id": "someone-else"}, headers=world["teacher"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.content == b"".join(SSE)
    # the teacher id comes from the login, never from the request body
    assert calls["calls"] == [("stream", (CLS, "demo-teacher", "How is Jordan doing?"))]


@pytest.mark.parametrize("who, code", [("admin", 403), ("student", 403), ("other_teacher", 403)])
def test_chat_is_for_the_class_teacher_only(world, calls, who, code):
    h = world[who]
    assert client.post(f"/classrooms/{CLS}/analyst/messages", json={"text": "hi"}, headers=h).status_code == code
    assert client.get(f"/classrooms/{CLS}/analyst/thread", headers=h).status_code == code
    assert client.post(f"/classrooms/{CLS}/analyst/confirmations/c1", json={"decision": "approve"},
                       headers=h).status_code == code
    assert client.post(f"/classrooms/{CLS}/analyst/reports", json={"assignment_id": world["assignment"]},
                       headers=h).status_code == code
    assert calls["calls"] == []


def test_chat_needs_login_and_a_real_class(world, calls):
    assert client.post(f"/classrooms/{CLS}/analyst/messages", json={"text": "hi"}).status_code == 401
    assert client.post("/classrooms/no-such-class/analyst/messages", json={"text": "hi"},
                       headers=world["teacher"]).status_code == 404
    assert client.post(f"/classrooms/{CLS}/analyst/messages", json={"text": "  "},
                       headers=world["teacher"]).status_code == 422
    assert calls["calls"] == []


def test_agentic_errors_reach_the_teacher(world, calls):
    calls["fail"] = AgenticError(429, "the AI service is busy right now; try again in a minute")
    r = client.post(f"/classrooms/{CLS}/analyst/messages", json={"text": "hi"}, headers=world["teacher"])
    assert r.status_code == 429 and "busy" in r.json()["detail"]
    calls["fail"] = AgenticError(409, "that confirmation was already answered")
    r = client.post(f"/classrooms/{CLS}/analyst/confirmations/c1", json={"decision": "approve"},
                    headers=world["teacher"])
    assert r.status_code == 409 and r.json()["detail"] == "that confirmation was already answered"


def test_confirmation(world, calls):
    edited = {"overviews": [{"student": "s1", "mode": "update", "text": "Revised overview."}]}
    r = client.post(f"/classrooms/{CLS}/analyst/confirmations/c1",
                    json={"decision": "edit", "args": edited, "teacher_id": "someone-else"}, headers=world["teacher"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream") and r.content == b"".join(SSE)
    assert calls["calls"][-1] == ("confirm", (CLS, "demo-teacher", "c1", "edit", edited, None))
    r = client.post(f"/classrooms/{CLS}/analyst/confirmations/c2", json={"decision": "reject", "message": "Too harsh."},
                    headers=world["teacher"])
    assert r.status_code == 200
    assert calls["calls"][-1] == ("confirm", (CLS, "demo-teacher", "c2", "reject", None, "Too harsh."))
    assert client.post(f"/classrooms/{CLS}/analyst/confirmations/c1", json={"decision": "edit"},
                       headers=world["teacher"]).status_code == 422
    assert client.post(f"/classrooms/{CLS}/analyst/confirmations/c1", json={"decision": "maybe"},
                       headers=world["teacher"]).status_code == 422


def test_thread(world, calls):
    r = client.get(f"/classrooms/{CLS}/analyst/thread", headers=world["teacher"])
    assert r.status_code == 200 and r.json() == {"messages": [], "report": None}
    assert calls["calls"] == [("thread", (CLS, "demo-teacher"))]


def test_start_report(world, calls):
    r = client.post(f"/classrooms/{CLS}/analyst/reports", json={"assignment_id": world["assignment"]},
                    headers=world["teacher"])
    assert r.status_code == 201 and r.json()["assignment_id"] == world["assignment"]
    r = client.post(f"/classrooms/{CLS}/analyst/reports", json={"assignment_id": world["other_assignment"]},
                    headers=world["teacher"])
    assert r.status_code == 422
    assert len(calls["calls"]) == 1


# ---------------------------------------------------------------- report reads


def test_open_report(world):
    r = client.get(f"/classrooms/{CLS}/analyst/report", headers=world["teacher"])
    assert r.status_code == 200, r.text
    rep = r.json()["report"]
    assert rep["report_id"] == world["open"] and rep["status_label"] == "In progress"
    assert [s["status"] for s in rep["steps"]] == ["done", "current", "pending"]
    assert rep["carried_from"] == world["closed"]
    assert {(s["student_id"], s["status"]) for s in rep["students"]} == {
        (world["kids"][0], "discussed"), (world["kids"][1], "pending")}
    assert rep["questions"][0]["question_id"] == world["question"] and rep["questions"][0]["status"] == "open"


def test_no_open_report(world):
    r = client.get(f"/classrooms/{OTHER_CLS}/analyst/report", headers=world["teacher"])
    assert r.status_code == 200 and r.json()["report"] is None


def test_past_reports(world):
    r = client.get(f"/classrooms/{CLS}/reports", headers=world["teacher"])
    assert r.status_code == 200
    mine = [x for x in r.json()["reports"] if x["config_hash"] == f"hash-{TAG}"]
    assert [x["report_id"] for x in mine] == [world["open"], world["closed"]]  # newest first
    assert mine[0]["student_count"] == 2 and mine[0]["students_pending"] == 1 and mine[0]["question_count"] == 1
    assert mine[1]["status_label"] == "Closed unfinished"


def test_report_detail(world):
    r = client.get(f"/classrooms/{CLS}/reports/{world['closed']}", headers=world["teacher"])
    assert r.status_code == 200 and r.json()["students"] == [] and r.json()["status"] == "incomplete"
    assert client.get(f"/classrooms/{OTHER_CLS}/reports/{world['closed']}", headers=world["teacher"]).status_code == 404
    assert client.get(f"/classrooms/{CLS}/reports/{uuid.uuid4()}", headers=world["teacher"]).status_code == 404
    assert client.get(f"/classrooms/{CLS}/reports/nope", headers=world["teacher"]).status_code == 404


@pytest.mark.parametrize("path", ["analyst/report", "reports"])
def test_report_reads_access(world, path):
    assert client.get(f"/classrooms/{CLS}/{path}", headers=world["other_teacher"]).status_code == 403
    assert client.get(f"/classrooms/{CLS}/{path}", headers=world["student"]).status_code == 403
    assert client.get(f"/classrooms/{CLS}/{path}", headers=world["admin"]).status_code == 200


# ---------------------------------------------------------------- the agentic client itself


@pytest.fixture
def transport(monkeypatch):
    """Route the client's HTTP calls to a handler the test sets."""
    state = {"handler": None, "requests": []}

    def handle(request):
        state["requests"].append(request)
        return state["handler"](request)

    mock = httpx.MockTransport(handle)
    real_client = httpx.Client
    monkeypatch.setattr(agentic_client.httpx, "Client", lambda **kw: real_client(transport=mock, **kw))
    monkeypatch.setattr(agentic_client.httpx, "request",
                        lambda method, url, **kw: real_client(transport=mock).request(method, url, **kw))
    return state


def _sse_ok(req):
    return httpx.Response(200, content=b"".join(SSE), headers={"content-type": "text/event-stream"})


def _only_request(transport) -> httpx.Request:
    [req] = transport["requests"]
    assert req.headers["Authorization"] == f"Bearer {settings.agentic_api_token}"
    assert "X-Teacher-Id" not in req.headers  # the service doesn't read headers for this
    return req


# The request shapes of contracts/agentic-api.yaml (MessageIn, ConfirmIn, ReportIn and the thread's
# query in AgenticAI/src/agentic/service/analyst_routes.py). The real service answers 422 to anything else.


def test_message_request_matches_contract(transport):
    transport["handler"] = _sse_ok
    assert b"".join(agentic_client.analyst_stream("c1", "t1", "How is Jordan doing?")) == b"".join(SSE)
    req = _only_request(transport)
    assert (req.method, req.url.path) == ("POST", "/classrooms/c1/analyst/messages")
    assert json.loads(req.content) == {"teacher_id": "t1", "text": "How is Jordan doing?"}


@pytest.mark.parametrize("decision, args, message, expected", [
    ("approve", None, None, {"teacher_id": "t1", "decision": "approve"}),
    ("edit", {"text": "New"}, None, {"teacher_id": "t1", "decision": "edit", "args": {"text": "New"}}),
    ("reject", None, "Too harsh", {"teacher_id": "t1", "decision": "reject", "message": "Too harsh"}),
])
def test_confirmation_request_matches_contract(transport, decision, args, message, expected):
    transport["handler"] = _sse_ok
    assert b"".join(agentic_client.analyst_confirm("c1", "t1", "k9", decision, args, message)) == b"".join(SSE)
    req = _only_request(transport)
    assert (req.method, req.url.path) == ("POST", "/classrooms/c1/analyst/confirmations/k9")
    assert json.loads(req.content) == expected


def test_thread_request_matches_contract(transport):
    transport["handler"] = lambda req: httpx.Response(200, json={"messages": [], "report": None,
                                                                 "pending_confirmation": None})
    assert agentic_client.analyst_thread("c1", "t1")["pending_confirmation"] is None
    req = _only_request(transport)
    assert (req.method, req.url.path, dict(req.url.params)) == ("GET", "/classrooms/c1/analyst/thread",
                                                                {"teacher_id": "t1"})


def test_report_request_matches_contract(transport):
    transport["handler"] = lambda req: httpx.Response(201, json={"report_id": "r1"})
    assert agentic_client.analyst_start_report("c1", "t1", "a1") == {"report_id": "r1"}
    req = _only_request(transport)
    assert (req.method, req.url.path) == ("POST", "/classrooms/c1/analyst/reports")
    assert json.loads(req.content) == {"teacher_id": "t1", "assignment_id": "a1"}


def _err(code, message):
    return {"error": {"code": code, "message": message}}


@pytest.mark.parametrize("code, body, expect_status, expect_text", [
    (401, _err("unauthorized", "missing or invalid bearer token"), 502, "token"),
    (429, {}, 429, "busy"),
    (409, _err("busy", "the analyst is still answering in this conversation"), 409, "still answering"),
    (403, _err("forbidden", "not this class's teacher"), 403, "not this class's teacher"),
    (422, _err("validation_failed", "invalid request"), 422, "invalid request"),
    (404, {"detail": "not the service's format"}, 404, "doesn't know"),
    (500, {}, 502, "500"),
])
def test_client_maps_errors_before_streaming(transport, code, body, expect_status, expect_text):
    transport["handler"] = lambda req: httpx.Response(code, json=body)
    for call in (lambda: agentic_client.analyst_stream("c1", "t1", "hi"),
                 lambda: agentic_client.analyst_confirm("c1", "t1", "k9", "approve"),
                 lambda: agentic_client.analyst_thread("c1", "t1"),
                 lambda: agentic_client.analyst_start_report("c1", "t1", "a1")):
        with pytest.raises(AgenticError) as err:
            call()
        assert err.value.status == expect_status and expect_text in err.value.message


def test_client_unreachable(transport):
    def down(req):
        raise httpx.ConnectError("refused")
    transport["handler"] = down
    with pytest.raises(AgenticError) as err:
        agentic_client.analyst_stream("c1", "t1", "hi")
    assert err.value.status == 503
    with pytest.raises(AgenticError) as err:
        agentic_client.analyst_start_report("c1", "t1", "a1")
    assert err.value.status == 503


def test_stream_dropped_mid_reply_ends_cleanly(transport):
    class Dropping(httpx.SyncByteStream):
        def __iter__(self):
            yield SSE[0]
            raise httpx.ReadError("connection reset")

    transport["handler"] = lambda req: httpx.Response(200, stream=Dropping(),
                                                      headers={"content-type": "text/event-stream"})
    out = b"".join(agentic_client.analyst_stream("c1", "t1", "hi"))
    assert out == SSE[0] + agentic_client.STREAM_DROPPED
    assert out.endswith(b"event: done\ndata: {}\n\n")
