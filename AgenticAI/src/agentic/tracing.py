"""Optional Langfuse tracing of review runs, for debugging and tuning the reviewers.

Off unless LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_HOST are set (LANGFUSE_ENABLED=0 turns it off).
Traces hold full prompts, including submission text: a dev tool for synthetic data only, never real students.
This is the only module that imports `langfuse` (the optional `agentic[trace]` extra), and only when tracing is on.

Every helper is a no-op when tracing is off. An error raised by Langfuse is logged once and turns tracing off for
the rest of the process; an error raised by the traced code itself propagates unchanged.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Callable, Iterator

log = logging.getLogger("agentic.tracing")

_client: Any = None
_session_id: str | None = None
_warned = False
_handler_factory: Callable[[], Any] | None = None


def _disable(exc: BaseException) -> None:
    global _client, _warned
    _client = None
    if not _warned:
        _warned = True
        log.warning("Langfuse tracing turned off: %s", exc)


def _safe(fn: Callable[[], Any]) -> None:
    if _client is None:
        return
    try:
        fn()
    except Exception as exc:  # a tracing failure never reaches the review
        _disable(exc)


def configure(s, session_id: str | None = None, client: Any = None,
              handler_factory: Callable[[], Any] | None = None) -> bool:
    """Turn tracing on from settings (`client` replaces the real Langfuse client, and `handler_factory` the
    LangChain callback handler, for tests). Returns whether on.
    A second call while on keeps the client and only updates the session id."""
    global _client, _session_id, _handler_factory
    if handler_factory is not None:
        _handler_factory = handler_factory
    if not (s.langfuse_enabled and s.langfuse_public_key and s.langfuse_secret_key and s.langfuse_host):
        _client = None
        return False
    if session_id is not None:
        _session_id = session_id
    if client is None and _client is not None:
        return True
    if client is None:
        try:
            from langfuse import Langfuse

            client = Langfuse(public_key=s.langfuse_public_key, secret_key=s.langfuse_secret_key,
                              host=s.langfuse_host)
        except Exception as exc:
            _disable(RuntimeError(f'{exc} (install it with: pip install -e "agentic[trace]")'))
            return False
    _client = client
    return True


def enabled() -> bool:
    return _client is not None


def reset() -> None:
    """Forget the client, session and warning (tests)."""
    global _client, _session_id, _warned, _handler_factory
    _client, _session_id, _warned, _handler_factory = None, None, False, None


def flush() -> None:
    """Send what is buffered; call at the end of a command so short runs are not lost."""
    c = _client
    _safe(lambda: c.flush())


@contextmanager
def _observe(method: str, **kw) -> Iterator[Any]:
    c = _client
    if c is None:
        yield None
        return
    try:
        cm = getattr(c, method)(**kw)
        obs = cm.__enter__()
    except Exception as exc:
        _disable(exc)
        yield None
        return
    body_exc: BaseException | None = None
    try:
        yield obs
    except BaseException as exc:
        body_exc = exc
        raise
    finally:
        try:
            if body_exc is None:
                cm.__exit__(None, None, None)
            else:
                cm.__exit__(type(body_exc), body_exc, body_exc.__traceback__)
        except BaseException as exc:
            if exc is not body_exc:  # the SDK re-raising the body's own error is not a tracing failure
                if not isinstance(exc, Exception):
                    raise
                _disable(exc)


@contextmanager
def span(name: str, **metadata) -> Iterator[None]:
    """A span that is the current parent for everything inside it (nested spans, generations)."""
    with _observe("start_as_current_span", name=name, metadata=metadata or None):
        yield


@contextmanager
def review_trace(name: str, metadata: dict) -> Iterator[Callable[[dict], None]]:
    """The root span of one review. Yields `finish(extra)`, which adds `extra` to the trace metadata."""
    with _observe("start_as_current_span", name=name, metadata=metadata) as obs:
        if obs is not None:
            _safe(lambda: obs.update_trace(name=name, session_id=_session_id, user_id=metadata.get("student"),
                                           metadata=metadata))

        def finish(extra: dict) -> None:
            if obs is not None:
                _safe(lambda: obs.update_trace(metadata=extra))

        yield finish


class TracingChatModel:
    """GoF Decorator over a ChatModel: records each call as a Langfuse generation under the current span
    (prompt, structured output, model label, tokens). Every other attribute is the wrapped model's."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name: str):
        if name == "inner":  # not set yet (e.g. during copy); avoid recursing
            raise AttributeError(name)
        return getattr(self.inner, name)

    def complete(self, system: str, user: str, schema):
        from agentic.llm.base import model_label

        with _observe("start_as_current_generation", name=schema.__name__, model=model_label(self.inner),
                      input={"system": system, "user": user}, metadata={"schema": schema.__name__}) as gen:
            try:
                out, usage = self.inner.complete(system, user, schema)
            except Exception as exc:
                if gen is not None:
                    _safe(lambda: gen.update(level="ERROR", status_message=f"{type(exc).__name__}: {exc}"))
                raise
            if gen is not None:
                _safe(lambda: gen.update(
                    output=out.model_dump(mode="json"),
                    usage_details={"input": usage.input_tokens, "output": usage.output_tokens},
                    metadata={"thinking_tokens": usage.thinking_tokens, "estimated": usage.estimated}))
            return out, usage

    def structured(self, system: str, user: str, schema):
        return self.complete(system, user, schema)[0]


def _langfuse_handler() -> Any:
    from langfuse.langchain import CallbackHandler  # uses the client configure() created

    return CallbackHandler()


def langchain_callbacks() -> list:
    """Callbacks for a LangChain/LangGraph run (the class analyst): one Langfuse handler, or none when tracing is
    off. Session and filter fields go in the run config's metadata (`langfuse_session_id`, ...)."""
    if _client is None:
        return []
    try:
        return [(_handler_factory or _langfuse_handler)()]
    except Exception as exc:
        _disable(exc)
        return []


@contextmanager
def attributes(session_id: str | None = None, user_id: str | None = None, metadata: dict | None = None,
               trace_name: str | None = None) -> Iterator[None]:
    """Session, user and metadata for every observation made inside (LangChain callbacks included). Langfuse v4
    stores these per observation, so they must be propagated rather than set once on the trace."""
    if _client is None:
        yield
        return
    try:
        from langfuse import propagate_attributes

        cm = propagate_attributes(session_id=session_id, user_id=user_id, trace_name=trace_name,
                                  metadata={k: str(v)[:200] for k, v in (metadata or {}).items() if v is not None})
        cm.__enter__()
    except Exception as exc:
        _disable(exc)
        yield
        return
    try:
        yield
    finally:
        try:
            cm.__exit__(None, None, None)
        except Exception as exc:
            _disable(exc)


def trace_metadata(ref) -> dict:
    """The filterable fields of one review's trace, from its SubmissionRef."""
    return {"course": ref.course_id, "assignment": ref.assignment_id, "student": ref.user_id,
            "submission": ref.submission_id, "attempt": ref.attempt}


def session_name(prog: str, command: str) -> str:
    """A Langfuse session id for one command run, e.g. agentic_lab-evaluate-20261129-141502."""
    from datetime import datetime

    return f"{prog}-{command}-{datetime.now():%Y%m%d-%H%M%S}"
