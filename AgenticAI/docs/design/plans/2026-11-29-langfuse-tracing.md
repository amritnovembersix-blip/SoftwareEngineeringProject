# Langfuse Tracing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every review run shows up in the local Langfuse (`http://localhost:3000`) as one trace: review → graph
node → model call, with full prompts and responses, tokens and latency, for debugging and tuning the reviewers.

**Architecture:** A new neutral module `agentic/src/agentic/tracing.py` owns the only `langfuse` import (lazy) and
exposes no-op-when-off context managers. Graph nodes get a span from the existing `_timed` wrappers (and the v2
`band` node); `build_chat` wraps every chat model in a `TracingChatModel` GoF Decorator that records a generation
under whatever span is current. `ReviewerV2.stream` / `Reviewer.stream` open the root `review` trace. Entry points
call `tracing.configure(...)` and `tracing.flush()`.

**Tech Stack:** Python 3.11, LangGraph, Langfuse Python SDK v3 (OpenTelemetry-based), pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-langfuse-tracing-design.md`

**Deviation from the spec (update the spec in Task 5):** the spec said to pass Langfuse's LangGraph
`CallbackHandler`. In SDK v3 the handler creates node spans from start/end callbacks but never makes them the
*current* OpenTelemetry context, so generations recorded by `TracingChatModel` would attach to the root, not the
node. Node spans come from our own `_timed` wrapper instead (`start_as_current_span`), which LangGraph runs inside
each node's thread with contextvars copied, so nesting is correct, including parallel `Send` bands. No handler.

## Global Constraints

- Tracing is on only when `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_HOST` are all set and
  `LANGFUSE_ENABLED` is not `0`. Otherwise every tracing call is a no-op and nothing imports `langfuse`.
- `langfuse` is an optional extra: `trace = ["langfuse>=3,<4"]` in `agentic/pyproject.toml`. Never a core dependency.
- Tracing must never break or change a review: any exception raised *by Langfuse* is caught, logged once as a
  warning (`logging.getLogger("agentic.tracing")`), and tracing turns itself off for the rest of the process.
  Exceptions raised by the traced code itself propagate unchanged.
- Only `agentic/src/agentic/tracing.py` may import `langfuse` (add `"langfuse"` to `FORBIDDEN` in
  `tests/test_import_rule.py`). Production never imports the lab.
- Full prompt/response text is traced (synthetic data only; CLAUDE.md exception added in Task 5).
- Secrets stay in `.env`; `.env.example` gets blank entries.

## Review Focus

1. Keys set but Langfuse server down or returning errors → reviews finish with identical results; at most one
   warning. (Test: Task 1 `test_client_error_disables_tracing_and_body_still_runs`.)
2. Keys set but `langfuse` not installed → one warning, tracing off, review runs. (Task 1
   `test_missing_package_warns_and_stays_off`.)
3. Parallel v2 bands (`Send`) → each band's generations nest under *its own* `band:<id>` span, not a sibling's or
   the root. (Task 3 `test_band_generations_nest_under_their_band_span`.)
4. Chat call raises (`DailyQuotaExceeded`, timeout) → the same exception reaches the caller; the generation is
   recorded with `level="ERROR"`. (Task 2 `test_chat_error_propagates_and_is_recorded`.)
5. Wrapping must not change provenance: `model_label(chat)`, `chat.model_name`, `chat.reasoning` and the per-model
   `chats` map behave as before. (Task 2 `test_wrapper_forwards_attributes_and_model_label`.)

---

### Task 1: `tracing` module, settings and extra

**Files:**
- Create: `agentic/src/agentic/tracing.py`
- Modify: `agentic/src/agentic/config.py` (Settings fields)
- Modify: `agentic/pyproject.toml` (`[project.optional-dependencies]`)
- Modify: `.env.example` (repo root, new `# --- Tracing (Langfuse, dev only, synthetic data) ---` block)
- Modify: `agentic/tests/test_import_rule.py` (`FORBIDDEN += "langfuse"`)
- Create: `agentic/tests/tracing_fakes.py`, `agentic/tests/test_tracing.py`

**Interfaces:**
- Produces (Settings): `langfuse_public_key: str = ""`, `langfuse_secret_key: str = ""`, `langfuse_host: str = ""`,
  `langfuse_enabled: bool = True`.
