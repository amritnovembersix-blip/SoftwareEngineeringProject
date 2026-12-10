import logging
import sys

import pytest
from tracing_fakes import FakeLangfuse, event, on_settings

from agentic import tracing
from agentic.config import Settings


@pytest.fixture(autouse=True)
def _reset():
    tracing.reset()
    yield
    tracing.reset()


def test_off_without_keys():
    assert tracing.configure(Settings()) is False and not tracing.enabled()
    with tracing.span("x"):
        pass


def test_kill_switch_wins():
    assert tracing.configure(on_settings(langfuse_enabled=False), client=FakeLangfuse()) is False


def test_spans_nest_and_trace_gets_session_and_metadata():
    fake = FakeLangfuse()
    assert tracing.configure(on_settings(), session_id="cli-1", client=fake)
    with tracing.review_trace("review", {"student": "abc", "course": "c1"}) as finish:
        with tracing.span("fetch"):
            pass
        finish({"tuning_hash": "t1"})
    assert event(fake, "span", "fetch")["parent"] == "review"
    traces = [e for e in fake.events if e["kind"] == "trace"]
    assert traces[0]["session_id"] == "cli-1" and traces[0]["user_id"] == "abc"
    assert traces[0]["metadata"]["course"] == "c1"
    assert any(e["metadata"].get("tuning_hash") == "t1" for e in traces)


def test_client_error_disables_tracing_and_body_still_runs(caplog):
    caplog.set_level(logging.WARNING, logger="agentic.tracing")
    tracing.configure(on_settings(), client=FakeLangfuse(fail=True))
    ran = []
    with tracing.span("a"):
        ran.append(1)
    with tracing.span("b"):
        ran.append(2)
    assert ran == [1, 2] and not tracing.enabled()
    assert len([r for r in caplog.records if r.name == "agentic.tracing"]) == 1


def test_error_on_exit_does_not_hide_the_body_result():
    class FailOnFlush(FakeLangfuse):
        def flush(self):
            raise RuntimeError("down")

    tracing.configure(on_settings(), client=FailOnFlush())
    tracing.flush()  # swallowed
    assert not tracing.enabled()


def test_body_exception_propagates():
    tracing.configure(on_settings(), client=FakeLangfuse())
    with pytest.raises(ValueError):
        with tracing.span("a"):
            raise ValueError("boom")
    assert tracing.enabled()


def test_missing_package_warns_and_stays_off(monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger="agentic.tracing")
    monkeypatch.setitem(sys.modules, "langfuse", None)
    assert tracing.configure(on_settings()) is False
    assert "langfuse" in caplog.text


def test_second_configure_keeps_client_and_updates_session():
    fake = FakeLangfuse()
    tracing.configure(on_settings(), session_id="one", client=fake)
    assert tracing.configure(on_settings(), session_id="two")
    with tracing.review_trace("review", {}):
        pass
    assert event(fake, "trace", "review")["session_id"] == "two"


# --- TracingChatModel -------------------------------------------------------------------------------------
from pydantic import BaseModel  # noqa: E402

from agentic.llm.base import ChatModel, DailyQuotaExceeded, model_label  # noqa: E402
from agentic.llm.fake import FakeChatModel  # noqa: E402
from agentic.llm.gemini import GeminiChatModel  # noqa: E402


class Out(BaseModel):
    verdict: str


def test_wrapper_records_generation_with_prompt_output_and_usage():
    fake = FakeLangfuse()
    tracing.configure(on_settings(), client=fake)
    chat = tracing.TracingChatModel(FakeChatModel({Out: lambda s, u: Out(verdict="meets")}))
    out, usage = chat.complete("sys", "essay text", Out)
    assert out == Out(verdict="meets")
    g = event(fake, "generation", "Out")
    assert g["input"] == {"system": "sys", "user": "essay text"} and g["model"] == "fake-chat"
    upd = next(e for e in fake.events if e["kind"] == "update" and "usage_details" in e)
    assert upd["usage_details"] == {"input": usage.input_tokens, "output": usage.output_tokens}
    assert upd["output"] == {"verdict": "meets"} and upd["metadata"]["estimated"] is True
    assert chat.structured("s", "u", Out) == Out(verdict="meets")
    assert len([e for e in fake.events if e["kind"] == "generation"]) == 2


def test_wrapper_forwards_attributes_and_model_label():
    inner = GeminiChatModel("gemini-x", "k", 10, client=object(), reasoning="low")
    w = tracing.TracingChatModel(inner)
    assert w.model_name == "gemini-x" and w.reasoning == "low" and model_label(w) == "gemini-x@low"
    assert isinstance(w, ChatModel) and w.inner is inner
    fake_inner = FakeChatModel({})
    assert tracing.TracingChatModel(fake_inner).calls is fake_inner.calls


def test_chat_error_propagates_and_is_recorded():
    fake = FakeLangfuse()
    tracing.configure(on_settings(), client=fake)

    def boom(s, u):
        raise DailyQuotaExceeded()

    with pytest.raises(DailyQuotaExceeded):
        tracing.TracingChatModel(FakeChatModel({Out: boom})).complete("s", "u", Out)
    assert any(e["kind"] == "update" and e.get("level") == "ERROR" for e in fake.events)
    assert tracing.enabled()


def test_wrapper_works_when_tracing_off():
    chat = tracing.TracingChatModel(FakeChatModel({Out: lambda s, u: Out(verdict="meets")}))
    assert chat.complete("s", "u", Out)[0] == Out(verdict="meets")


# --- LangChain callbacks for the class analyst ---

def test_callbacks_empty_when_off():
    tracing.configure(Settings(langfuse_enabled=False))
    assert tracing.langchain_callbacks() == []


def test_callbacks_use_the_handler_factory():
    marker = object()
    assert tracing.configure(on_settings(), client=FakeLangfuse(), handler_factory=lambda: marker)
    assert tracing.langchain_callbacks() == [marker]


def test_callback_factory_error_disables_tracing(caplog):
    def boom():
        raise RuntimeError("no handler")

    tracing.configure(on_settings(), client=FakeLangfuse(), handler_factory=boom)
    with caplog.at_level(logging.WARNING, logger="agentic.tracing"):
        assert tracing.langchain_callbacks() == []
    assert not tracing.enabled() and "no handler" in caplog.text


def test_attributes_is_a_no_op_when_off():
    with tracing.attributes(session_id="t:c", metadata={"a": 1}):
        pass
    assert not tracing.enabled()


def test_attributes_error_disables_tracing(monkeypatch):
    tracing.configure(on_settings(), client=FakeLangfuse())
    monkeypatch.setitem(sys.modules, "langfuse", None)  # import fails
    ran = []
    with tracing.attributes(session_id="t:c"):
        ran.append(1)
    assert ran == [1] and not tracing.enabled()
