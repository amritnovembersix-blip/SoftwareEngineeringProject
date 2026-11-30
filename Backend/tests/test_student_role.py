"""student accounts (FR8, NFR6). A student sees only their own data; every class view
and every other student is 403 (or an empty list for notifications)."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.config import settings
from app.main import app

pytestmark = pytest.mark.real_auth
settings.jwt_secret = settings.jwt_secret or "test-secret-" + "x" * 40
client = TestClient(app)
TAG = uuid.uuid4().hex[:8]
LONER = f"test-loner-{TAG}"


def _ready() -> bool:
    try:
        return bool(db.query("""SELECT 1 FROM information_schema.columns
                                WHERE table_name = 'app_user' AND column_name = 'student_id'""")
                    and db.query("SELECT 1 FROM classroom WHERE teacher_id = 'demo-teacher' LIMIT 1"))
    except db.DatabaseUnavailable:
        return False


if not _ready():
    pytest.skip("needs the 002 schema (002_backend_additions.sql) and the demo data", allow_module_level=True)


def _account(name: str, role: str, student_id: str) -> dict:
    uid = db.execute("""INSERT INTO app_user (email, password_hash, role, student_id, display_name)
                        VALUES (%s, 'unused', %s, %s, %s) RETURNING id""",
                     (f"{name}-{TAG}@sass.test", role, student_id, name))[0]["id"]
    return {"Authorization": f"Bearer {auth.create_token(uid, role)}"}


@pytest.fixture(scope="module")
def world():
    rows = db.query("""SELECT e.classroom_id, e.student_id FROM enrollment e
                       JOIN classroom c ON c.id = e.classroom_id
                       WHERE c.teacher_id = 'demo-teacher'
                         AND EXISTS (SELECT 1 FROM submission s WHERE s.student_id = e.student_id)
                       ORDER BY e.classroom_id, e.student_id LIMIT 2""")
    me, other = rows[0], rows[1]
    db.execute("INSERT INTO student (id, lms_user_id) VALUES (%s, %s)", (LONER, LONER))
    yield {
        "me": _account("student", "student", me["student_id"]),
        "loner": _account("loner", "student", LONER),
        "student_id": me["student_id"], "classroom_id": me["classroom_id"], "other": other["student_id"],
    }
    db.execute("DELETE FROM app_user WHERE email LIKE %s", (f"%-{TAG}@sass.test",))
    db.execute("DELETE FROM student WHERE id = %s", (LONER,))


def test_student_sees_own_concepts_findings_strengths(world):
    for path in ("concepts", "findings", "strengths"):
        r = client.get(f"/students/{world['student_id']}/{path}", headers=world["me"])
        assert r.status_code == 200, path


def test_student_cannot_see_another_student(world):
    for path in ("concepts", "findings", "strengths", "concept-history"):
        assert client.get(f"/students/{world['other']}/{path}", headers=world["me"]).status_code == 403, path


def test_student_is_kept_out_of_class_views(world):
    cid, h = world["classroom_id"], world["me"]
    for path in (f"/classrooms/{cid}/students", f"/classrooms/{cid}/peer-pairs", f"/classrooms/{cid}/concept-weeks",
                 f"/classrooms/{cid}/reteach-groups", f"/comparison?classrooms={cid},classroom_1.01", "/dashboard"):
        assert client.get(path, headers=h).status_code == 403, path
    assert client.post(f"/classrooms/{cid}/reviews", headers=h).status_code == 403
    finding = client.get(f"/students/{world['student_id']}/findings", headers=h).json()[0]["id"]
    r = client.post(f"/findings/{finding}/responses", json={"stance": "agree"}, headers=h)
    assert r.status_code == 403
    assert client.get("/notifications", headers=h).json() == []


def test_student_classrooms_are_their_enrolled_classes(world):
    rows = client.get("/classrooms", headers=world["me"]).json()
    assert [c["id"] for c in rows] == [world["classroom_id"]]


def test_student_without_enrollment_sees_no_classes(world):
    assert client.get("/classrooms", headers=world["loner"]).json() == []


def test_me_includes_student_id(world):
    me = client.get("/auth/me", headers=world["me"]).json()
    assert me["role"] == "student" and me["student_id"] == world["student_id"]