- Produces (`agentic.tracing`):
  - `configure(s: Settings, session_id: str | None = None, client: object | None = None) -> bool` — builds
    `langfuse.Langfuse(public_key=, secret_key=, host=)` lazily (or uses `client`, for tests); returns whether on.
    Idempotent: a second call with tracing already on keeps the client and only updates `session_id`.
  - `enabled() -> bool`
  - `span(name: str, **metadata) -> ContextManager[None]` — `client.start_as_current_span(name=, metadata=)`.
  - `review_trace(name: str, metadata: dict) -> ContextManager[Callable[[dict], None]]` — root span; calls
    `update_trace(name=, session_id=, user_id=metadata.get("student"), metadata=metadata)`; yields
    `finish(extra: dict)` which adds `extra` to the trace metadata (no-op function when off).
  - `generation(name: str, model: str | None, input: dict, metadata: dict) -> ContextManager[GenerationHandle]` —
    `client.start_as_current_generation(...)`; `GenerationHandle.end(output: object, usage: Usage)` and
    `.error(exc: BaseException)`; a no-op handle when off.
  - `flush() -> None`, `reset() -> None` (tests: drop client, session and the "warned" flag).
- Produces (tests): `FakeLangfuse` in `tests/tracing_fakes.py` implementing exactly the SDK subset above
  (`start_as_current_span`, `start_as_current_generation`, `.update`, `.update_trace`, `flush`), recording
  `events: list[dict]` with keys `kind` ("span"/"generation"/"update"/"trace"/"flush"), `name`, `parent`
  (name of the enclosing fake observation, tracked with a `contextvars.ContextVar` stack so threads behave like
  OTel), plus the kwargs. `FakeLangfuse(fail=True)` raises `RuntimeError` from every method.

- [ ] **Step 1: Check the SDK surface.** `pip install -e "agentic[trace]"` (after Step 5's pyproject edit, or
  `pip install "langfuse>=3,<4"` now), then run
  `agentic/.venv/Scripts/python -c "from langfuse import Langfuse as L; print(L.start_as_current_span, L.start_as_current_generation, L.flush)"`.
  Expected: three bound-function reprs. If a name differs in the installed version (e.g. only
  `start_as_current_observation(as_type=...)`), use the installed name in `tracing.py` and mirror it in
  `FakeLangfuse`; the public `agentic.tracing` API above does not change.

- [ ] **Step 2: Write the failing tests** in `tests/test_tracing.py` (each test calls `tracing.reset()` via an
  autouse fixture):

```python
def test_off_without_keys():
    assert tracing.configure(Settings()) is False and not tracing.enabled()
    with tracing.span("x"):
        pass  # no client, no error

def test_kill_switch_wins():
    s = Settings(langfuse_public_key="pk", langfuse_secret_key="sk", langfuse_host="http://h", langfuse_enabled=False)
    assert tracing.configure(s, client=FakeLangfuse()) is False

def test_spans_nest_and_trace_gets_session_and_metadata():
    fake = FakeLangfuse(); tracing.configure(_on(), session_id="cli-1", client=fake)
    with tracing.review_trace("review", {"student": "abc", "course": "c1"}) as finish:
        with tracing.span("fetch"):
            pass
        finish({"tuning_hash": "t1"})
    assert _event(fake, "span", "fetch")["parent"] == "review"
    traces = [e for e in fake.events if e["kind"] == "trace"]
    assert traces[0]["session_id"] == "cli-1" and traces[0]["user_id"] == "abc"
    assert any(e["metadata"].get("tuning_hash") == "t1" for e in traces)

def test_client_error_disables_tracing_and_body_still_runs(caplog):
    tracing.configure(_on(), client=FakeLangfuse(fail=True)); ran = []
    with tracing.span("a"): ran.append(1)
    with tracing.span("b"): ran.append(2)
    assert ran == [1, 2] and not tracing.enabled()
    assert len([r for r in caplog.records if r.name == "agentic.tracing"]) == 1

def test_body_exception_propagates():
    tracing.configure(_on(), client=FakeLangfuse())
    with pytest.raises(ValueError):
        with tracing.span("a"): raise ValueError("boom")

def test_missing_package_warns_and_stays_off(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "langfuse", None)  # import fails
    assert tracing.configure(_on()) is False
    assert "langfuse" in caplog.text
```

(`_on()` = Settings with all three keys set; `_event(fake, kind, name)` = first matching event.)

- [ ] **Step 3: Run** `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tracing.py -q`.
  Expected: FAIL (`ModuleNotFoundError: agentic.tracing`).

