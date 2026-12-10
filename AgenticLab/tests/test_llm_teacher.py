"""The LLM teacher's pure parts: settings, prompt, reply, scoring, report and posting."""
import pytest
from pydantic import ValidationError

from agentic.config import Settings
from agentic.llm.base import Usage
from agentic.lms.base import Assignment

from agentic_lab import llm_teacher as lt
from agentic_lab.config import teacher_settings


def finding(fid="f1", codes=("3.L.1.A.a",), confidence=0.91, segments=(2,), **kw):
    base = dict(finding_id=fid, codes=list(codes), standard_texts=["Use nouns correctly."],
                condition="a full essay", summary="Grammar: growth area in S2.", support_level="developing",
                confidence=confidence, evidence=[lt.Evidence(segment=s, reason="Noun is misused.") for s in segments],
                responded=False)
    return lt.FindingRow(**{**base, **kw})


ASSIGNMENT = Assignment(id="a", name="Rhetorical analysis", description="Analyze the speech.")


# -- settings ------------------------------------------------------------------------------------------------

def env(tmp_path, text):
    p = tmp_path / ".env"
    p.write_text(text, encoding="utf-8")
    return p


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("PROVIDER", "MODEL", "API_KEY", "RPM", "REASONING"):
        monkeypatch.delenv(f"TEACHER_LLM_{name}", raising=False)


def test_teacher_settings_need_their_own_model(tmp_path):
    with pytest.raises(ValueError, match="TEACHER_LLM_MODEL"):
        teacher_settings(Settings(llm_model="x"), env(tmp_path, ""))


def test_teacher_settings_override_the_llm_values(tmp_path):
    f = env(tmp_path, "TEACHER_LLM_PROVIDER=anthropic\nTEACHER_LLM_MODEL=judge\nTEACHER_LLM_API_KEY=k2\n"
                      "TEACHER_LLM_RPM=40\n")
    s = teacher_settings(Settings(llm_provider="gemini", llm_model="x", llm_api_key="k1"), f)
    assert (s.llm_provider, s.llm_model, s.llm_api_key, s.llm_rpm) == ("anthropic", "judge", "k2", 40)


def test_another_providers_key_is_never_reused(tmp_path):
    f = env(tmp_path, "TEACHER_LLM_PROVIDER=anthropic\nTEACHER_LLM_MODEL=judge\n")
    with pytest.raises(ValueError, match="TEACHER_LLM_API_KEY"):
        teacher_settings(Settings(llm_provider="gemini", llm_api_key="gemini-key"), f)


def test_teacher_must_differ_from_the_reviewer_models():
    models = [{"3-writing": "claude-haiku-9@low", "verify": "jev-1", "root_cause": "claude-haiku-9"}]
    with pytest.raises(ValueError, match="reviewer"):
        lt.check_distinct("claude-haiku-9", models)
    lt.check_distinct("claude-sonnet-9", models)


# -- prompt ----------------------------------------------------------------------------------------------------

def test_prompt_has_the_essay_segments_standard_and_evidence():
    p = lt.build_prompt(ASSIGNMENT, ["First.", "Second."], "paragraph", finding(codes=["3.L.1.A.a"]))
    for part in ("Analyze the speech.", "[S1] First.", "[S2] Second.", "3.L.1.A.a", "Use nouns correctly.",
                 "a full essay", "Grammar: growth area in S2.", "developing", "S2: Noun is misused."):
        assert part in p


def test_prompt_never_shows_the_ai_confidence():
    """Showing it would anchor the teacher and make the calibration chart circular."""
    p = lt.build_prompt(ASSIGNMENT, ["One."], "paragraph", finding(confidence=0.9137))
    assert "0.91" not in p and "91" not in p and "confidence" not in p.lower()
    assert "confidence" not in lt.SYSTEM.lower()


# -- reply -----------------------------------------------------------------------------------------------------

def test_reply_parses_and_rejects_unknown_stances():
    a = lt.TeacherAnswer.model_validate_json('{"stance": "disagree", "reason": "The noun is right."}')
    assert a.stance == "disagree"
    with pytest.raises(ValidationError):
        lt.TeacherAnswer.model_validate_json('{"stance": "maybe", "reason": "x"}')


