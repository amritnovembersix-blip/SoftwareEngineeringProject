import os

import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from tracing_fakes import FakeLangfuse, on_settings

from agentic import tracing
from agentic.analyst import agent, lifecycle
from agentic.llm.agent_model import ScriptedAgentModel

from .conftest import T0


@pytest.fixture(autouse=True)
def _reset_tracing():
    tracing.reset()
    yield
    tracing.reset()


def _call(name, args, cid="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid}])


def _run(ctx, model, text="hi", saver=None):
    graph = agent.build_analyst(ctx, model, saver or InMemorySaver())
    report = agent.thread_report(ctx.deps.store, ctx.classroom_id)
    cfg = agent.run_config(ctx.teacher_id, ctx.classroom_id, report)
    out = graph.invoke({"messages": [HumanMessage(text)]}, cfg)
    return graph, cfg, out


def _system(model, call=0) -> str:
    first = model.seen[call][0]
    assert isinstance(first, SystemMessage)
    return first.text


def test_thread_id():
    assert agent.thread_id("t1", "c1") == "t1:c1"
    assert agent.thread_id("t1", "c1", "r9") == "t1:c1:report:r9"


def test_each_report_starts_its_own_conversation(ctx):
    # One class-long conversation grew past 600K tokens over ten reports; each report now starts fresh, and the
    # analyst reads earlier reports through its tools. The Langfuse session stays the class's.
    saver = InMemorySaver()
    r = lifecycle.on_analysis(ctx.deps, "c1", T0)
    cfg = agent.run_config(ctx.teacher_id, ctx.classroom_id, r)
    assert cfg["configurable"]["thread_id"] == f"t1:c1:report:{r.id}"
    assert cfg["metadata"]["langfuse_session_id"] == "t1:c1"
    model = ScriptedAgentModel(script=[AIMessage(content="a1 picture."), AIMessage(content="Next report.")])
    _run(ctx, model, "about a1", saver)
    lifecycle.close_incomplete(ctx.deps, r.id, T0)
    lifecycle.start_report(ctx.deps, "c1", "a1", T0)
    _run(ctx, model, "anything new?", saver)
    assert [m.text for m in model.seen[1] if isinstance(m, HumanMessage)] == ["anything new?"]


def test_after_a_report_closes_the_chat_keeps_its_conversation(ctx):
    # After a close the chat moved to the class thread, so the analyst denied what it had said minutes before
    # ("I didn't say that") and found no notes. Until the next report opens, the closed report's thread goes on.
    saver = InMemorySaver()
    r = lifecycle.on_analysis(ctx.deps, "c1", T0)
    model = ScriptedAgentModel(script=[AIMessage(content="Correct the notes first?"), AIMessage(content="Yes.")])
    _run(ctx, model, "about a1", saver)
    lifecycle.close_incomplete(ctx.deps, r.id, T0)
    _run(ctx, model, "what notes?", saver)
    assert [m.text for m in model.seen[1] if isinstance(m, HumanMessage)] == ["about a1", "what notes?"]
    text = _system(model, 1)
    assert "No open report" in text and str(r.id) in text  # it knows the report closed and how to read it


def test_system_prompt_reads_earlier_reports_and_never_waits_on_offline_work(ctx):
    # A ten-report sim ended two reports in loops of "I'll keep it open until you check SASS".
    text = ctx.deps.cfg.system_prompt
    assert "is its own conversation" in text and "list_past_reports and get_report" in text
    assert "Never hold a step or the report for something the teacher will do outside this chat" in text


def test_an_offline_check_gets_an_offer_to_close_not_a_wait(ctx):
    # In five of nine sim reports the teacher said "I'll check it in SASS myself" and the analyst held the report.
    # The decision can come later: finding responses and comments work with no report open.
    text = " ".join(ctx.deps.cfg.system_prompt.split())
    assert "offer to close the report now" in text
    assert "record_finding_response and save_teacher_comment work with no report open" in text


def test_system_prompt_stands_by_an_approved_write(ctx):
    # In a module sim the analyst told a teacher who disputed an approved save "I wrote it without your decision".
    text = " ".join(ctx.deps.cfg.system_prompt.split())  # the prompt file wraps lines
    assert "never claim you wrote without approval" in text and "approved on its card" in text


def test_report_turn_injects_remaining_steps(ctx):
    lifecycle.on_analysis(ctx.deps, "c1", T0)
    model = ScriptedAgentModel(script=[AIMessage(content="Here is the class picture.")])
    _run(ctx, model)
    text = _system(model)
    assert "[current] Class overview" in text and "students still to cover: s0" in text
    assert "class analyst" in text  # the configured system prompt is kept
    assert "Assignment: a1" in text  # else the model guesses an id and reads an empty class picture


def test_free_chat_without_report(ctx):
    model = ScriptedAgentModel(script=[AIMessage(content="Ask me anything.")])
    _, _, out = _run(ctx, model)
    assert "No open report: answer questions." in _system(model)
    assert out["messages"][-1].content == "Ask me anything."


def test_write_tool_interrupts(ctx):
    r = lifecycle.on_analysis(ctx.deps, "c1", T0)
    model = ScriptedAgentModel(script=[_call("save_overviews", {"overviews": [{"student_id": "s0", "text": "New"}]})])
    graph, cfg, out = _run(ctx, model, "save it")
    assert len(out["__interrupt__"]) == 1
    assert ctx.deps.summaries.latest_overview("s0", "c1") is None
    assert r.id == ctx.deps.store.get_open("c1").id


def test_resume_approve_saves(ctx):
    lifecycle.on_analysis(ctx.deps, "c1", T0)
    model = ScriptedAgentModel(script=[_call("save_overviews", {"overviews": [{"student_id": "s0", "text": "New"}]}),
                                       AIMessage(content="Saved.")])
    graph, cfg, _ = _run(ctx, model, "save it")
    graph.invoke(Command(resume={"decisions": [{"type": "approve"}]}), cfg)
    ov = ctx.deps.summaries.latest_overview("s0", "c1")
    assert (ov.body, ov.source) == ("New", "teacher_reviewed")


def test_resume_reject_saves_nothing(ctx):
    lifecycle.on_analysis(ctx.deps, "c1", T0)
    model = ScriptedAgentModel(script=[_call("save_overviews", {"overviews": [{"student_id": "s0", "text": "New"}]}),
                                       AIMessage(content="Not saved.")])
    graph, cfg, _ = _run(ctx, model, "save it")
    graph.invoke(Command(resume={"decisions": [{"type": "reject", "message": "not yet"}]}), cfg)
    assert ctx.deps.summaries.latest_overview("s0", "c1") is None


def test_read_tool_runs_without_interrupt(ctx):
    lifecycle.on_analysis(ctx.deps, "c1", T0)
    model = ScriptedAgentModel(script=[_call("get_report_status", {}), AIMessage(content="On the overview step.")])
    _, _, out = _run(ctx, model)
    assert "__interrupt__" not in out and out["messages"][-1].content == "On the overview step."


class Recorder(BaseCallbackHandler):
    def __init__(self):
        self.events = []

    def on_chat_model_start(self, serialized, messages, **kw):
        self.events.append("model")

    def on_tool_start(self, serialized, input_str, **kw):
        self.events.append("tool")


def test_callbacks_receive_model_and_tool_events(ctx):
    rec = Recorder()
    tracing.configure(on_settings(), client=FakeLangfuse(), handler_factory=lambda: rec)
    lifecycle.on_analysis(ctx.deps, "c1", T0)
    report = ctx.deps.store.get_open("c1")
    cfg = agent.run_config(ctx.teacher_id, ctx.classroom_id, report)
    assert cfg["callbacks"] == [rec]
    assert cfg["metadata"]["langfuse_session_id"] == "t1:c1" and cfg["metadata"]["report_id"] == str(report.id)
    model = ScriptedAgentModel(script=[_call("get_report_status", {}), AIMessage(content="ok")])
    graph = agent.build_analyst(ctx, model, InMemorySaver())
    graph.invoke({"messages": [HumanMessage("hi")]}, cfg)
    assert "model" in rec.events and "tool" in rec.events


@pytest.mark.live
def test_langfuse_trace_appears(ctx):
    """Against the local Langfuse in .env: one scripted turn, flush, then the session has a trace."""
    import time
    import uuid

    import httpx

    from agentic.config import Settings

    s = Settings.load()
    if not tracing.configure(s):
        pytest.fail("tracing is off: set LANGFUSE_* in .env and install agentic[trace]")
    teacher = f"live-{uuid.uuid4().hex[:8]}"
    ctx.teacher_id = teacher
    cfg = agent.run_config(teacher, ctx.classroom_id, None)
    model = ScriptedAgentModel(script=[AIMessage(content="hello")])
    with agent.trace_scope(cfg):
        agent.build_analyst(ctx, model, InMemorySaver()).invoke({"messages": [HumanMessage("hi")]}, cfg)
    tracing.flush()
    session = agent.thread_id(teacher, ctx.classroom_id)
    for _ in range(30):
        got = httpx.get(f"{s.langfuse_host}/api/public/v2/observations", params={"sessionId": session, "limit": 5},
                        auth=(s.langfuse_public_key, s.langfuse_secret_key), timeout=10).json()
        if got.get("data"):
            return
        time.sleep(1)
    pytest.fail(f"no trace for session {session} ({os.environ.get('LANGFUSE_HOST', s.langfuse_host)})")


def _flat(text: str) -> str:
    return " ".join(text.split())  # the prompt files wrap lines


def test_system_prompt_looks_up_ids_and_standards_itself(ctx):
    # A teacher test: "if you give me the previous assignment's ID", and 4.L.1.A.c explained from Common Core.
    text = _flat(ctx.deps.cfg.system_prompt)
    assert "never ask the teacher for an id" in text and "list_assignments" in text
    assert "describe_standards" in text and "never from memory" in text
    assert "get_class_findings" in text


def test_system_prompt_is_honest_about_segments_and_cut_off_excerpts(ctx):
    # It called a cut-off excerpt "clean", and pointed at a sentence when findings only name a segment.
    text = _flat(ctx.deps.cfg.system_prompt)
    assert "never to one sentence in it" in text
    assert "never call it clean" in text


def _step_prompt(ctx, step_id):
    return _flat(next(s.prompt_text for s in ctx.deps.cfg.steps if s.id == step_id))


def test_student_review_asks_plainly_and_stays_on_the_student(ctx):
    # "Do you want to discuss 19b1d6b3 with these notes, or skip them?" "yes lets discuss" -> it moved on.
    text = _step_prompt(ctx, "student_review")
    assert "never ask whether to discuss or skip" in text
    assert "Stay on that student" in text


def test_failed_saves_are_reported_before_close(ctx):
    # Every instruction save skipped ("no summary yet"), and the analyst asked to close without saying so.
    assert "no_summary_yet" in _step_prompt(ctx, "student_instructions")
    assert "skipped or failed" in _step_prompt(ctx, "close_out")


def test_system_prompt_formats_replies_with_headings_and_nested_lists(ctx):
    # A teacher test: "Class overview: ..." came as a plain line, and the growth areas under "Most shared growth
    # areas:" came out as bullets beside it instead of under it.
    text = _flat(ctx.deps.cfg.system_prompt)
    assert "### " in text and "#### " in text
    assert "indented two spaces" in text
    assert "never a bullet" in text


def test_overview_reports_unusual_items_only_when_there_are_some(ctx):
    # A teacher test asked why there was a bullet for "no suspected injection flags".
    text = _step_prompt(ctx, "overview")
    assert "only when there is one" in text
    assert "leave out" in text.lower()
