import csv
from collections import Counter
from pathlib import Path

import pytest

from agentic.standards import loader
from agentic.standards.visibility import SUBMISSION_TYPES
from agentic_lab.standards_v2 import (
    REVIEWABILITY_CSV, SOURCE_XLSX, apply_worksheet, build_reviewable_xlsx, draft_reviewability, read_reviewability,
    reviewable_codes, write_reviewability)

WS = Path(__file__).resolve().parents[1] / "docs/reviews/2026-11-25-standards-by-assignment-type-reviewed.csv"

SOURCE = SOURCE_XLSX
KEPT = {"R", "RL", "RI", "W", "L"}


def rows_from_corpus():
    return loader.normalize_rows(loader.read_xlsx(SOURCE))


def test_drops_rf_and_sl_strands():
    codes = {r.code for r in draft_reviewability(rows_from_corpus())}
    dropped = {r.code for r in rows_from_corpus() if r.strand_code in ("RF", "SL")}
    assert dropped and not (codes & dropped)


def test_rule_tags():
    tags = {r.code: r for r in draft_reviewability(rows_from_corpus())}
    assert tags["3.L.1.B.a"].reviewable is False and "legib" in tags["3.L.1.B.a"].reason
    assert tags["3.L.1.B.l"].reviewable is False
    assert tags["5.W.1.D.b"].reviewable is False
    assert tags["3.L.1.A.e"].reviewable is True
    assert tags["9-10.RI.1.A"].reviewable is True


def test_draft_covers_every_r_rl_ri_w_l_row():
    expected = [r for r in rows_from_corpus() if r.strand_code in KEPT]
    draft = draft_reviewability(rows_from_corpus())
    assert len(draft) == len(expected) == 462
    assert Counter(r.strand_code for r in expected)["W"] == 163


def _write(path, rows):
    write_reviewability(path, rows)


def test_csv_round_trip(tmp_path):
    p = tmp_path / "r.csv"
    rows = draft_reviewability(rows_from_corpus())
    _write(p, rows)
    assert p.read_text(encoding="utf-8").splitlines()[0] == ("code,reviewable,reason,plant,multiple_choice,"
                                                          "short_answer,paragraph,essay,rules")
    back = read_reviewability(p)
    assert list(back.values()) == rows
    assert reviewable_codes(p) == {r.code for r in rows if r.reviewable}


def test_build_xlsx_keeps_only_reviewable(tmp_path):
    p, out = tmp_path / "r.csv", tmp_path / "o.xlsx"
    rows = draft_reviewability(rows_from_corpus())
    _write(p, rows)
    n = build_reviewable_xlsx(SOURCE, p, out)
    got = [r.code for r in loader.normalize_rows(loader.read_xlsx(out))]
    assert set(got) == reviewable_codes(p) and n == len(got)


def test_build_refuses_csv_missing_codes(tmp_path):
    p = tmp_path / "r.csv"
    rows = draft_reviewability(rows_from_corpus())
    _write(p, rows[1:])
    with pytest.raises(ValueError, match=rows[0].code):
        build_reviewable_xlsx(SOURCE, p, tmp_path / "o.xlsx")


def test_reference_rule_matches_sub_expectations_only():
    tags = {r.code: r for r in draft_reviewability(rows_from_corpus())}
    for code in ("9-10.RL.1.B", "9-10.RI.1.B", "6.RL.1.B"):
        assert tags[code].reviewable is True, code
    assert tags["3.R.1.B.f"].reviewable is False  # "using a dictionary or a glossary..." sub-expectation