- [ ] **Step 4: Implement `agentic/src/agentic/tracing.py`.** Module-level `_client`, `_session_id`, `_warned`.
  A private `_guard()` context manager catches exceptions from Langfuse calls only (enter/exit of the SDK context
  and `update*` calls), logs once, sets `_client = None`. To keep body exceptions out of the guard, enter the SDK
  context manager inside a `try`, run `yield` outside it, and exit the SDK context in a guarded `finally`.

- [ ] **Step 5: Settings, extra, env, import rule.** Add the four Settings fields; `trace = ["langfuse>=3,<4"]`;
  `.env.example` lines `LANGFUSE_PUBLIC_KEY=`, `LANGFUSE_SECRET_KEY=`, `LANGFUSE_HOST=http://localhost:3000`,
  `LANGFUSE_ENABLED=1` under a comment saying "dev only; traces hold full prompts, synthetic data only";
  add `"langfuse"` to `FORBIDDEN`.

- [ ] **Step 6: Run** `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tracing.py tests/test_import_rule.py tests/test_config.py -q`. Expected: PASS.

- [ ] **Step 7: Commit** `git commit -m "tracing: optional Langfuse module, settings and extra"`.

---

### Task 2: `TracingChatModel` decorator, wired in `build_chat`

**Files:**
- Modify: `agentic/src/agentic/tracing.py` (add the class)
- Modify: `agentic/src/agentic/wiring.py:160-168` (`build_chat`)
- Test: `agentic/tests/test_tracing.py`, `agentic/tests/test_wiring.py`

**Interfaces:**
- Consumes: `tracing.generation(...)`, `ChatModel`, `Usage`, `model_label` from `agentic.llm.base`.
- Produces: `class TracingChatModel` with `__init__(self, inner: ChatModel)`, `complete(system, user, schema) ->
  tuple[T, Usage]`, `structured(system, user, schema) -> T` (calls its own `complete`), `__getattr__` forwarding
  every other attribute (`model_name`, `reasoning`, `calls`, ...) to `inner`, and `inner` exposed as `.inner`.
  Generation fields: `name=schema.__name__`, `model=model_label(inner)`, `input={"system": system, "user": user}`,
  `metadata={"schema": schema.__name__}`; `end(output=result.model_dump(), usage)` maps to
  `usage_details={"input": usage.input_tokens, "output": usage.output_tokens}` and metadata
  `{"thinking_tokens":..., "estimated":...}`.
- `build_chat(s)` returns `TracingChatModel(chat)` when `tracing.enabled()`, else the bare chat (so with tracing
  off nothing changes, not even the type).

- [ ] **Step 1: Write the failing tests**

```python
def test_wrapper_records_generation_with_prompt_output_and_usage():
    fake = FakeLangfuse(); tracing.configure(_on(), client=fake)
    chat = tracing.TracingChatModel(FakeChatModel({PerStandardOut: lambda s, u: PerStandardOut(...)}))
    out, usage = chat.complete("sys", "essay text", PerStandardOut)
    g = _event(fake, "generation", "PerStandardOut")
    assert g["input"] == {"system": "sys", "user": "essay text"}
    upd = next(e for e in fake.events if e["kind"] == "update" and "usage_details" in e)
    assert upd["usage_details"] == {"input": usage.input_tokens, "output": usage.output_tokens}

def test_wrapper_forwards_attributes_and_model_label():
    inner = GeminiChatModel("gemini-x", "k", 10, client=object(), reasoning="low")
    w = tracing.TracingChatModel(inner)
    assert w.model_name == "gemini-x" and w.reasoning == "low" and model_label(w) == "gemini-x@low"
    assert isinstance(w, ChatModel)

def test_chat_error_propagates_and_is_recorded():
    fake = FakeLangfuse(); tracing.configure(_on(), client=fake)
    inner = FakeChatModel({PerStandardOut: lambda s, u: (_ for _ in ()).throw(DailyQuotaExceeded())})
    with pytest.raises(DailyQuotaExceeded):
        tracing.TracingChatModel(inner).complete("s", "u", PerStandardOut)
    assert any(e["kind"] == "update" and e.get("level") == "ERROR" for e in fake.events)
```

In `test_wiring.py`:

```python
def test_build_chat_wraps_only_when_tracing_on():
    assert not isinstance(wiring.build_chat(Settings(fake_llm=True)), tracing.TracingChatModel)
    tracing.configure(_on(), client=FakeLangfuse())
    assert isinstance(wiring.build_chat(Settings(fake_llm=True)), tracing.TracingChatModel)
```

(Adapt the `FakeChatModel` handler signature to the real one in `agentic/llm/fake.py`; reset tracing in a fixture.)

