"""A stand-in for the Langfuse v3 client: the subset agentic.tracing uses, recording what it is asked to do."""
import contextvars
from contextlib import contextmanager

_parent: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar("fake_langfuse_parent", default=())


class _Observation:
    def __init__(self, fake: "FakeLangfuse", name: str):
        self._fake, self.name = fake, name

    def update(self, **kw):
        self._fake._check()
        self._fake.events.append({"kind": "update", "name": self.name, **kw})
        return self

    def update_trace(self, **kw):
        self._fake._check()
        self._fake.events.append({"kind": "trace", "name": self.name, **kw})
        return self


class FakeLangfuse:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.events: list[dict] = []

    def _check(self):
        if self.fail:
            raise RuntimeError("langfuse is down")

    @contextmanager
    def _observe(self, kind: str, name: str, **kw):
        self._check()
        stack = _parent.get()
        self.events.append({"kind": kind, "name": name, "parent": stack[-1] if stack else None, **kw})
        token = _parent.set(stack + (name,))
        try:
            yield _Observation(self, name)
        finally:
            _parent.reset(token)

    def start_as_current_span(self, *, name: str, **kw):
        return self._observe("span", name, **kw)

    def start_as_current_generation(self, *, name: str, **kw):
        return self._observe("generation", name, **kw)

    def flush(self):
        self._check()
        self.events.append({"kind": "flush", "name": None})


def on_settings(**kw):
    from agentic.config import Settings

    return Settings(langfuse_public_key="pk", langfuse_secret_key="sk", langfuse_host="http://lf.test", **kw)


def event(fake: FakeLangfuse, kind: str, name: str) -> dict:
    return next(e for e in fake.events if e["kind"] == kind and e["name"] == name)
