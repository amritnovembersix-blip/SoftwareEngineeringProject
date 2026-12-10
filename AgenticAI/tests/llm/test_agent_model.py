import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from agentic.config import Settings
from agentic.llm.agent_model import ScriptedAgentModel
from agentic.wiring import build_agent_model


def test_fake_returns_scripted_tool_call_and_records_what_it_saw():
    call = AIMessage(content="", tool_calls=[{"name": "get_report_status", "args": {}, "id": "c1"}])
    model = build_agent_model(Settings(fake_llm=True), script=[call, AIMessage(content="done")])
    bound = model.bind_tools([])
    first = bound.invoke([SystemMessage(content="sys"), HumanMessage(content="hi")])
    assert first.tool_calls[0]["name"] == "get_report_status"
    assert bound.invoke([HumanMessage(content="again")]).content == "done"
    assert [m.content for m in model.seen[0]] == ["sys", "hi"]


def test_fake_default_script_says_ok():
    assert build_agent_model(Settings(fake_llm=True)).invoke("x").content == "ok"


def test_gemini_uses_analyst_model_override():
    s = Settings(fake_llm=False, llm_provider="gemini", llm_model="gemini-base", llm_api_key="k",
                 analyst_model="gemini-analyst")
    model = build_agent_model(s)
    assert type(model).__name__ == "ChatGoogleGenerativeAI" and model.model.endswith("gemini-analyst")


def test_gemini_falls_back_to_llm_model():
    s = Settings(fake_llm=False, llm_provider="gemini", llm_model="gemini-base", llm_api_key="k")
    assert build_agent_model(s).model.endswith("gemini-base")


def test_anthropic_uses_analyst_model_override():
    s = Settings(fake_llm=False, llm_provider="anthropic", llm_model="claude-base", llm_api_key="k",
                 analyst_model="claude-analyst")
    model = build_agent_model(s)
    assert type(model).__name__ == "ChatAnthropic" and model.model == "claude-analyst"


def test_anthropic_drops_thinking_blocks_bound_to_an_older_system_prompt():
    # The analyst's step text changes the system prompt between calls, which would make Claude reject the
    # signed thinking blocks from earlier calls; drop_block tells the API to drop them instead.
    s = Settings(fake_llm=False, llm_provider="anthropic", llm_model="claude-base", llm_api_key="k")
    model = build_agent_model(s)
    assert model.thinking == {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}
    assert "thinking-binding-controls-2026-08-01" in model.betas


def test_anthropic_leaves_room_to_think_and_answer_on_a_long_conversation():
    # A 4096 cap ran out mid-thought on a ~98K-token report conversation (stop_reason max_tokens, no reply).
    s = Settings(fake_llm=False, llm_provider="anthropic", llm_model="claude-base", llm_api_key="k")
    assert build_agent_model(s).max_tokens >= 16000


def test_unknown_provider_raises():
    with pytest.raises(ValueError, match="unknown LLM_PROVIDER 'nope'"):
        build_agent_model(Settings(fake_llm=False, llm_provider="nope"))


def test_scripted_model_is_reusable_after_bind():
    m = ScriptedAgentModel(script=[AIMessage(content="a")])
    assert m.bind_tools([object()]) is m
