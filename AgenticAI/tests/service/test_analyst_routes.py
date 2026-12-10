import json
from contextlib import contextmanager
from datetime import timedelta

import pytest
from analyst.conftest import T0, FakeLMS
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from agentic.analyst import lifecycle
from agentic.analyst.config import load_analyst_config
from agentic.analyst.data import MemoryClassData
from agentic.analyst.report import MemoryReportStore
from agentic.config import Settings
from agentic.llm.agent_model import ScriptedAgentModel
from agentic.llm.fake import FakeChatModel
from agentic.service.app import create_app
from agentic.summaries.overview import load_summary_config
from agentic.summaries.safety import Claim, SummaryDraft
from agentic.summaries.store import MemorySummaryStore

TOKEN = "tok"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _call(name, args, cid="call-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid}])


class Env:
    def __init__(self, script):
        s = Settings(fake_llm=True, agentic_api_token=TOKEN)
        data = MemoryClassData(teachers={"c1": "t1"}, enrolled_ids={"c1": ["s0", "s1"]})
        data.reviewed["c1"] = [("a1", T0)]
        data.flagged[("c1", "a1")] = ["s0"]
        chat = FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(claims=[Claim(text="ok", citations=[])])})
        self.deps = lifecycle.Deps(store=MemoryReportStore(), summaries=MemorySummaryStore(), data=data, chat=chat,
                                   cfg=load_analyst_config(s.config_dir, s.prompts_dir),
                                   summary_cfg=load_summary_config(s.config_dir), prompts_dir=s.prompts_dir)
        self.model = ScriptedAgentModel(script=script)
        self.now = T0

        @contextmanager
        def env(_classroom_id):
            yield self.deps, FakeLMS()

        self.app = create_app(s, analyst_env=env, analyst_model=lambda: self.model,
                              analyst_checkpointer=InMemorySaver(), analyst_clock=lambda: self.now)
        self.client = TestClient(self.app)

    def post(self, path, body, **kw):
        return self.client.post(path, json=body, headers=AUTH, **kw)

    def say(self, text):
        return events(self.post("/classrooms/c1/analyst/messages", {"teacher_id": "t1", "text": text}))


def events(resp) -> list[tuple[str, dict]]:
    assert resp.status_code == 200, resp.text
    out = []
    for block in resp.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_message_streams_text_and_done():
    env = Env([AIMessage(content="Hello teacher.")])
    ev = env.say("hi")
    assert ("text", {"delta": "Hello teacher."}) in ev and ev[-1] == ("done", {})


def test_message_marks_agent_reply_on_open_report():
    env = Env([AIMessage(content="Here is the class.")])
    r = lifecycle.on_analysis(env.deps, "c1", T0)
    env.say("hi")
    step = env.deps.store.get(r.id).steps[0]
    assert step.agent_replied and not step.teacher_replied


def test_write_tool_emits_confirm_then_confirmation_resumes():
    env = Env([_call("save_overviews", {"overviews": [{"student_id": "s0", "text": "New"}]}),
               AIMessage(content="Saved.")])
    lifecycle.on_analysis(env.deps, "c1", T0)
    ev = env.say("save s0")
    confirm = next(d for e, d in ev if e == "confirm")
    assert confirm["tool"] == "save_overviews" and confirm["args"]["overviews"][0]["text"] == "New"
    assert env.deps.summaries.latest_overview("s0", "c1") is None
    ev2 = events(env.post(f"/classrooms/c1/analyst/confirmations/{confirm['id']}",
                          {"teacher_id": "t1", "decision": "approve"}))
    assert ("text", {"delta": "Saved."}) in ev2
    assert env.deps.summaries.latest_overview("s0", "c1").body == "New"


def test_confirmation_edit_changes_args():
    env = Env([_call("save_overviews", {"overviews": [{"student_id": "s0", "text": "New"}]}),
               AIMessage(content="Saved.")])
    lifecycle.on_analysis(env.deps, "c1", T0)
    confirm = next(d for e, d in env.say("save s0") if e == "confirm")
    events(env.post(f"/classrooms/c1/analyst/confirmations/{confirm['id']}",
                    {"teacher_id": "t1", "decision": "edit",
                     "args": {"overviews": [{"student_id": "s0", "text": "Edited"}]}}))
    assert env.deps.summaries.latest_overview("s0", "c1").body == "Edited"


def test_double_confirm_gets_409_and_saves_once():
    env = Env([_call("save_overviews", {"overviews": [{"student_id": "s0", "text": "New"}]}),
               AIMessage(content="Saved.")])
    lifecycle.on_analysis(env.deps, "c1", T0)
    confirm = next(d for e, d in env.say("save s0") if e == "confirm")
    path = f"/classrooms/c1/analyst/confirmations/{confirm['id']}"
    assert env.post(path, {"teacher_id": "t1", "decision": "approve"}).status_code == 200
    assert env.post(path, {"teacher_id": "t1", "decision": "approve"}).status_code == 409
    assert len(env.deps.summaries.overviews) == 1


