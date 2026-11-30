"""GET /standards, the full Missouri ELA corpus with a reviewable flag (standard_catalog)."""
import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)  # runs as the default test admin (conftest)


def _ready() -> bool:
    try:
        return bool(db.query("SELECT to_regclass('standard_catalog') IS NOT NULL AS ok")[0]["ok"]
                    and db.query("SELECT 1 FROM standard_reference LIMIT 1"))
    except db.DatabaseUnavailable:
        return False


if not _ready():
    pytest.skip("needs V11 (standard_reference) loaded: load-standards --reference", allow_module_level=True)


def test_full_corpus_is_539():
    r = client.get("/standards?limit=1000")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 539 and len(body["standards"]) == 539
    first = body["standards"][0]
    assert set(first) == {"code", "grade", "grade_min", "grade_max", "strand_code", "strand", "concept",
                          "description", "sub_expectation", "reviewable"}


def test_filter_by_grade_and_strand():
    rows = client.get("/standards?grade=9&strand=W&limit=1000").json()["standards"]
    assert rows and all(r["grade_min"] <= 9 <= r["grade_max"] and r["strand_code"] == "W" for r in rows)


def test_search_matches_code_and_text_and_is_literal():
    assert any(r["code"] == "9-10.W.3.A.a" for r in client.get("/standards?q=9-10.W.3.A").json()["standards"])
    assert client.get("/standards?q=revise").json()["total"] > 0
    assert client.get("/standards?q=%25").json()["total"] == 0  # a literal % matches nothing
    assert client.get("/standards?q=_").json()["total"] == 0


def test_reviewable_flag():
    reviewable = client.get("/standards?reviewable=true&limit=1000").json()
    expected = db.query("SELECT COUNT(*) AS n FROM standard_reference r JOIN standard s ON s.code = r.code")[0]["n"]
    assert reviewable["total"] == expected and all(r["reviewable"] for r in reviewable["standards"])
