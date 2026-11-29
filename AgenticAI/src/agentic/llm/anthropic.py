"""Claude Adapter: adapts the Anthropic SDK (Adaptee) to ChatModel (Target). Chat only: Anthropic has no
embedding model, so EMBEDDING_PROVIDER stays on another provider."""
import time

import anthropic

from agentic.llm.base import T, Usage, check_reasoning
from agentic.llm.gemini import retry_after_seconds
from agentic.llm.ratelimit import RateLimiter, call_with_retries

_MAX_TOKENS = 16000  # room for thinking plus the JSON answer; a non-streaming call stays under the SDK's timeout


def is_retryable(exc: Exception) -> bool:
    """429, 5xx (529 is "overloaded"), and lost connections or timeouts; never a 4xx like a bad request."""
    if isinstance(exc, anthropic.APIConnectionError):  # APITimeoutError is a subclass
        return True
    code = getattr(exc, "status_code", None)
    return isinstance(code, int) and not isinstance(code, bool) and (code == 429 or code >= 500)


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


class AnthropicChatModel:
    def __init__(self, model: str, api_key: str, rpm: int, client=None, limiter: RateLimiter | None = None,
                 reasoning: str = "default", timeout_s: float = 120):
        """`reasoning` is default (the model's own effort), low, medium or high, sent as
        `output_config.effort`. Thinking stays adaptive (the model decides how much). The SDK's own retries
        are off: `call_with_retries` retries, as for every provider."""
        self.model_name = model
        self.reasoning = check_reasoning(reasoning, "AnthropicChatModel")
        self._client = client or anthropic.Anthropic(api_key=api_key, timeout=timeout_s, max_retries=0)
        self._limiter = limiter or RateLimiter(rpm, sleep=_sleep)

    def complete(self, system: str, user: str, schema: type[T]) -> tuple[T, Usage]:
        kwargs = dict(model=self.model_name, max_tokens=_MAX_TOKENS, system=system,
                      messages=[{"role": "user", "content": user}], output_format=schema)
        if self.reasoning != "default":
            kwargs["output_config"] = {"effort": self.reasoning}
        estimate = (len(system) + len(user)) // 4

        def call():
            self._limiter.acquire(estimate)
            return self._client.messages.parse(**kwargs)

        response = call_with_retries(call, is_retryable, sleep=_sleep, retry_after=retry_after_seconds)
        u = response.usage
        details = getattr(u, "output_tokens_details", None)
        usage = Usage(input_tokens=u.input_tokens + (getattr(u, "cache_read_input_tokens", None) or 0)
                      + (getattr(u, "cache_creation_input_tokens", None) or 0),
                      output_tokens=u.output_tokens, estimated=False,
                      thinking_tokens=(getattr(details, "thinking_tokens", None) or 0) if details else 0)
        self._limiter.record(usage.input_tokens + usage.output_tokens, estimate)
        if response.stop_reason in ("refusal", "max_tokens"):  # no usable answer; a retry would repeat it
            category = getattr(getattr(response, "stop_details", None), "category", None)
            raise RuntimeError(f"{self.model_name} stopped with {response.stop_reason}"
                               + (f" ({category})" if category else ""))
        parsed = getattr(response, "parsed_output", None)
        if isinstance(parsed, schema):
            return parsed, usage
        text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        return schema.model_validate_json(text), usage

    def structured(self, system: str, user: str, schema: type[T]) -> T:
        return self.complete(system, user, schema)[0]
