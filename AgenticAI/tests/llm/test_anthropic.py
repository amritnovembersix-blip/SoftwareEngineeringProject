"""The Claude Adapter against a stub client (no network, no key)."""
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from agentic.llm.anthropic import AnthropicChatModel, is_retryable


class Out(BaseModel):
    a: int


class StatusErr(Exception):
    def __init__(self, status_code, headers=None):
        super().__init__("err")
        self.status_code = status_code
        self.response = SimpleNamespace(headers=headers or {})


def _usage(inp=10, out=7, thinking=3):
    return SimpleNamespace(input_tokens=inp, output_tokens=out, cache_read_input_tokens=0,
                           cache_creation_input_tokens=0,
                           output_tokens_details=SimpleNamespace(thinking_tokens=thinking))


def _response(parsed=None, text='{"a": 2}', stop="end_turn", usage=None):
    return SimpleNamespace(parsed_output=parsed, content=[SimpleNamespace(type="text", text=text)],
                           stop_reason=stop, stop_details=None, usage=usage or _usage())


class StubMessages:
    def __init__(self, responses):
        self.calls, self.responses = [], list(responses)

    def parse(self, **kw):
        self.calls.append(kw)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _chat(responses, **kw):
    m = StubMessages(responses)
    return AnthropicChatModel("claude-haiku-5-5", "k", rpm=1000, client=SimpleNamespace(messages=m), **kw), m


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("agentic.llm.ratelimit.time.sleep", lambda s: None)
    monkeypatch.setattr("agentic.llm.anthropic.time.sleep", lambda s: None)


def test_complete_sends_system_user_and_schema_and_returns_parsed_with_usage():
    chat, m = _chat([_response(parsed=Out(a=1))])
    out, usage = chat.complete("SYS", "USER", Out)
    assert out == Out(a=1)
    kw = m.calls[0]
    assert kw["model"] == "claude-haiku-5-5" and kw["system"] == "SYS" and kw["output_format"] is Out
    assert kw["messages"] == [{"role": "user", "content": "USER"}] and kw["max_tokens"] >= 16000
    assert (usage.input_tokens, usage.output_tokens, usage.thinking_tokens, usage.estimated) == (10, 7, 3, False)


def test_default_reasoning_sends_no_effort_and_a_level_sets_effort():
    chat, m = _chat([_response(parsed=Out(a=1))])
    chat.structured("S", "U", Out)
    assert "output_config" not in m.calls[0] and "thinking" not in m.calls[0]
    chat, m = _chat([_response(parsed=Out(a=1))], reasoning="high")
    chat.structured("S", "U", Out)
    assert m.calls[0]["output_config"] == {"effort": "high"}
    assert chat.reasoning == "high"


def test_unknown_reasoning_level_is_refused():
    with pytest.raises(ValueError):
        _chat([], reasoning="max")


def test_text_is_parsed_when_the_sdk_gives_no_parsed_output():
    chat, _ = _chat([_response(parsed=None, text='{"a": 2}')])
    assert chat.structured("S", "U", Out) == Out(a=2)


def test_cached_input_counts_as_input():
    u = _usage(inp=10)
    u.cache_read_input_tokens, u.cache_creation_input_tokens = 5, 2
    chat, _ = _chat([_response(parsed=Out(a=1), usage=u)])
    assert chat.complete("S", "U", Out)[1].input_tokens == 17


def test_refusal_and_truncation_raise_without_retrying():
    for stop in ("refusal", "max_tokens"):
        chat, m = _chat([_response(parsed=None, stop=stop, text="")])
        with pytest.raises(RuntimeError, match=stop):
            chat.structured("S", "U", Out)
        assert len(m.calls) == 1


def test_retries_429_and_5xx_not_400():
    chat, m = _chat([StatusErr(429), StatusErr(529), _response(parsed=Out(a=1))])
    assert chat.structured("S", "U", Out) == Out(a=1) and len(m.calls) == 3
    chat, m = _chat([StatusErr(400)])
    with pytest.raises(StatusErr):
        chat.structured("S", "U", Out)
    assert len(m.calls) == 1


def test_connection_errors_are_retryable():
    import anthropic
    assert is_retryable(anthropic.APIConnectionError(request=None))  # also covers APITimeoutError
    assert not is_retryable(ValueError("x"))


def test_build_chat_picks_the_anthropic_adapter():
    from agentic import wiring
    from agentic.config import Settings
    s = Settings(llm_provider="anthropic", llm_model="claude-haiku-5-5", llm_api_key="k", llm_reasoning="low")
    chat = wiring.build_chat(s)
    assert isinstance(chat, AnthropicChatModel) and chat.model_name == "claude-haiku-5-5" and chat.reasoning == "low"
