"""AI summaries for the fill-demo data, so the professor's copy has summaries, overviews and student summaries."""
import re
from datetime import datetime, timezone

import pytest

from agentic.coursedata import ItemAnswer, SubmissionRow
from agentic.llm.fake import FakeChatModel
from agentic.models import Finding
from agentic.summaries.safety import Claim, SummaryDraft
from agentic_lab.backfill_summaries import backfill, for_prompt, submission_text

# A standard code anywhere in the prompt, e.g. 9-10.W.1.A.a or 5.L.2.B
_CODE = re.compile(r"(?<![\w.-])(?:\d+-)?\d+\.[A-Z]+\.\d+\.[A-Z](?:\.[a-z])?(?!\w)")


def _row(**body) -> SubmissionRow:
    return SubmissionRow(student_hash="s1", submission_id="sub1", attempt=1, assignment_id="a01",
                         course_id="classroom_2.00-control", submitted_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
                         **body)


def test_essay_text_joins_paragraphs():
    assert submission_text(_row(paragraphs=["One.", "Two."]), "essay") == "One.\n\nTwo."


def test_multiple_choice_sends_no_text():
    row = _row(answers=[ItemAnswer(item_id="q1", choice="B")])
    assert submission_text(row, "multiple_choice") is None


def test_short_answer_joins_item_texts():
    row = _row(answers=[ItemAnswer(item_id="q1", text="First."), ItemAnswer(item_id="q2", text="Second.")])
    assert submission_text(row, "short_answer") == "First.\n\nSecond."


def _demo_finding(code="9-10.W.1.A.a"):
    return Finding(standard_code=code, concept="W.1.A", description="", paragraphs=[3],
                   reasons=["Demo data: the claim is stated but not explained."], observation_count=1,
                   severity="developing", support_level="developing",
                   summary="Demo data, not a real review: developing growth area on The Lottery.", confidence=0.8)


def test_for_prompt_says_what_the_standard_means_and_what_was_seen():
    """The model was given only codes and the same generic text for every finding, and guessed meanings."""
    [out] = for_prompt([_demo_finding()], {"9-10.W.1.A.a": "Write arguments to support claims."})
    assert out.summary == ("Standard: Write arguments to support claims. "
                           "Observed: the claim is stated but not explained.")
    assert "Demo data" not in out.summary


def test_for_prompt_drops_made_up_segments():
    """fill-demo numbers each finding's segment 1, 2, 3...; those match nothing in the student's work."""
    [out] = for_prompt([_demo_finding()], {})
    assert out.paragraphs == []
    assert out.model_dump(exclude={"summary", "paragraphs"}) == _demo_finding().model_dump(
        exclude={"summary", "paragraphs"})


def test_for_prompt_without_a_description_keeps_the_observation():
    [out] = for_prompt([_demo_finding()], {})
    assert out.summary == "Observed: the claim is stated but not explained."


def _fake_chat() -> FakeChatModel:
    def draft(_system: str, user: str) -> SummaryDraft:
        codes = _CODE.findall(user)
        return SummaryDraft(claims=[Claim(text="A claim.", citations=[codes[0]])] if codes else [])
    return FakeChatModel({SummaryDraft: draft})


@pytest.mark.db
def test_backfill_writes_summaries_overviews_and_releases(monkeypatch):
    import psycopg

    from agentic import wiring
    from agentic_lab.config import lab_settings
    from agentic_lab.fill_demo import fill_demo

    s = lab_settings()
    try:
        psycopg.connect(s.database_url_local, connect_timeout=2).close()
    except psycopg.OperationalError:
        pytest.skip("Postgres is not running")
    chat = _fake_chat()
    monkeypatch.setattr(wiring, "build_chat", lambda _s: chat)
    fill_demo(s, through_week=2, reset=True)
    try:
        dry = backfill(s, through_week=2, dry_run=True)
        assert dry.pending == 2 * 18 * 4 and dry.written == 0
        first = backfill(s, through_week=2, chat=chat)
        assert first.written + first.empty == first.pending == dry.pending and first.failed == 0
        assert first.overviews > 0 and first.released > 0
        assert backfill(s, through_week=2, chat=chat).pending == first.empty  # rerunnable: only empties retry
        with psycopg.connect(s.database_url_local) as c:
            teacher = c.execute("SELECT count(*) FROM assignment_summary WHERE audience = 'teacher'").fetchone()[0]
            assert teacher == first.written
            held = c.execute(
                "SELECT count(*) FROM assignment_summary s JOIN class_report r ON r.classroom_id = s.classroom_id "
                "AND r.assignment_id = s.assignment_id AND r.status = 'open' "
                "WHERE s.audience = 'student' AND s.released_at IS NOT NULL").fetchone()[0]
            assert held == 0  # the open report's assignment is left for the analyst walk-through
    finally:
        fill_demo(s, through_week=0, reset=True)