- [ ] **Step 2: Run** the new tests. Expected: FAIL (`AttributeError: TracingChatModel`).
- [ ] **Step 3: Implement** the class and the `build_chat` wrap (one `return _maybe_trace(chat)` per branch, or
  wrap once at the end).
- [ ] **Step 4: Run** `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/test_tracing.py tests/test_wiring.py tests/llm -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "tracing: TracingChatModel decorator around every chat model"`.

---

### Task 3: Node spans and the root `review` trace

**Files:**
- Modify: `agentic/src/agentic/review/graph.py:15-20` (`_timed`) and `:56-80` (`Reviewer.stream`)
- Modify: `agentic/src/agentic/review/v2/graph.py` (`_timed`, `band` at `:166-171`, `ReviewerV2.stream` at `:343-363`)
- Test: `agentic/tests/review/v2/test_graph_tracing.py` (new), `agentic/tests/review/test_graph.py`

**Interfaces:**
- Consumes: `tracing.span`, `tracing.review_trace`, `TracingChatModel`, `FakeLangfuse`.
- Node span names: the node name (`fetch`, `segment`, `planner`, `critic`, `arbiter`, ...); band span name
  `band:<spec.id>` (same key as its timing).
- Root trace name `review`, metadata: `course`, `assignment`, `student` (= `ref.user_id`), `submission`,
  `attempt`, `pipeline` (`"v2"`/`"mvp"`), plus for v2 `profile` (`options.profile`), `settings_hash`,
  `tuning_hash`; for MVP `strategy`. After the stream ends, `finish({"prompt_versions": result.prompt_versions,
  "llm_calls": result.llm_calls})` (MVP: `llm_calls` only).

- [ ] **Step 1: Write the failing tests** in `test_graph_tracing.py`, reusing the `_jsonl` setup from
  `tests/review/v2/test_graph.py` (copy the two helpers; profile `full`, grade 9 → five bands):

```python
@pytest.fixture
def traced(monkeypatch):
    fake = FakeLangfuse(); tracing.reset(); tracing.configure(_on(), session_id="t", client=fake)
    c = tracing.TracingChatModel(wiring.demo_fake_chat())
    monkeypatch.setattr(wiring, "build_chat", lambda _s: c)
    yield fake
    tracing.reset()

def test_one_review_trace_with_node_spans(tmp_path, traced):
    res = _review_jsonl(_jsonl(tmp_path))
    spans = [e for e in traced.events if e["kind"] == "span"]
    assert spans[0]["name"] == "review" and spans[0]["parent"] is None
    assert {"fetch"} <= {e["name"] for e in spans if e["parent"] == "review"}
    trace_meta = {k: v for e in traced.events if e["kind"] == "trace" for k, v in e["metadata"].items()}
    assert trace_meta["tuning_hash"] == res.tuning_hash and trace_meta["prompt_versions"] == res.prompt_versions

def test_band_generations_nest_under_their_band_span(tmp_path, traced):
    _review_jsonl(_jsonl(tmp_path))
    gens = [e for e in traced.events if e["kind"] == "generation"]
    assert gens and all(g["parent"].startswith("band:") or g["parent"] in NODE_NAMES for g in gens)
    assert len({g["parent"] for g in gens if g["parent"].startswith("band:")}) == 5

def test_results_identical_with_tracing_on_and_off(tmp_path, traced):
    on = _review_jsonl(_jsonl(tmp_path)); tracing.reset()
    off = _review_jsonl(_jsonl(tmp_path))
    assert on.verdicts == off.verdicts and on.findings == off.findings
```

(`NODE_NAMES` = the v2 node names registered in `build_v2_graph`.) In `tests/review/test_graph.py` add one MVP test:
a fake-mode review with tracing on yields a `review` span whose metadata has `pipeline == "mvp"`.

- [ ] **Step 2: Run** `cd agentic && ../agentic/.venv/Scripts/python -m pytest tests/review/v2/test_graph_tracing.py -q`. Expected: FAIL (no `review` span).
- [ ] **Step 3: Implement.** Each `_timed` wrapper runs `fn(state)` inside `tracing.span(name)`; `band` wraps
  `b.review(...)` in `tracing.span(f"band:{b.spec.id}")`; each `stream()` wraps its whole `self._graph.stream(...)`
  loop and the `ReviewResult` build in `tracing.review_trace("review", meta)` and calls `finish(...)` once the
  result exists. Because `stream()` is a generator, open the trace inside it so it closes when the loop finishes.
  If the parent check in `test_band_generations...` fails, LangGraph is not copying contextvars into its worker
  threads for `Send`: capture `contextvars.copy_context()` in the dispatching node and run `b.review` with
  `ctx.run(...)` inside `band`.
