"""Langfuse tracing through both review graphs, with a fake Langfuse client (no network)."""
import pytest
from fakes import essay_row, label_row, write_essays, write_labels
from tracing_fakes import FakeLangfuse, on_settings

from agentic import tracing, wiring
from agentic.config import Settings
from agentic.models import SubmissionRef

PARAS = ["Secret essay sentence alpha.", "Secret essay sentence beta.", "Secret essay sentence gamma."]
REF = SubmissionRef(course_id="classroom_1.01", assignment_id="asg-classroom_1.01-essay1",
                    user_id="a" * 64, submission_id="sub-1", attempt=1)
V2_NODES = {"fetch", "mc", "segment", "plan", "merge", "critic", "arbiter", "root_cause", "aggregate", "verify",
            "summarize"}


def _settings(tmp_path, **kw) -> Settings:
    write_labels(tmp_path, "1.01", [label_row(grade=9)])
    write_essays(tmp_path, "1.01", [essay_row(paragraphs=PARAS, course_id=REF.course_id,
                                              assignment_id=REF.assignment_id)])
    return Settings(fake_llm=True, data_dir=tmp_path, classroom="1.01", **kw)


@pytest.fixture
def traced():
    fake = FakeLangfuse()
    tracing.reset()
    tracing.configure(on_settings(), session_id="t", client=fake)
    yield fake
    tracing.reset()


def _spans(fake):
    return [e for e in fake.events if e["kind"] == "span"]


def _trace_meta(fake) -> dict:
    return {k: v for e in fake.events if e["kind"] == "trace" for k, v in (e.get("metadata") or {}).items()}


def test_v2_one_review_trace_with_node_spans(tmp_path, traced):
    res = wiring.build_reviewer(_settings(tmp_path, review_pipeline="v2", bands_profile="full")).run(REF)
    spans = _spans(traced)
    assert spans[0]["name"] == "review" and spans[0]["parent"] is None
    assert len([s for s in spans if s["name"] == "review"]) == 1
    assert {"fetch", "segment", "plan"} <= {s["name"] for s in spans if s["parent"] == "review"}
    meta = _trace_meta(traced)
    assert meta["pipeline"] == "v2" and meta["profile"] == "full" and meta["student"] == REF.user_id
    assert meta["tuning_hash"] == res.tuning_hash and meta["settings_hash"] == res.settings_hash
    assert meta["prompt_versions"] == res.prompt_versions and meta["llm_calls"] == res.llm_calls


def test_band_generations_nest_under_their_band_span(tmp_path, traced):
    wiring.build_reviewer(_settings(tmp_path, review_pipeline="v2", bands_profile="full")).run(REF)
    gens = [e for e in traced.events if e["kind"] == "generation"]
    assert gens and all(g["parent"].startswith("band:") or g["parent"] in V2_NODES for g in gens)
    assert len({g["parent"] for g in gens if g["parent"].startswith("band:")}) == 5
    assert all(s["parent"] == "review" for s in _spans(traced) if s["name"].startswith("band:"))


def test_results_identical_with_tracing_on_and_off(tmp_path, traced):
    s = _settings(tmp_path, review_pipeline="v2", bands_profile="full")
    on = wiring.build_reviewer(s).run(REF)
    tracing.reset()
    off = wiring.build_reviewer(s).run(REF)
    assert on.verdicts == off.verdicts and on.findings == off.findings and on.models == off.models


def test_mvp_review_is_traced(tmp_path, traced):
    wiring.build_reviewer(_settings(tmp_path, review_pipeline="mvp")).run(REF)
    assert _spans(traced)[0]["name"] == "review"
    assert _trace_meta(traced)["pipeline"] == "mvp"
    assert any(e["kind"] == "generation" and e["parent"] != "review" for e in traced.events)
