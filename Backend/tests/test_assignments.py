"""a class's assignments, and findings/strengths limited to one class."""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth import CurrentUser, current_user
from app.main import app

client = TestClient(app)  # the default test admin (conftest)
P1 = "classroom_2.00-control"


def _ready() -> bool:
    try:
        return bool(db.query("SELECT 1 FROM assignment WHERE classroom_id = %s LIMIT 1", (P1,)))
    except db.DatabaseUnavailable:
        return False


if not _ready():
    pytest.skip("needs the demo data (fill-demo)", allow_module_level=True)


def test_assignments_list_with_counts():
    r = client.get(f"/classrooms/{P1}/assignments")
    assert r.status_code == 200
    rows = r.json()["assignments"]
    assert len(rows) == db.query("SELECT COUNT(*) AS n FROM assignment WHERE classroom_id = %s", (P1,))[0]["n"]
    first = rows[0]
    assert set(first) == {"assignment_id", "title", "submission_type", "due_at", "module", "submissions", "reviewed",
                          "focus", "students_flagged", "top_skills"}
    dues = [x["due_at"] for x in rows if x["due_at"]]
    assert dues == sorted(dues, reverse=True)
    assert any(x["reviewed"] > 0 for x in rows) and all(x["reviewed"] <= x["submissions"] for x in rows)


def test_assignments_403_for_other_teacher():
    app.dependency_overrides[current_user] = lambda: CurrentUser(
        id=0, email="x@sass.test", role="teacher", teacher_id="someone-else", display_name="X")
    try:
        assert client.get(f"/classrooms/{P1}/assignments").status_code == 403
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_findings_and_strengths_classroom_filter():
    sid = db.query("SELECT student_id FROM enrollment WHERE classroom_id = %s ORDER BY student_id LIMIT 1",
                   (P1,))[0]["student_id"]
    for path in ("findings", "strengths"):
        all_rows = client.get(f"/students/{sid}/{path}").json()
        mine = client.get(f"/students/{sid}/{path}?classroom_id={P1}").json()
        other = client.get(f"/students/{sid}/{path}?classroom_id=classroom_1.01").json()
        assert mine == all_rows and mine, path  # the demo student is in one class
        assert other == [], path


def _assignment_with_verdicts() -> str:
    return db.query("""
        SELECT s.assignment_id FROM submission s JOIN verdict v ON v.submission_id = s.id
        JOIN assignment a ON a.id = s.assignment_id
        WHERE a.classroom_id = %s AND v.verdict = 'growth_area' AND s.superseded_at IS NULL
        GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1
    """, (P1,))[0]["assignment_id"]


def _restore_info_after(aid):
    """Put back the assignment's loaded assignment_info row (or none) when a test changes it."""
    before = db.query("SELECT module, targets FROM assignment_info WHERE assignment_id = %s", (aid,))

    def restore():
        db.execute("DELETE FROM assignment_info WHERE assignment_id = %s", (aid,))
        if before:
            db.execute("INSERT INTO assignment_info (assignment_id, module, targets) VALUES (%s, %s, %s)",
                       (aid, before[0]["module"], before[0]["targets"]))
    return restore


def test_assignment_summary_counts_students_per_skill():
    aid = _assignment_with_verdicts()
    r = client.get(f"/classrooms/{P1}/assignments/{aid}/summary")
    assert r.status_code == 200
    body = r.json()
    assert set(body["assignment"]) == {"assignment_id", "title", "submission_type", "due_at", "module", "targets"}
    assert body["students_reviewed"] > 0
    assert 0 < body["students_flagged"] <= body["students_reviewed"]
    skills = body["skills"]
    assert skills and set(skills[0]) == {"concept_code", "skill_code", "strand", "concept_name", "focus",
                                         "meets", "growth_area", "not_evident"}
    for s in skills:
        # one result per student per skill: growth area wins over meets, meets over not evident
        assert s["meets"] + s["growth_area"] + s["not_evident"] == body["students_reviewed"], s
        assert s["focus"] or s["meets"] + s["growth_area"] > 0, s  # skills nobody showed are left out
    assert max(s["growth_area"] for s in skills) <= body["students_flagged"]
    # focus skills first, then the most students with a growth area
    keys = [(not s["focus"], -s["growth_area"]) for s in skills]
    assert keys == sorted(keys)


