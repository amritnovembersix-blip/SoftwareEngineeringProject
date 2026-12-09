from agentic.llm.fake import FakeChatModel
from agentic.models import Finding, Verdict
from agentic.summaries.assignment import summarize_assignment
from agentic.summaries.safety import UNTRUSTED_NOTICE, Claim, SummaryDraft

TEMPLATE = "Summarize the review for the teacher.\n\n{notice}"


def _finding(code="9.W.1.A.a"):
    return Finding(standard_code=code, concept="c", description="d", paragraphs=[1], reasons=["r"],
                   observation_count=1, summary="Thesis is unclear.", support_level="developing", confidence=0.9)


def _chat(claims):
    return FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(claims=claims)})


def test_summarize_wraps_text_and_filters():
    chat = _chat([Claim(text="Thesis unclear", citations=["9.W.1.A.a"]),
                  Claim(text="Invented", citations=["9.X.9.Z"])])
    verdicts = [Verdict(standard_code="9.L.1.A", verdict="meets", reviewer="r")]
    draft, usage = summarize_assignment(chat, TEMPLATE, "essay", [_finding()], verdicts, "Para one.\n\nPara two.")
    assert [c.text for c in draft.claims] == ["Thesis unclear"]
    system, user = chat.calls[0][1], chat.calls[0][2]
    assert "<student_submission>" in user and UNTRUSTED_NOTICE in system + user
    assert "[1] Para one." in user and "[2] Para two." in user  # numbered so injection_segment means something
    assert "9.W.1.A.a" in user and "confidence 0.9" in user and usage.input_tokens > 0


def test_meets_verdicts_are_citable():
    chat = _chat([Claim(text="Strong conventions", citations=["9.L.1.A"])])
    verdicts = [Verdict(standard_code="9.L.1.A", verdict="meets", reviewer="r")]
    draft, _ = summarize_assignment(chat, TEMPLATE, "essay", [], verdicts, "x")
    assert len(draft.claims) == 1


def test_mc_summary_has_no_submission_block():
    chat = _chat([])
    summarize_assignment(chat, TEMPLATE, "multiple_choice", [_finding()], [], None)
    assert "<student_submission>" not in chat.calls[0][2]
    assert "multiple_choice" in chat.calls[0][2]


def test_segments_listed_only_when_the_finding_has_them():
    chat = _chat([])
    no_segments = _finding("9.L.1.A").model_copy(update={"paragraphs": []})
    summarize_assignment(chat, TEMPLATE, "essay", [_finding(), no_segments], [], "x")
    lines = chat.calls[0][2].splitlines()
    assert any(line.startswith("- 9.W.1.A.a") and "segments [1]" in line for line in lines)
    assert any(line.startswith("- 9.L.1.A ") and "segments" not in line for line in lines)
