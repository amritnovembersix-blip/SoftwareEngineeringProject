"""Review supervisor, Task 5: the planner, critic and arbiter in the v2 graph (fakes only)."""
import json
import re
from pathlib import Path

import pytest
from fakes import essay_row, label_row, write_essays, write_labels

from agentic import wiring
from agentic.__main__ import main
from agentic.config import Settings
from agentic.review.v2.options import ReviewOptions
from agentic.review.v2.run import review_one
from agentic.review.v2.supervisor import (
    ArbiterOut, CriticCall, CriticOut, PlanChoice, Planner, PlannerOut,
)

PARAS = ["Secret essay sentence alpha.", "Secret essay sentence beta.", "Secret essay sentence gamma."]
USER = "a" * 64
SKIPPABLE = ["3-writing", "4-writing", "5-writing", "3-reading", "4-reading", "5-reading"]


@pytest.fixture(autouse=True)
def _fresh_planner_cache():
    Planner.clear_cache()
    yield
    Planner.clear_cache()


def _chat(monkeypatch, extra=None):
    c = wiring.demo_fake_chat(extra)
    monkeypatch.setattr(wiring, "build_chat", lambda _s: c)
    return c


def _settings(tmp_path, profile="supervised"):
    write_labels(tmp_path, "1.01", [label_row(grade=9)])
    write_essays(tmp_path, "1.01", [essay_row(paragraphs=PARAS, course_id="classroom_1.01",
                                              assignment_id="asg-classroom_1.01-essay1")])
    return Settings(fake_llm=True, data_dir=tmp_path, classroom="1.01", review_pipeline="v2", bands_profile=profile)


def _review(s, **options):
    return review_one(s, "classroom_1.01", "asg-classroom_1.01-essay1", USER, ReviewOptions(**options))


def _pairs(res):
    return [(v.standard_code, v.verdict) for v in res.verdicts]


def test_switches_off_gives_the_same_verdicts_as_graded(tmp_path, monkeypatch):
    _chat(monkeypatch)
    graded = _review(_settings(tmp_path), profile="graded")
    off = _review(_settings(tmp_path), profile="supervised", planner=False, critic=False, arbiter=False)
    assert sorted(_pairs(graded)) == sorted(_pairs(off))
    assert "supervisor" not in off.trace and "stages" not in off.trace


def test_skipped_reviewer_standards_are_not_evident_and_never_sent(tmp_path, monkeypatch):
    skip = PlannerOut(choices=[PlanChoice(reviewer=r, action="skip", reason="Not exercised.") for r in SKIPPABLE])
    chat = _chat(monkeypatch, {PlannerOut: lambda _s, _u: skip})
    res = _review(_settings(tmp_path), critic=False, arbiter=False)
    planner = [v for v in res.verdicts if v.reviewer == "planner"]
    assert planner and all(v.verdict == "not_evident" for v in planner)
    assert {v.standard_code.split(".")[1] for v in planner} <= {"W", "R"}
    assert not {r for r in res.usage} & set(SKIPPABLE)
    assert res.trace["supervisor"]["planner"]["skipped"] == {r: "Not exercised." for r in SKIPPABLE}
    assert {s.code for s in res.standards} >= {v.standard_code for v in planner}
    assert sum(1 for c in chat.calls if c[0] is PlannerOut) == 1


def test_critic_then_arbiter_and_stages_in_trace(tmp_path, monkeypatch):
    def drop_first(_s, user):
        code = user.split("\n- ", 1)[1].split(" |", 1)[0]
        return CriticOut(calls=[CriticCall(standard=code, action="drop", outcome="not_shown", reason="Not shown.")])
    chat = _chat(monkeypatch, {CriticOut: drop_first})
    res = _review(_settings(tmp_path))
    order = [c[0] for c in chat.calls if c[0] in (CriticOut, ArbiterOut)]
    assert order[0] is CriticOut and ArbiterOut in order
    assert list(res.trace["stages"]) == ["reviewers", "critic", "arbiter"]
    dropped = res.trace["supervisor"]["changes"][0]["standard"]
    assert dropped in res.trace["stages"]["reviewers"] and dropped not in res.trace["stages"]["critic"]


def test_usage_models_prompt_versions_record_the_steps(tmp_path, monkeypatch):
    _chat(monkeypatch)
    res = _review(_settings(tmp_path))
    assert {"planner", "critic", "arbiter"} <= set(res.usage) and {"planner", "critic", "arbiter"} <= set(res.models)
    assert res.prompt_versions["critic"] == "critic.v1" and res.prompt_versions["arbiter"] == "arbiter.v2"
    assert res.llm_calls >= 3 + len([k for k in res.usage if k not in ("planner", "critic", "arbiter")])


def test_trace_holds_no_segment_text(tmp_path, monkeypatch):
    _chat(monkeypatch)
    res = _review(_settings(tmp_path))
    text = json.dumps(res.trace["supervisor"]) + json.dumps(res.trace["stages"])
    assert not any(p[:20] in text for p in PARAS)


SLICE = Path(__file__).parents[4] / "agentic_lab" / "data" / "synthetic" / "courses" / "2.00-control" / "submissions"


