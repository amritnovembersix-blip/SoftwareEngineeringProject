"""The pinned deepagents / LangChain versions offer what the class analyst relies on."""
import inspect


def test_create_deep_agent_takes_what_we_use():
    from deepagents import create_deep_agent

    params = set(inspect.signature(create_deep_agent).parameters)
    assert {"model", "tools", "system_prompt", "subagents", "interrupt_on", "checkpointer", "middleware"} <= params


def test_hitl_decision_format():
    from langchain.agents.middleware import HumanInTheLoopMiddleware, dynamic_prompt

    assert HumanInTheLoopMiddleware and dynamic_prompt
