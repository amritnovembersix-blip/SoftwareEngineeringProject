from agentic.config import Settings
from agentic.llm.fake import FakeChatModel
from agentic.summaries.safety import Claim, SummaryDraft
from agentic_lab import answer_key_source as aks
from agentic_lab.config import SYNTHETIC_DIR

S = Settings(fake_llm=True)
CDFD = "cdfd2232f1c51174158b192f802870062947d6c5a3d528cc58c3adef3a3cd8e5"


def _one():
    (r,) = aks.answer_key_results(SYNTHETIC_DIR, S.config_dir, "2.00-control", "ela9v2-a02", {CDFD})
    return r


def test_one_result_per_student_for_the_assignment():
    r = _one()
    assert r.submission_ref.user_id == CDFD and r.submission_ref.assignment_id.startswith("ela9v2-a02")
    assert r.findings and r.submission_type == "paragraph"


def test_the_summary_model_reads_a_review_not_demo_data():
    r = aks.as_teacher_review(_one(), {"5.L.1.B.b": "Use correct capitalization, punctuation and spelling"})
    texts = ([f.summary for f in r.findings] + [x for f in r.findings for x in f.reasons]
             + [v.strength_note or "" for v in r.verdicts] + [o.reason for o in r.observations]
             + [x.rationale for x in r.links])
    assert not any("demo" in t.lower() for t in texts)
    hit = next(f for f in r.findings if f.standard_code == "5.L.1.B.b")
    assert hit.summary.endswith("Use correct capitalization, punctuation and spelling")


def test_a_long_standard_fits_the_findings_40_word_limit():
    r = aks.as_teacher_review(_one(), {"5.L.1.B.b": " ".join(f"w{i}" for i in range(80))})
    hit = next(f for f in r.findings if f.standard_code == "5.L.1.B.b")
    assert len(hit.summary.split()) <= 40 and hit.summary.endswith("…")


def test_with_summary_sets_the_teacher_summary():
    r = aks.as_teacher_review(_one(), {})
    code = r.findings[0].standard_code
    chat = FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(claims=[Claim(text="x", citations=[code])])})
    out = aks.with_summary(r, chat, "Summarize. {notice}", "First paragraph.")
    assert out.assignment_summary.claims[0].citations == [code]
    assert out.prompt_versions["summary"] == "summary_assignment.v2" and "summary" in out.models
    assert "First paragraph." in chat.calls[-1][2]
