"""FR6, teacher side. A teacher schedules a meeting with a student in their class about a
skill, and can cancel it. Students read their own meetings; nobody else's."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.config import settings
from app.main import app

pytestmark = pytest.mark.real_auth
settings.jwt_secret = settings.jwt_secret or "test-secret-" + "x" * 40
client = TestClient(app)
TAG = uuid.uuid4().hex[:8]
OTHER_TEACHER = f"test-teacher-{TAG}"


def _ready() -> bool:
    try:
        return bool(db.query("SELECT to_regclass('meeting') IS NOT NULL AS ok")[0]["ok"]
                    and db.query("SELECT 1 FROM classroom WHERE teacher_id = 'demo-teacher' LIMIT 1"))
    except db.DatabaseUnavailable:
        return False


if not _ready():
    pytest.skip("needs the 002 schema (002_backend_additions.sql) and the demo data", allow_module_level=True)


def _token(name, role, teacher_id=None, student_id=None):
    uid = db.execute("""INSERT INTO app_user (email, password_hash, role, teacher_id, student_id, display_name)
                        VALUES (%s, 'unused', %s, %s, %s, %s) RETURNING id""",
                     (f"{name}-{TAG}@sass.test", role, teacher_id, student_id, name))[0]["id"]
    return {"Authorization": f"Bearer {auth.create_token(uid, role)}"}


@pytest.fixture(scope="module")
def world():
    cls = db.query("SELECT id FROM classroom WHERE id = 'classroom_2.00-control'")[0]["id"]
    kids = [r["student_id"] for r in db.query(
        "SELECT student_id FROM enrollment WHERE classroom_id = %s ORDER BY student_id LIMIT 2", (cls,))]
    outsider = db.query("""SELECT student_id FROM enrollment WHERE classroom_id = 'classroom_2.00-intervention'
                           ORDER BY student_id LIMIT 1""")[0]["student_id"]
    db.execute("INSERT INTO teacher (id, name) VALUES (%s, 'Other Teacher')", (OTHER_TEACHER,))
    w = {
        "class": cls, "kid": kids[0], "kid2": kids[1], "outsider": outsider,
        "teacher": _token("teacher", "teacher", teacher_id="demo-teacher"),
        "other": _token("other", "teacher", teacher_id=OTHER_TEACHER),
        "admin": _token("admin", "admin"),
        "student": _token("student", "student", student_id=kids[0]),
    }
    yield w
    db.execute("DELETE FROM meeting WHERE created_by LIKE %s", (f"%-{TAG}@sass.test",))
    db.execute("DELETE FROM app_user WHERE email LIKE %s", (f"%-{TAG}@sass.test",))
    db.execute("DELETE FROM teacher WHERE id = %s", (OTHER_TEACHER,))


def _when(days=3):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def _schedule(w, headers=None, **over):
    body = {"classroom_id": w["class"], "student_id": w["kid"], "starts_at": _when(),
            "concept_code": "9-10.W.3.A", "note": "Go over revising for focus."} | over
    return client.post("/meetings", json=body, headers=headers or w["teacher"])


def test_teacher_schedules_and_lists(world):
    r = _schedule(world)
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["status"] == "scheduled" and m["status_label"] == "Scheduled"
    assert m["concept_name"] == "Revise and Edit" and m["teacher_id"] == "demo-teacher"
    listed = client.get(f"/classrooms/{world['class']}/meetings", headers=world["teacher"]).json()["meetings"]
    assert m["meeting_id"] in [x["meeting_id"] for x in listed]
    mine = client.get(f"/students/{world['kid']}/meetings", headers=world["teacher"]).json()["meetings"]
    assert m["meeting_id"] in [x["meeting_id"] for x in mine]


def test_past_time_is_422(world):
    assert _schedule(world, starts_at=_when(-1)).status_code == 422


def test_student_not_in_class_is_422(world):
    assert _schedule(world, student_id=world["outsider"]).status_code == 422


def test_note_over_200_is_422(world):
    assert _schedule(world, note="x" * 201).status_code == 422


def test_other_teacher_principal_and_student_cannot_schedule(world):
    for who in ("other", "admin", "student"):
        assert _schedule(world, headers=world[who]).status_code == 403, who
    assert client.get(f"/classrooms/{world['class']}/meetings", headers=world["other"]).status_code == 403


def test_cancel_twice_is_409(world):
    mid = _schedule(world).json()["meeting_id"]
    r = client.patch(f"/meetings/{mid}", json={"status": "cancelled"}, headers=world["teacher"])
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.patch(f"/meetings/{mid}", json={"status": "cancelled"}, headers=world["teacher"]).status_code == 409
    assert client.patch(f"/meetings/{mid}", json={"status": "cancelled"}, headers=world["other"]).status_code == 403
    assert client.patch(f"/meetings/{uuid.uuid4()}", json={"status": "cancelled"},
                        headers=world["teacher"]).status_code == 404


def test_student_reads_own_meetings_only(world):
    _schedule(world)
    _schedule(world, student_id=world["kid2"])
    own = client.get(f"/students/{world['kid']}/meetings", headers=world["student"])
    assert own.status_code == 200 and {m["student_id"] for m in own.json()["meetings"]} == {world["kid"]}
    assert client.get(f"/students/{world['kid2']}/meetings", headers=world["student"]).status_code == 403
    assert client.get(f"/classrooms/{world['class']}/meetings", headers=world["student"]).status_code == 403
