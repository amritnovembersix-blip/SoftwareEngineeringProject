"""Login protects every data endpoint, and a teacher sees only their own classes and students.

These tests send real tokens (no test-admin shortcut). They add a second teacher with one class
and one student, plus three accounts, and remove them all afterwards."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import agentic_client, auth, db
from app.config import settings
from app.main import app

pytestmark = pytest.mark.real_auth
settings.jwt_secret = settings.jwt_secret or "test-secret-" + "x" * 40
client = TestClient(app)

TAG = uuid.uuid4().hex[:8]
OTHER_TEACHER = f"test-teacher-{TAG}"
OTHER_CLASS = f"classroom_test-{TAG}"
OTHER_STUDENT = f"test-student-{TAG}"


def _ready() -> bool:
    try:
        return bool(db.query("SELECT to_regclass('app_user') IS NOT NULL AS ok")[0]["ok"]
                    and db.query("SELECT 1 FROM classroom WHERE teacher_id = 'demo-teacher' LIMIT 1"))
    except db.DatabaseUnavailable:
        return False


if not _ready():
    pytest.skip("needs Postgres with app_user and the demo data (fill-demo)", allow_module_level=True)


@pytest.fixture(scope="module")
def world():
    """Demo teacher (owns the demo classes), another teacher with one class and one student,
    and an admin. Returns their tokens and one demo student."""
    db.execute("INSERT INTO teacher (id, name) VALUES (%s, 'Other Teacher')", (OTHER_TEACHER,))
    db.execute("""INSERT INTO classroom (id, lms_course_id, teacher_id, subject, grade_level, name)
                  VALUES (%s, %s, %s, 'ela', 9, 'Other class')""", (OTHER_CLASS, OTHER_CLASS, OTHER_TEACHER))
    db.execute("INSERT INTO student (id, lms_user_id) VALUES (%s, %s)", (OTHER_STUDENT, OTHER_STUDENT))
    db.execute("INSERT INTO enrollment (classroom_id, student_id, start_date) VALUES (%s, %s, CURRENT_DATE)",
               (OTHER_CLASS, OTHER_STUDENT))
    tokens = {}
    for name, role, teacher in [("demo", "teacher", "demo-teacher"),
                                ("other", "teacher", OTHER_TEACHER),
                                ("admin", "admin", None)]:
        uid = db.execute("""INSERT INTO app_user (email, password_hash, role, teacher_id, display_name)
                            VALUES (%s, 'unused', %s, %s, %s) RETURNING id""",
                         (f"{name}-{TAG}@sass.test", role, teacher, name))[0]["id"]
        tokens[name] = {"Authorization": f"Bearer {auth.create_token(uid, role)}"}
    demo_student = db.query("""SELECT e.student_id FROM enrollment e JOIN classroom c ON c.id = e.classroom_id
                               WHERE c.teacher_id = 'demo-teacher' LIMIT 1""")[0]["student_id"]
    demo_class = db.query("SELECT id FROM classroom WHERE teacher_id = 'demo-teacher' ORDER BY id LIMIT 1")[0]["id"]
    yield {"tokens": tokens, "demo_student": demo_student, "demo_class": demo_class}
    db.execute("DELETE FROM app_user WHERE email LIKE %s", (f"%-{TAG}@sass.test",))
    db.execute("DELETE FROM enrollment WHERE classroom_id = %s", (OTHER_CLASS,))
    db.execute("DELETE FROM student WHERE id = %s", (OTHER_STUDENT,))
    db.execute("DELETE FROM classroom WHERE id = %s", (OTHER_CLASS,))
    db.execute("DELETE FROM teacher WHERE id = %s", (OTHER_TEACHER,))


def _protected(w):
    c, s = w["demo_class"], w["demo_student"]
    return [("GET", "/classrooms"),
            ("GET", f"/classrooms/{c}/students"),
            ("POST", f"/classrooms/{c}/reviews"),
            ("GET", "/reviews/some-run"),
            ("GET", f"/students/{s}/findings"),
            ("GET", f"/students/{s}/concepts"),
            ("GET", f"/students/{s}/concept-history")]


def test_every_data_endpoint_needs_a_login(world):
    for method, path in _protected(world):
        r = client.request(method, path)
        assert r.status_code == 401, (method, path, r.status_code)
        assert r.headers["www-authenticate"] == "Bearer"


def test_a_bad_token_is_rejected(world):
    for method, path in _protected(world):
        r = client.request(method, path, headers={"Authorization": "Bearer not-a-real-token"})
        assert r.status_code == 401, (method, path)


def test_health_and_login_stay_open(world):
    assert client.get("/health").status_code in (200, 503)   # never 401
    assert client.post("/auth/login", json={"email": "x@y.test", "password": "x"}).status_code == 401


def test_a_teacher_lists_only_their_own_classrooms(world):
    t = world["tokens"]
    demo = {c["id"] for c in client.get("/classrooms", headers=t["demo"]).json()}
    other = {c["id"] for c in client.get("/classrooms", headers=t["other"]).json()}
    admin = {c["id"] for c in client.get("/classrooms", headers=t["admin"]).json()}
    assert other == {OTHER_CLASS}
    assert OTHER_CLASS not in demo and world["demo_class"] in demo
    assert admin >= demo | other


def test_another_teachers_class_and_students_are_403(world, monkeypatch):
    monkeypatch.setattr(agentic_client, "start_sweep", lambda course: pytest.fail("must not start a review"))
    other = world["tokens"]["other"]
    c, s = world["demo_class"], world["demo_student"]
    for method, path in [("GET", f"/classrooms/{c}/students"),
                         ("POST", f"/classrooms/{c}/reviews"),
                         ("GET", f"/students/{s}/findings"),
                         ("GET", f"/students/{s}/concepts"),
                         ("GET", f"/students/{s}/concept-history")]:
        r = client.request(method, path, headers=other)
        assert r.status_code == 403, (method, path, r.status_code)


def test_own_class_and_students_work(world):
    t = world["tokens"]
    rows = client.get(f"/classrooms/{OTHER_CLASS}/students", headers=t["other"]).json()
    assert [r["student_id"] for r in rows] == [OTHER_STUDENT]
    assert client.get(f"/students/{OTHER_STUDENT}/concepts", headers=t["other"]).status_code == 200
    s = world["demo_student"]
    assert client.get(f"/students/{s}/concepts", headers=t["demo"]).status_code == 200
    assert client.get(f"/classrooms/{world['demo_class']}/students", headers=t["demo"]).status_code == 200


def test_admin_sees_every_class_and_student(world):
    admin = world["tokens"]["admin"]
    assert client.get(f"/classrooms/{OTHER_CLASS}/students", headers=admin).status_code == 200
    assert client.get(f"/students/{world['demo_student']}/findings", headers=admin).status_code == 200


def test_missing_is_404_even_for_another_teacher(world):
    other = world["tokens"]["other"]
    assert client.get("/classrooms/nope/students", headers=other).status_code == 404
    assert client.get("/students/nope/concepts", headers=other).status_code == 404


def test_a_disabled_account_loses_access_at_once(world):
    uid = db.execute("""INSERT INTO app_user (email, password_hash, role, teacher_id, display_name)
                        VALUES (%s, 'unused', 'teacher', 'demo-teacher', 'x') RETURNING id""",
                     (f"disabled-{TAG}@sass.test",))[0]["id"]
    h = {"Authorization": f"Bearer {auth.create_token(uid, 'teacher')}"}
    assert client.get("/classrooms", headers=h).status_code == 200
    db.execute("UPDATE app_user SET is_active = false WHERE id = %s", (uid,))
    assert client.get("/classrooms", headers=h).status_code == 401


def test_a_shared_student_shows_each_teacher_only_their_own_class(world):
    """A student in the demo teacher's class and the other teacher's class: the other teacher gets in
    (the student is in one of their classes) but sees none of the work from the demo teacher's class."""
    t = world["tokens"]
    shared = db.query("""SELECT s.student_id FROM submission s JOIN assignment a ON a.id = s.assignment_id
                         JOIN classroom c ON c.id = a.classroom_id JOIN finding f ON f.submission_id = s.id
                         WHERE c.teacher_id = 'demo-teacher' AND s.review_status = 'succeeded'
                           AND s.superseded_at IS NULL
                         LIMIT 1""")
    if not shared:
        pytest.skip("needs reviewed demo work (fill-demo)")
    s = shared[0]["student_id"]
    db.execute("INSERT INTO enrollment (classroom_id, student_id, start_date) VALUES (%s, %s, CURRENT_DATE)",
               (OTHER_CLASS, s))
    try:
        for path in (f"/students/{s}/findings", f"/students/{s}/concept-history"):
            r = client.get(path, headers=t["other"])
            assert r.status_code == 200, path
            assert r.json() == [], path
        concepts = client.get(f"/students/{s}/concepts", headers=t["other"]).json()
        assert concepts["concepts"] == []
        # the demo teacher and the admin still see the work from the demo class
        assert client.get(f"/students/{s}/findings", headers=t["demo"]).json()
        assert client.get(f"/students/{s}/findings", headers=t["admin"]).json()
    finally:
        db.execute("DELETE FROM enrollment WHERE classroom_id = %s AND student_id = %s", (OTHER_CLASS, s))


