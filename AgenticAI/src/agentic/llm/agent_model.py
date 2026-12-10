"""Second chat Target, for the class analyst: a LangChain chat model with message history and tool calling.

`ChatModel` (llm/base.py) makes single-turn structured calls and cannot run an agent loop. The analyst uses a
LangChain `BaseChatModel` instead, built by `wiring.build_agent_model` from the same LLM_* settings. The fake below
plays a fixed script of replies (with tool calls) so the analyst runs in tests without a key.
"""
from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class ScriptedAgentModel(BaseChatModel):
    """Replies with `script` in order (then "(script ended)"); records every message list it was sent in `seen`."""

    script: list[AIMessage] = Field(default_factory=lambda: [AIMessage(content="ok")])
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    model_name: str = "fake-agent"

    @property
    def _llm_type(self) -> str:
        return "scripted-agent"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedAgentModel":
        return self

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self.seen.append(list(messages))
        n = len(self.seen) - 1
        reply = self.script[n] if n < len(self.script) else AIMessage(content="(script ended)")
        return ChatResult(generations=[ChatGeneration(message=reply.model_copy())])
