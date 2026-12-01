"""the principal's school overview and the grade-level roll-up."""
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
def tokens():
    kid = db.query("SELECT student_id FROM enrollment ORDER BY student_id LIMIT 1")[0]["student_id"]
    t = {"admin": _token("admin", "admin"), "teacher": _token("teacher", "teacher", teacher_id="demo-teacher"),
         "student": _token("student", "student", student_id=kid)}
    yield t
    db.execute("DELETE FROM app_user WHERE email LIKE %s", (f"%-{TAG}@sass.test",))


def test_overview_totals_match_the_classes(tokens):
    r = client.get("/principal/overview", headers=tokens["admin"])
    assert r.status_code == 200
    body = r.json()
    classes, totals = body["classes"], body["totals"]
    assert totals["classes"] == len(classes) == db.query("SELECT COUNT(*) AS n FROM classroom")[0]["n"]
    assert totals["students"] == sum(c["students"] for c in classes)
    assert totals["students_need_attention"] == sum(c["students_need_attention"] for c in classes)
    assert set(totals) == {"classes", "students", "students_need_attention", "pending_pairs", "meetings_this_week"}
    g9 = [g for g in body["by_grade"] if g["grade_level"] == 9 and g["subject"] == "ela"][0]
    assert g9["classes"] == sum(1 for c in classes if c["grade_level"] == 9 and c["subject"] == "ela")
    period1 = [c for c in classes if c["classroom_id"] == "classroom_2.00-control"][0]
    assert {"improving", "declining"} <= set(period1)


def test_overview_is_principal_only(tokens):
    for who in ("teacher", "student"):
        assert client.get("/principal/overview", headers=tokens[who]).status_code == 403, who


def test_grade_rollup_lists_every_grade_9_class(tokens):
    r = client.get("/grade-levels/9/classes?subject=ela", headers=tokens["admin"])
    assert r.status_code == 200
    ids = {c["classroom_id"] for c in r.json()["classes"]}
    want = {x["id"] for x in db.query("SELECT id FROM classroom WHERE grade_level = 9 AND subject = 'ela'")}
    assert ids == want
    one = r.json()["classes"][0]
    assert {"skill_statuses", "skill_trends", "student_count", "students_needing_attention"} <= set(one)
    assert "weekly" not in one


def test_grade_with_no_classes_is_empty(tokens):
    r = client.get("/grade-levels/4/classes?subject=ela", headers=tokens["admin"])
    assert r.status_code == 200 and r.json()["classes"] == []


def test_teacher_grade_rollup_is_their_classes_only(tokens):
    r = client.get("/grade-levels/9/classes?subject=ela", headers=tokens["teacher"])
    assert r.status_code == 200
    mine = {x["id"] for x in db.query(
        "SELECT id FROM classroom WHERE grade_level = 9 AND subject = 'ela' AND teacher_id = 'demo-teacher'")}
    assert {c["classroom_id"] for c in r.json()["classes"]} == mine
    assert client.get("/grade-levels/9/classes", headers=tokens["student"]).status_code == 403


# ---- review quality: confidence and teacher answers ----------------------------------------

def _finding_count():
    return db.query("""SELECT COUNT(*) AS n FROM finding f JOIN submission s ON s.id = f.submission_id
                       WHERE s.superseded_at IS NULL AND s.review_status = 'succeeded'""")[0]["n"]


def test_review_quality_counts_add_up(tokens):
    r = client.get("/principal/review-quality", headers=tokens["admin"])
    assert r.status_code == 200
    body = r.json()
    assert body["findings"] == _finding_count()
    levels = body["confidence"]
    assert [c["label"] for c in levels] == ["High", "Medium", "Low"]
    assert sum(c["findings"] for c in levels) == body["findings"]
    for c in levels + body["skills"]:
        assert c["answered"] == c["agree"] + c["disagree"] + c["dismiss"] <= c["findings"]
    assert sum(c["answered"] for c in levels) == body["answered"]
    assert sum(s["findings"] for s in body["skills"]) == body["findings"]
    assert all(0 <= s["avg_confidence"] <= 1 for s in body["skills"] if s["avg_confidence"] is not None)
    assert set(body["stances"]) == {"agree", "disagree", "dismiss"}


def test_review_quality_counts_the_latest_answer_and_marks_simulated_ones(tokens):
    before = client.get("/principal/review-quality", headers=tokens["admin"]).json()
    fid = db.query("""SELECT f.id FROM finding f JOIN submission s ON s.id = f.submission_id
                      WHERE s.superseded_at IS NULL AND s.review_status = 'succeeded'
                        AND NOT EXISTS (SELECT 1 FROM teacher_response r WHERE r.finding_id = f.id)
                      ORDER BY f.id LIMIT 1""")[0]["id"]
    tid = db.query("SELECT teacher_id FROM classroom LIMIT 1")[0]["teacher_id"]
    db.execute("INSERT INTO teacher_response (finding_id, teacher_id, stance, reason) VALUES (%s, %s, 'agree', NULL)",
               (fid, tid))
    db.execute("INSERT INTO teacher_response (finding_id, teacher_id, stance, reason) "
               "VALUES (%s, %s, 'disagree', '[LLM teacher] not a fault')", (fid, tid))
    try:
        after = client.get("/principal/review-quality", headers=tokens["admin"]).json()
        assert after["answered"] == before["answered"] + 1           # one finding, its latest answer
        assert after["stances"]["disagree"] == before["stances"]["disagree"] + 1
        assert after["stances"]["agree"] == before["stances"]["agree"]
        assert after["simulated_answers"] == before["simulated_answers"] + 1
    finally:
        db.execute("DELETE FROM teacher_response WHERE finding_id = %s", (fid,))


def test_review_quality_is_principal_only(tokens):
    assert client.get("/principal/review-quality", headers=tokens["teacher"]).status_code == 403
