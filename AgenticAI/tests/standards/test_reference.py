"""The full state corpus as a reference table (team issue #41: a standards page needs every MLS row,
not only the reviewable subset the review uses)."""
from pathlib import Path

import pytest
from fakes import clear_standards, std_row, xlsx_fixture

from agentic.config import PACKAGE_ROOT
from agentic.llm.fake import FakeEmbedder
from agentic.standards.loader import FULL_CORPUS, load, load_reference, normalize_rows, read_xlsx

# The lab keeps migrations at the repo root (db/); the team repo keeps them inside AgenticAI/db/.
MIGRATION = next(p for p in (PACKAGE_ROOT / "db" / "migrations" / "V11__standard_reference.sql",
                             PACKAGE_ROOT.parent / "db" / "migrations" / "V11__standard_reference.sql") if p.exists())


def test_full_corpus_is_the_state_file_and_normalizes_cleanly():
    assert FULL_CORPUS == PACKAGE_ROOT / "standards" / "curr-mls-standards-ela-2-12-sboe-2016.xlsx"
    rows = normalize_rows(read_xlsx(FULL_CORPUS))
    assert len(rows) == 539 and len({r.code for r in rows}) == 539
    assert not any("\xa0" in (r.description + (r.sub_expectation or "")) for r in rows)
    assert "Speaking/Listening" not in {r.strand for r in rows}
    assert {r.strand_code for r in rows} >= {"R", "RL", "RI", "W", "L", "SL"}


def _with_reference_table(conn):
    """Apply the migration inside the test's rolled-back transaction when the database lacks it."""
    if conn.execute("SELECT to_regclass('standard_reference')").fetchone()[0] is None:
        conn.execute(Path(MIGRATION).read_text(encoding="utf-8"))


@pytest.mark.db
def test_load_reference_replaces_rows_and_the_catalog_flags_reviewable(db_conn, tmp_path):
    _with_reference_table(db_conn)
    clear_standards(db_conn)
    db_conn.execute("DELETE FROM standard_reference")
    rows = normalize_rows(read_xlsx(xlsx_fixture(tmp_path, [std_row("t.1"), std_row("t.2"), std_row("t.3")])))
    load(db_conn, rows[:1], FakeEmbedder())  # only t.1 is reviewed
    assert load_reference(db_conn, rows) == 3
    assert load_reference(db_conn, rows[1:]) == 2  # rerunnable; a code no longer in the file is removed
    got = db_conn.execute("SELECT code, reviewable FROM standard_catalog ORDER BY code").fetchall()
    assert got == [("t.2", False), ("t.3", False)]
    load_reference(db_conn, rows)
    assert db_conn.execute("SELECT reviewable FROM standard_catalog WHERE code = 't.1'").fetchone()[0] is True