@pytest.mark.parametrize("stance", ["disagree", "dismiss"])
def test_disagree_and_dismiss_need_a_reason(stance):
    with pytest.raises(ValueError, match="reason"):
        lt.post_reason(lt.TeacherAnswer(stance=stance, reason="  "))


def test_posted_reason_is_labelled_and_fits_the_endpoint():
    out = lt.post_reason(lt.TeacherAnswer(stance="agree", reason="word " * 200))
    assert out.startswith("[LLM teacher] ") and len(out) <= 500
    assert lt.post_reason(lt.TeacherAnswer(stance="agree", reason="")) == "[LLM teacher]"


# -- scoring ---------------------------------------------------------------------------------------------------

def test_planted_codes_include_any_of_slots():
    row = {"weaknesses": [{"standard": "a", "level": 1}], "any_of": [{"family": "f", "codes": ["b", "c"], "level": 1}]}
    assert lt.planted_codes(row) == {"a", "b", "c"}


def answered(codes, stance, planted, confidence=0.9):
    return lt.Answered(finding=finding(codes=codes, confidence=confidence),
                       answer=lt.TeacherAnswer(stance=stance, reason="r"), planted=planted,
                       usage=Usage(input_tokens=1000, output_tokens=100, estimated=False))


def test_score_splits_agreement_by_planted():
    rows = [answered(["a"], "agree", True), answered(["b"], "disagree", True),
            answered(["c"], "agree", False), answered(["d"], "dismiss", False), answered(["e"], "disagree", False)]
    s = lt.score(rows)
    assert (s.planted_agree, s.planted, s.unplanted_agree, s.unplanted) == (1, 2, 1, 3)
    assert s.rate(s.planted_agree, s.planted) == "1/2 (50%)"
    assert s.rate(0, 0) == "n/a"


def test_pick_student_prefers_a_mix_of_planted_and_unplanted():
    subs = {"aaa": [finding(codes=["x"])] * 6, "bbb": [finding(codes=["x"]), finding(codes=["y"])] * 2}
    planted = {"aaa": {"x"}, "bbb": {"x"}}
    assert lt.pick_student(subs, planted) == "bbb"
    assert lt.pick_student(subs, planted, prefix="aa") == "aaa"
    with pytest.raises(LookupError):
        lt.pick_student(subs, planted, prefix="zz")


# -- cost and report -----------------------------------------------------------------------------------------

def test_cost_and_class_estimate():
    rows = [answered(["a"], "agree", True), answered(["b"], "agree", False)]
    cost = lt.cost_of(rows, (2.0, 10.0))
    assert cost.input_tokens == 2000 and cost.output_tokens == 200
    assert cost.usd == pytest.approx(0.006)
    assert cost.scaled(20).usd == pytest.approx(0.06)
    assert lt.cost_of(rows, None).usd is None


def test_report_labels_the_answers_as_simulated():
    rows = [answered(["a"], "agree", True, confidence=0.83)]
    text = lt.render_report(rows, course="2.00-control", assignment="a22", student="abcdef0123",
                            model="judge", price=(2.0, 10.0), class_findings=10, class_students=3, posted=False)
    for part in ("Simulated", "judge", "abcdef01", "| a | a full essay | 0.83 | agree | r | yes |",
                 "1/1 (100%)", "Nothing was posted", "$"):
        assert part in text


# -- posting -------------------------------------------------------------------------------------------------

def test_posting_logs_in_then_posts_only_unanswered_findings():
    calls = []

    def send(url, body, token):
        calls.append((url, body, token))
        return {"access_token": "tok"} if url.endswith("/auth/login") else {}

    rows = [answered(["a"], "disagree", False), answered(["b"], "agree", True)]
    rows[1].finding.responded = True
    posted, skipped = lt.post_answers(rows, "http://127.0.0.1:8002", "llm-teacher@sass.test", "pw", send=send)
    assert (posted, skipped) == (1, 1)
    assert calls[1] == ("http://127.0.0.1:8002/findings/f1/responses",
                        {"stance": "disagree", "reason": "[LLM teacher] r"}, "tok")


def test_posting_refuses_a_remote_host():
    with pytest.raises(ValueError, match="local"):
        lt.post_answers([], "http://example.com", "e", "p", send=lambda *a: {})
