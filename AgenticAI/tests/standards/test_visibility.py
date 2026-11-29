"""The visibility record: which assignment types can show each standard (reviewability-v2.csv's extra columns)."""
import pytest

from agentic.standards.visibility import load_visibility, visible

HEADER = "code,reviewable,reason,plant,multiple_choice,short_answer,paragraph,essay,rules\n"


def test_loads_flags_types_and_tags(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("﻿" + HEADER + "3.L.1.A.e,true,,false,,true,true,true,mastery depth\n"
                 "9-10.RL.3.D,true,,true,false,false,false,true,course_grade\n", encoding="utf-8")
    rec = load_visibility(p)
    v = rec["3.L.1.A.e"]
    assert v.reviewable and not v.plant and v.types == {"short_answer", "paragraph", "essay"}
    assert v.rules == {"mastery", "depth"} and v.shows("essay") and not v.shows("multiple_choice")
    assert visible(rec, "9-10.RL.3.D", "essay") and not visible(rec, "9-10.RL.3.D", "paragraph")
    assert not visible(rec, "7.RL.9.Z", "essay")


@pytest.mark.parametrize("row, where", [
    ("3.L.1.A.e,ture,,true,,,,,\n", "reviewable"), ("3.L.1.A.e,true,,true,,yes,,,\n", "short_answer"),
    ("3.L.1.A.e,true,,true,,,,,mastry\n", "mastry")])
def test_bad_values_name_the_line_and_code(tmp_path, row, where):
    p = tmp_path / "r.csv"
    p.write_text(HEADER + row, encoding="utf-8")
    with pytest.raises(ValueError, match=rf"line 2.*3\.L\.1\.A\.e.*{where}"):
        load_visibility(p)


def test_old_three_column_file_loads_as_nothing_visible(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("code,reviewable,reason\n3.L.1.A.a,true,\n", encoding="utf-8")
    v = load_visibility(p)["3.L.1.A.a"]
    assert v.reviewable and v.plant and v.types == frozenset() and v.rules == frozenset()