def test_each_class_says_where_its_reviews_came_from(world):
    """review_source: "demo" for fill-demo's answer-key rows, "test_model" for the fake model, "ai" for a
    real model, null when nothing is reviewed; it matches the latest reviewed submission's models."""
    rows = client.get("/classrooms", headers=world["tokens"]["admin"]).json()
    assert all(c["review_source"] in ("demo", "test_model", "ai", None) for c in rows)
    for c in rows:
        latest = db.query("""SELECT s.models FROM submission s JOIN assignment a ON a.id = s.assignment_id
                             WHERE a.classroom_id = %s AND s.review_status = 'succeeded'
                             ORDER BY s.reviewed_at DESC LIMIT 1""", (c["id"],))
        if not latest:
            assert c["review_source"] is None
            continue
        models = latest[0]["models"] or {}
        expected = ("demo" if "answer-key-demo" in models
                    else "test_model" if any(str(v).startswith("fake") for v in models.values())
                    else "ai")
        assert c["review_source"] == expected, c["id"]
    assert any(c["review_source"] == "demo" for c in rows)  # fill-demo's English 9 classes



@pytest.mark.parametrize(
    "endpoint, result_key",
    [
        ("concepts", "concepts"),
        ("concept-history", None),
    ],
)
def test_shared_student_explicit_other_classroom_is_hidden(
    world, endpoint, result_key
):
    """Verify that shared students' classroom data stays private."""

    tokens = world["tokens"]

    # Choose a classroom that actually contains concept data.
    picked = db.query("""
        SELECT cs.student_id, cs.classroom_id
        FROM concept_status_latest cs
        JOIN classroom c ON c.id = cs.classroom_id
        WHERE c.teacher_id = 'demo-teacher'
        ORDER BY cs.classroom_id, cs.student_id
        LIMIT 1
    """)

    assert picked, "Expected demo concept data for authorization testing"

    student_id = picked[0]["student_id"]
    demo_class = picked[0]["classroom_id"]

    def get_progress(headers):
        response = client.get(
            f"/students/{student_id}/{endpoint}",
            params={"classroom_id": demo_class},
            headers=headers,
        )
        assert response.status_code == 200

        body = response.json()
        return body[result_key] if result_key else body

    # Temporarily enroll the student in the second teacher's class.
    db.execute(
        """
        INSERT INTO enrollment (classroom_id, student_id, start_date)
        VALUES (%s, %s, CURRENT_DATE)
        """,
        (OTHER_CLASS, student_id),
    )

    try:
        # Prove that real data exists for the authorized teacher.
        assert get_progress(tokens["demo"]), (
            "Authorized teacher should see existing concept data"
        )

        # The other teacher must not see those classroom records.
        assert get_progress(tokens["other"]) == []

    finally:
        db.execute(
            """
            DELETE FROM enrollment
            WHERE classroom_id = %s AND student_id = %s
            """,
            (OTHER_CLASS, student_id),
        )

