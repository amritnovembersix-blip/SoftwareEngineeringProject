"""Demo reviews built from the answer key: rows the team can build against, labelled as demo data by their reviewer
(answer-key-demo) only, so the analyst and the summaries read them as a review."""
import pytest

from agentic.models import word_count
from agentic.tuning import load_conditions
from agentic_lab.config import lab_settings
from agentic_lab.fill_demo import REVIEWER, demo_results, fill_demo
from agentic_lab.synth.families import load_families


@pytest.fixture
def results():
    s = lab_settings(None)
    families = load_families(s.data_dir / "skill_families.json")
    return list(demo_results(s.data_dir, "2.00-control", 3, families, load_conditions(s.config_dir)))


def test_one_result_per_submission_through_the_week(results):
    assert len(results) == 18 * 6  # 2 assignments a week, weeks 1-3
    assert len({r.submission_ref.submission_id for r in results}) == len(results)


def test_every_row_is_labelled_and_fits_the_schema(results):
    for r in results:
        assert r.pipeline == "v2" and r.models == {REVIEWER: "answer-key"}
        assert all(v.reviewer == REVIEWER for v in r.verdicts)
        assert all(1 <= word_count(o.reason) <= 12 for o in r.observations)
        assert all(1 <= word_count(f.summary) <= 40 for f in r.findings)
        codes = [v.standard_code for v in r.verdicts]
        assert len(codes) == len(set(codes))
        assert {f.standard_code for f in r.findings} == {
            v.standard_code for v in r.verdicts if v.verdict == "growth_area"}


def test_the_text_reads_as_a_review_not_as_demo_data(results):
    # A teacher test: the analyst told the teacher "every finding is labeled Demo data, not a real review".
    texts = [t for r in results for t in (
        [f.summary for f in r.findings] + [x for f in r.findings for x in f.reasons] + [o.reason for o in r.observations]
        + [k.rationale for k in r.links] + [v.strength_note for v in r.verdicts if v.strength_note])]
    assert texts and not [t for t in texts if "demo" in t.lower()]


def test_segments_are_inside_the_submission(results):
    # A teacher test: findings on segments 8-15 of a submission with 4, so the excerpt tool could not show them.
    from agentic.lms.coursedir_client import CourseDirLMSClient
    from agentic.review.v2.segment import segment

    lms = CourseDirLMSClient(lab_settings(None).data_dir, "2.00-control")
    counts = {}
    for r in results:
        ref = r.submission_ref
        key = (ref.assignment_id, ref.user_id)
        if key not in counts:
            sub = lms.get_submission(ref.course_id, ref.assignment_id, ref.user_id)
            counts[key] = len(segment(sub, lms.get_assignment(ref.course_id, ref.assignment_id))[0])
        n = max(1, counts[key])
        assert all(1 <= s <= n for v in r.verdicts for s in v.segments), (key, n)
        assert all(1 <= o.paragraph <= n for o in r.observations)
    assert any(c > 1 for c in counts.values())


def test_links_join_findings_of_the_same_submission_down_to_grades_3_to_5(results):
    links = [(r, k) for r in results for k in r.links]
    assert links, "layered students should produce root-cause links"
    for r, k in links:
        found = {f.standard_code for f in r.findings}
        assert k.finding_code in found and k.root_code in found
        assert int(k.root_code.split(".")[0]) <= 5


def test_students_differ_and_some_have_strengths(results):
    assert len({len(r.findings) for r in results}) > 1
    assert any(v.notable_strength for r in results for v in r.verdicts)


def test_finding_text_varies_by_assignment(results):
    """Team issue #41: every assignment showed the same three texts, so switching assignments looked broken."""
    reasons_by_skill = {}
    for r in results:
        for f in r.findings:
            reasons_by_skill.setdefault((r.submission_ref.user_id, f.standard_code), set()).update(f.reasons)
    repeated = [rs for rs in reasons_by_skill.values() if len(rs) > 1]
    assert repeated, "a skill flagged on several assignments should read differently on each"
    titles = {r.submission_ref.assignment_id: r for r in results}
    assert len({f.summary for r in titles.values() for f in r.findings}) > 3


def test_some_grade_3_to_5_roots_need_support(results):
    """Team issue #41: with every root at Approaching, no grade 3-5 skill could need attention."""
    deep = {r.submission_ref.user_id for r in results for f in r.findings
            if int(f.standard_code.split(".")[0].split("-")[0]) <= 5 and f.support_level in ("developing", "beginning")}
    students = {r.submission_ref.user_id for r in results}
    assert 2 <= len(deep) <= len(students) // 2


@pytest.mark.db
def test_fill_gives_the_team_rows_in_every_view():
    import psycopg

    s = lab_settings()
    try:
        psycopg.connect(s.database_url_local, connect_timeout=2).close()
    except psycopg.OperationalError:
        pytest.skip("Postgres is not running")
    first = fill_demo(s, through_week=3, reset=True)
    assert first.saved == 2 * 18 * 6 and first.needs_attention > 0 and first.groups > 0
    again = fill_demo(s, through_week=3)
    assert again.saved == 0 and again.already_there == first.saved  # safe to run twice
    with psycopg.connect(s.database_url_local) as c:
        for view in ("concept_status_latest", "class_concept_week_latest", "reteach_group_latest", "peer_pair_latest"):
            assert c.execute(f"SELECT count(*) FROM {view}").fetchone()[0] > 0, view
        assert c.execute("SELECT count(*) FROM finding_link").fetchone()[0] > 0
    fill_demo(s, through_week=0, reset=True)  # leave the test database without reviews


def test_standards_are_found_through_the_package_not_a_folder_name():
    """The lab sits next to agentic/ here but next to AgenticAI/ in the team repo."""
    from agentic.config import PACKAGE_ROOT
    from agentic_lab.standards_v2 import REVIEWABILITY_CSV

    assert REVIEWABILITY_CSV == PACKAGE_ROOT / "standards" / "reviewability-v2.csv"
    assert REVIEWABILITY_CSV.exists()