- [ ] **Step 4: Run** the full suite `cd agentic && ../agentic/.venv/Scripts/python -m pytest -q`. Expected: PASS
  (tracing off by default, so existing tests are unaffected).
- [ ] **Step 5: Commit** `git commit -m "tracing: node spans and one review trace per submission"`.

---

### Task 4: Configure and flush at the entry points

**Files:**
- Modify: `agentic/src/agentic/__main__.py:356` (`main`)
- Modify: `agentic/src/agentic/service/app.py:116` (`create_app`: configure at startup, flush on shutdown via the
  app's lifespan/shutdown hook)
- Modify: `agentic_lab/src/agentic_lab/__main__.py:430` (`main`)
- Test: `agentic/tests/test_cli.py`

**Interfaces:**
- Consumes: `tracing.configure(s, session_id)`, `tracing.flush()`.
- Session ids: `f"{prog}-{command}-{datetime.now():%Y%m%d-%H%M%S}"`, e.g. `agentic_lab-evaluate-20261129-141502`
  (so one `evaluate --repeat K` is one Langfuse session); the service uses `serve-<timestamp>`.
- Configure after `Settings.load()`, before any `build_*` call, so `build_chat` sees `tracing.enabled()`. Flush in a
  `finally` so a failed command still sends what it traced.

- [ ] **Step 1: Write the failing test** in `test_cli.py`: monkeypatch `tracing.configure` and `tracing.flush` to
  recorders, run `main(["review", ...])` the way existing CLI tests do in fake mode, and assert `configure` was
  called once with a `session_id` starting `"agentic-review-"` and `flush` once afterwards.
- [ ] **Step 2: Run** it. Expected: FAIL (configure never called).
- [ ] **Step 3: Implement** in all three entry points (the lab one has no new test; it mirrors the CLI).
- [ ] **Step 4: Run** `cd agentic && ../agentic/.venv/Scripts/python -m pytest -q` and
  `cd agentic_lab && ../agentic/.venv/Scripts/python -m pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "tracing: configure and flush in the CLIs and the service"`.

---

### Task 5: Docs, privacy exception and the live check

**Files:**
- Modify: `agentic/README.md` (new "Tracing (Langfuse)" section)
- Modify: `CLAUDE.md` (data-privacy section)
- Modify: `docs/superpowers/specs/2026-11-29-langfuse-tracing-design.md` (Decided: node spans from `_timed`
  instead of the LangGraph `CallbackHandler`, with the reason from this plan's header)

- [ ] **Step 1: README section**: install `pip install -e "agentic[trace]"`; create a project in the local
  Langfuse UI and copy its keys into `.env` (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`,
  `LANGFUSE_HOST=http://localhost:3000`); what a trace looks like (review → node/`band:<id>` → generation); filter by
  session/metadata; `LANGFUSE_ENABLED=0` to turn off; note that Langfuse's own Redis may hold port 6379, so start
  SASS's Redis only if it doesn't clash.
- [ ] **Step 2: CLAUDE.md**: under "Data sourcing and privacy", add one bullet: "Exception: Langfuse tracing
  (`agentic/tracing.py`, off unless `LANGFUSE_*` is set) records full prompts, including submission text. It is a
  dev/tuning tool for synthetic data only; never enable it against real student data."
- [ ] **Step 3: Update the spec** as listed above.
- [ ] **Step 4: Live check, fake model.** With keys in `.env`:
  `$env:FAKE_LLM=1; agentic/.venv/Scripts/python -m agentic review --course 2.00-control --assignment <file id> --student <hash prefix>`
  (ids from `agentic_lab/data/synthetic/courses/`, with `LMS_SOURCE=coursedir`, `DATA_DIR=../agentic_lab/data/synthetic`).
  Expected: a `review` trace in `http://localhost:3000` with node spans, five `band:*` spans, generations inside them.
- [ ] **Step 5: Live check, real model.** Same command without `FAKE_LLM`. Expected: generations show the Gemini
  model label and non-estimated token counts. Then stop Langfuse (`docker stop langfuse-langfuse-web-1`), rerun,
  and confirm the review still finishes with at most one tracing warning; restart it.
- [ ] **Step 6: Run** `graphify update .` from the repo root.
- [ ] **Step 7: Commit** `git commit -m "tracing: README, CLAUDE.md privacy exception, spec update"`.