@pytest.mark.skipif(not SLICE.exists(), reason="the 2.00 slice data is not generated yet")
def test_review_cli_accepts_the_step_switches(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_LLM", "1")
    monkeypatch.setenv("DATA_DIR", str(SLICE.parents[2]))
    first = next((SLICE / "ela9v2-a02.jsonl").open(encoding="utf-8"))
    prefix = re.search(r'"student_hash": "([0-9a-f]{8})', first).group(1)
    out = tmp_path / "out.json"
    assert main(["review", "--course", "2.00-control", "--assignment", "ela9v2-a02", "--student", prefix,
                 "--profile", "supervised", "--no-critic", "--no-arbiter", "--json", str(out)]) == 0
    trace = json.loads(out.read_text(encoding="utf-8"))["trace"]
    assert list(trace["stages"]) == ["reviewers"]


@pytest.mark.skipif(not SLICE.exists(), reason="the 2.00 slice data is not generated yet")
def test_multiple_choice_is_untouched(tmp_path, monkeypatch):
    chat = _chat(monkeypatch)
    monkeypatch.setenv("FAKE_LLM", "1")
    monkeypatch.setenv("DATA_DIR", str(SLICE.parents[2]))
    first = next((SLICE / "ela9v2-a01.jsonl").open(encoding="utf-8"))
    prefix = re.search(r'"student_hash": "([0-9a-f]{8})', first).group(1)
    out = tmp_path / "out.json"
    assert main(["review", "--course", "2.00-control", "--assignment", "ela9v2-a01", "--student", prefix,
                 "--profile", "supervised", "--json", str(out)]) == 0
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["submission_type"] == "multiple_choice" and "supervisor" not in res["trace"]
    assert not [c for c in chat.calls if c[0] in (PlannerOut, CriticOut, ArbiterOut)]


def test_a_failed_planner_is_flagged_invalid_in_the_trace(tmp_path, monkeypatch):
    def boom(_s, _u):
        raise RuntimeError("x")
    _chat(monkeypatch, {PlannerOut: boom})
    res = _review(_settings(tmp_path), critic=False, arbiter=False)
    assert res.trace["supervisor"]["invalid"] == ["planner"]
    assert res.trace["supervisor"]["planner"]["skipped"] == {}


def _paragraph_review(tmp_path, monkeypatch, exclude):
    """A supervised review of the fixture essay as a paragraph, with `exclude` as its paragraph exclusions."""
    import shutil
    from agentic.config import PACKAGE_ROOT
    cfg = tmp_path / "config"
    shutil.copytree(PACKAGE_ROOT / "config", cfg)
    bands = (cfg / "bands.toml").read_text(encoding="utf-8")
    line = "exclude_by_type = { paragraph = [" + ", ".join(f'"{k}"' for k in exclude) + "] }"
    # supervised's exclusions (Task 2): one paragraph = [...] and one short_answer = [...], each over several lines
    bands, n = re.subn(r"^exclude_by_type\.paragraph = \[[^\]]*\]\n", line + "\n", bands, count=1, flags=re.M)
    bands, m = re.subn(r"^exclude_by_type\.short_answer = \[[^\]]*\]\n", "", bands, count=1, flags=re.M)
    assert n == m == 1
    (cfg / "bands.toml").write_text(bands, encoding="utf-8")
    real = wiring.build_lms

    class _AsParagraph:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def get_assignment(self, course_id, assignment_id):
            return self._inner.get_assignment(course_id, assignment_id).model_copy(
                update={"submission_type": "paragraph"})

    monkeypatch.setattr(wiring, "build_lms", lambda s, v=None: _AsParagraph(real(s, v)))
    chat = _chat(monkeypatch)
    s = _settings(tmp_path).model_copy(update={"config_dir": cfg})
    return _review(s, critic=False, arbiter=False), chat


def test_excluded_standards_are_not_evident_by_scope_and_never_sent(tmp_path, monkeypatch):
    from agentic.review.v2.scope import excluded
    res, chat = _paragraph_review(tmp_path, monkeypatch, ["6+:W.3.A", "3-5:W.1.C"])
    scope = [v for v in res.verdicts if v.reviewer == "scope"]
    assert scope and all(v.verdict == "not_evident" for v in scope)
    assert all(excluded(v.standard_code, ["6+:W.3.A", "3-5:W.1.C"]) for v in scope)
    sent = " ".join(u for _, _, u in chat.calls)
    assert not any(f"- {v.standard_code} " in sent for v in scope)
    assert {s.code for s in res.standards} >= {v.standard_code for v in scope}


def test_reviewer_with_every_standard_excluded_does_not_run(tmp_path, monkeypatch):
    res, _ = _paragraph_review(tmp_path, monkeypatch, ["6+:W.1.A", "6+:W.2.A", "6+:W.3.A"])
    assert "6+-writing" not in res.usage
    assert any(v.reviewer == "scope" for v in res.verdicts)


def test_graph_passes_cross_grade_to_the_arbiter(tmp_path, monkeypatch):
    import shutil
    from agentic.config import PACKAGE_ROOT
    from agentic.review.v2 import graph, supervisor
    cfg = tmp_path / "config"
    shutil.copytree(PACKAGE_ROOT / "config", cfg)
    bands = re.sub(r"^arbiter_cross_grade = .*\n", "", (cfg / "bands.toml").read_text(encoding="utf-8"), flags=re.M)
    bands, n = re.subn(r"^\[profiles\.supervised\.supervisor\]\n", "[profiles.supervised.supervisor]\n"
                       "arbiter_cross_grade = true\n", bands, count=1, flags=re.M)
    assert n == 1
    (cfg / "bands.toml").write_text(bands, encoding="utf-8")
    seen = []

    class _Recording(supervisor.Arbiter):
        def __init__(self, *args, **kwargs):
            seen.append(kwargs.get("cross_grade"))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(graph, "Arbiter", _Recording)
    _chat(monkeypatch)
    _review(_settings(tmp_path).model_copy(update={"config_dir": cfg}))
    assert seen and all(x is True for x in seen)