def test_read_reviewability_is_strict(tmp_path):
    path = tmp_path / "r.csv"
    path.write_text("code,reviewable,reason\n3.L.1.A.a, TRUE ,\n3.L.1.A.b,False,why\n", encoding="utf-8")
    got = read_reviewability(path)
    assert got["3.L.1.A.a"].reviewable is True and got["3.L.1.A.b"].reviewable is False
    path.write_text("code,reviewable,reason\n3.L.1.A.a,true,\n3.L.1.A.b,yes,\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"3\.L\.1\.A\.b.*|line 3"):
        read_reviewability(path)
    with pytest.raises(ValueError, match="line 3"):
        read_reviewability(path)


def test_reads_csv_with_excel_utf8_bom(tmp_path):
    path = tmp_path / "r.csv"
    path.write_text("\ufeffcode,reviewable,reason\n3.L.1.A.a,true,\n3.L.1.A.b,false,why\n", encoding="utf-8")
    got = read_reviewability(path)
    assert list(got) == ["3.L.1.A.a", "3.L.1.A.b"]
    assert got["3.L.1.A.b"].reason == "why"
    assert reviewable_codes(path) == {"3.L.1.A.a"}


def test_build_fixes_the_known_source_errors(tmp_path):
    """Typos and slips in the state's file are fixed in the reviewable copy; the source stays as published."""
    p, out = tmp_path / "r.csv", tmp_path / "o.xlsx"
    _write(p, [r.model_copy(update={"reviewable": True}) for r in draft_reviewability(rows_from_corpus())])
    build_reviewable_xlsx(SOURCE, p, out)
    got = {r.code: r for r in loader.normalize_rows(loader.read_xlsx(out))}
    assert got["3.W.2.C.c"].sub_expectation.startswith("establish and organize an event sequence")
    assert got["4.R.4.A.d"].sub_expectation.endswith("help readers to comprehend text")
    assert all(got[c].description == "Read, infer, analyze, and draw conclusions to:"
               for c in got if c.startswith("5.R.2.A."))
    wb = __import__("openpyxl").load_workbook(out, read_only=True)
    letters = {str(r[1]).strip(): str(r[9]).strip() for r in wb.worksheets[0].iter_rows(min_row=2, values_only=True)}
    assert letters["3.W.2.A.f"] == "f" and letters["5.R.2.A.f"] == "f"


def _worksheet():
    with WS.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_worksheet_applies_drops_changes_types_and_tags():
    rows, nowhere = apply_worksheet(read_reviewability(REVIEWABILITY_CSV), _worksheet())
    by = {r.code: r for r in rows}
    dropped = [r for r in rows if r.reason == "dropped in review 2026-11-27"]
    assert len(dropped) == 80 and all(not r.reviewable and not r.plant for r in dropped)
    assert {c for c, r in by.items() if r.reviewable and not r.plant} == {"3.L.1.A.e", "5.L.1.B.g"}
    assert by["4.L.1.A.i"].plant and by["4.L.1.A.i"].types == set(SUBMISSION_TYPES)
    assert not by["7.RL.3.D"].reviewable and by["9-10.RL.3.D"].rules >= {"course_grade"}
    assert by["9-10.RL.1.A"].types == set(SUBMISSION_TYPES) and "depth" in by["9-10.RL.1.A"].rules
    assert by["9-10.RL.1.B"].types == {"multiple_choice", "short_answer"}
    assert "final_draft" in by["5.W.1.B.b"].rules and by["5.W.1.B.b"].types == {"essay"}
    assert "9-10.RL.3.C" in nowhere and "3.R.1.B.b" in nowhere


def test_worksheet_code_missing_from_record_is_an_error():
    rows = _worksheet() + [{"code": "9-10.RL.9.Z", "status": "x"}]
    with pytest.raises(ValueError, match=r"9-10\.RL\.9\.Z"):
        apply_worksheet(read_reviewability(REVIEWABILITY_CSV), rows)


def test_reapplying_a_revised_worksheet_can_undo_a_drop():
    """build-visibility is re-run on later worksheet revisions: a row moved from drop back to x is reviewed again."""
    ws = _worksheet()
    first, _ = apply_worksheet(read_reviewability(REVIEWABILITY_CSV), ws)
    code = next(d["code"] for d in ws if d["status"].strip().lower() == "drop")
    revised = [{**d, "status": "x", "ok_essay": "y"} if d["code"] == code else d for d in ws]
    again, _ = apply_worksheet({r.code: r for r in first}, revised)
    r = next(x for x in again if x.code == code)
    assert r.reviewable and r.plant and r.reason == "" and r.types == {"essay"}
