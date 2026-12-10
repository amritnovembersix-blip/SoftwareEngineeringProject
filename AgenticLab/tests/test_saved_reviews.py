import pytest

from agentic_lab.saved_reviews import result_from_rows, saved_review_fn


def _row(code, verdict, support=None, reviewer="9-10-writing", **kw):
    base = dict(submission_id="u1", lms_submission_id="sub-1", attempt=1, pipeline="v2", submission_type="essay",
                models={"9-10-writing": "m"}, course_grade=9, code=code, verdict=verdict, support_level=support,
                working_grade=None, notable_strength=False, strength_note=None, confidence=0.8, reviewer=reviewer)
    base.update(kw)
    return base


def test_rebuilds_growth_areas_and_meets_from_rows():
    res = result_from_rows("c", "a1@2.00-control", "stu", [
        _row("9-10.W.1.A.a", "growth_area", "developing"),
        _row("3.L.1.A.e", "meets", reviewer="3-language"),
    ])
    assert res.pipeline == "v2" and res.course_grade == 9
    assert {(v.standard_code, v.verdict, v.support_level) for v in res.verdicts} == {
        ("9-10.W.1.A.a", "growth_area", "developing"), ("3.L.1.A.e", "meets", None)}
    assert res.submission_ref.submission_id == "sub-1"
    assert res.trace == {"source": "saved"}  # no stages: a rescore has no By stage rows


def test_a_review_with_no_verdicts_has_an_empty_list():
    res = result_from_rows("c", "a", "s", [_row(None, None, reviewer=None)])
    assert res.verdicts == []


def test_no_rows_is_a_lookup_error():
    with pytest.raises(LookupError):
        result_from_rows("c", "a", "s", [])


class _Cursor:
    def __init__(self, rows):
        self.rows, self.args = rows, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, args):
        self.args = args

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, rows):
        self.cur = _Cursor(rows)
        self.closed = False

    def cursor(self):
        return self.cur

    def close(self):
        self.closed = True


def test_review_fn_queries_by_lms_assignment_and_student():
    conn = _Conn([_row("9-10.W.1.A.a", "growth_area", "beginning")])
    fn = saved_review_fn("ignored", connect=lambda: conn)
    res = fn(None, "course", "ela9v2-a01@2.00-control", "abc", None)
    assert conn.cur.args == ("ela9v2-a01@2.00-control", "abc")
    assert res.verdicts[0].support_level == "beginning"
    fn.close()
    assert conn.closed