def test_unknown_confirmation_409():
    env = Env([AIMessage(content="hi")])
    r = env.post("/classrooms/c1/analyst/confirmations/nope", {"teacher_id": "t1", "decision": "approve"})
    assert r.status_code == 409


def test_concurrent_message_gets_409():
    env = Env([AIMessage(content="hi")])
    lock = env.app.state.analyst_locks.get("t1:c1")
    assert lock.acquire(blocking=False)
    try:
        r = env.post("/classrooms/c1/analyst/messages", {"teacher_id": "t1", "text": "hi"})
        assert r.status_code == 409 and r.json()["error"]["code"] == "busy"
    finally:
        lock.release()
    assert env.post("/classrooms/c1/analyst/messages", {"teacher_id": "t1", "text": "hi"}).status_code == 200


def test_thread_get_closes_stale_report():
    env = Env([AIMessage(content="hi")])
    r = lifecycle.on_analysis(env.deps, "c1", T0)
    env.now = T0 + timedelta(days=8)
    got = env.client.get("/classrooms/c1/analyst/thread", params={"teacher_id": "t1"}, headers=AUTH).json()
    assert got["report"] is None and got["pending_confirmation"] is None
    assert env.deps.store.get(r.id).status == "incomplete"


def test_thread_get_returns_messages_report_and_pending():
    env = Env([_call("close_report", {})])
    r = lifecycle.on_analysis(env.deps, "c1", T0)
    env.say("close it")
    got = env.client.get("/classrooms/c1/analyst/thread", params={"teacher_id": "t1"}, headers=AUTH).json()
    assert got["messages"][0] == {"role": "teacher", "text": "close it"}
    assert got["report"]["id"] == str(r.id) and got["report"]["steps"][0]["id"] == "overview"
    assert got["pending_confirmation"]["tool"] == "close_report"


def test_thread_get_shows_the_open_reports_own_conversation():
    env = Env([AIMessage(content="Ask me anything."), AIMessage(content="Here is a1.")])
    env.say("before any report")
    lifecycle.on_analysis(env.deps, "c1", T0)
    env.say("what's in the report?")
    got = env.client.get("/classrooms/c1/analyst/thread", params={"teacher_id": "t1"}, headers=AUTH).json()
    assert [m["text"] for m in got["messages"]] == ["what's in the report?", "Here is a1."]


@pytest.mark.parametrize("method,path,body", [
    ("post", "/classrooms/c1/analyst/messages", {"teacher_id": "t2", "text": "hi"}),
    ("post", "/classrooms/c1/analyst/reports", {"teacher_id": "t2", "assignment_id": "a1"}),
    ("get", "/classrooms/c1/analyst/thread?teacher_id=t2", None)])
def test_wrong_teacher_403(method, path, body):
    env = Env([AIMessage(content="hi")])
    r = env.client.request(method.upper(), path, json=body, headers=AUTH)
    assert r.status_code == 403


def test_unknown_classroom_404():
    env = Env([AIMessage(content="hi")])
    assert env.post("/classrooms/zz/analyst/messages", {"teacher_id": "t1", "text": "hi"}).status_code == 404


def test_missing_token_401():
    env = Env([AIMessage(content="hi")])
    assert env.client.post("/classrooms/c1/analyst/messages", json={"teacher_id": "t1", "text": "hi"}).status_code == 401


def test_start_report_201_then_409():
    env = Env([AIMessage(content="hi")])
    r = env.post("/classrooms/c1/analyst/reports", {"teacher_id": "t1", "assignment_id": "a1"})
    assert r.status_code == 201 and env.deps.store.get_open("c1").id.hex == r.json()["report_id"].replace("-", "")
    assert env.post("/classrooms/c1/analyst/reports", {"teacher_id": "t1", "assignment_id": "a1"}).status_code == 409


def test_text_on_both_sides_of_a_tool_call_streams_as_two_paragraphs():
    # A teacher test: "Let me look." and the answer after the tool call ran together in one line.
    first = AIMessage(content="Let me look.", tool_calls=[{"name": "get_report_status", "args": {}, "id": "c1"}])
    env = Env([first, AIMessage(content="Here it is.")])
    text = "".join(d["delta"] for e, d in env.say("status?") if e == "text")
    assert text == "Let me look.\n\nHere it is."


def test_thread_after_a_close_shows_the_closed_reports_conversation():
    # After the close the chat moved to an empty thread, and the analyst denied what it had just said.
    env = Env([AIMessage(content="Correct the notes first?"), AIMessage(content="The notes on s0.")])
    r = lifecycle.on_analysis(env.deps, "c1", T0)
    env.say("about a1")
    lifecycle.close_incomplete(env.deps, r.id, T0)
    env.say("what notes?")
    got = env.client.get("/classrooms/c1/analyst/thread", params={"teacher_id": "t1"}, headers=AUTH).json()
    assert [m["text"] for m in got["messages"]] == [
        "about a1", "Correct the notes first?", "what notes?", "The notes on s0."]
    assert got["report"] is None  # no report is open