def test_assignment_summary_uses_assignment_info():
    aid = _assignment_with_verdicts()
    concept = client.get(f"/classrooms/{P1}/assignments/{aid}/summary").json()["skills"][-1]["concept_code"]
    restore = _restore_info_after(aid)
    db.execute("INSERT INTO assignment_info (assignment_id, module, targets) VALUES (%s, 'Unit 1', %s) "
               "ON CONFLICT (assignment_id) DO UPDATE SET module = EXCLUDED.module, targets = EXCLUDED.targets",
               (aid, [concept]))
    try:
        body = client.get(f"/classrooms/{P1}/assignments/{aid}/summary").json()
        assert body["assignment"]["module"] == "Unit 1" and body["assignment"]["targets"] == [concept]
        assert body["skills"][0]["concept_code"] == concept and body["skills"][0]["focus"] is True
    finally:
        restore()


def test_assignment_summary_404_for_another_class():
    other = db.query("SELECT id FROM assignment WHERE classroom_id <> %s LIMIT 1", (P1,))
    for aid in ["no-such-assignment"] + [o["id"] for o in other]:
        assert client.get(f"/classrooms/{P1}/assignments/{aid}/summary").status_code == 404, aid


def test_assignment_list_tells_each_assignments_story():
    """Each assignment: its focus skills (named), how many students had a growth area, and the top 3
    skills by students, one skill name across grade levels."""
    rows = {r["assignment_id"]: r for r in client.get(f"/classrooms/{P1}/assignments").json()["assignments"]}
    aid = _assignment_with_verdicts()
    row = rows[aid]
    summary = client.get(f"/classrooms/{P1}/assignments/{aid}/summary").json()
    assert row["students_flagged"] == summary["students_flagged"]
    top = row["top_skills"]
    assert 0 < len(top) <= 3
    assert set(top[0]) == {"concept_name", "grades", "students"}
    assert [t["students"] for t in top] == sorted((t["students"] for t in top), reverse=True)
    assert all(t["students"] <= row["students_flagged"] for t in top)
    assert len({t["concept_name"] for t in top}) == len(top)  # a name appears once
    # a skill's student count is at least its count at any one grade level
    by_name = {}
    for s in summary["skills"]:
        by_name[s["concept_name"]] = max(by_name.get(s["concept_name"], 0), s["growth_area"])
    assert all(t["students"] >= by_name[t["concept_name"]] for t in top)
    assert all(set(f) == {"concept_code", "concept_name", "reviewed"} for f in row["focus"])


def test_focus_skill_sass_does_not_review_is_named_and_marked():
    """A focus skill outside the reviewed standards (only in standard_reference) keeps its name and
    says it isn't reviewed, so the page doesn't imply SASS checked it."""
    missing = db.query("""
        SELECT r.code FROM standard_reference r
        WHERE r.code ~ '^[0-9-]+[.][A-Z]+[.][0-9]+[.][A-Z]$'
          AND NOT EXISTS (SELECT 1 FROM standard s WHERE s.code = r.code OR s.code LIKE r.code || '.%%')
        LIMIT 1""")
    if not missing:
        pytest.skip("every reference concept is reviewed here")
    code = missing[0]["code"]
    aid = _assignment_with_verdicts()
    restore = _restore_info_after(aid)
    db.execute("INSERT INTO assignment_info (assignment_id, targets) VALUES (%s, %s) "
               "ON CONFLICT (assignment_id) DO UPDATE SET targets = EXCLUDED.targets", (aid, [code]))
    try:
        row = {r["assignment_id"]: r for r in client.get(f"/classrooms/{P1}/assignments").json()["assignments"]}[aid]
        (focus,) = row["focus"]
        assert focus["concept_code"] == code and focus["concept_name"] != code and focus["reviewed"] is False
    finally:
        restore()
