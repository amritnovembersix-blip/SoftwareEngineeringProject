"""HTTP routes for the class analyst chat, streamed as server-sent events: one conversation per open report, else the
teacher's class conversation (agent.thread_id).

The backend calls these with the service token and the signed-in teacher's id; it owns sign-in. A thread runs one
turn at a time (409 while busy), and a confirmation resumes only the interrupt that is actually pending.
"""
from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from pydantic import BaseModel, Field

from agentic import wiring
from agentic.analyst import agent, engine, lifecycle
from agentic.analyst.lifecycle import Deps
from agentic.analyst.tools import AnalystContext
from agentic.config import Settings
from agentic.lms.base import LMSClient

log = logging.getLogger(__name__)

AnalystEnv = Callable[[str], AbstractContextManager[tuple[Deps, LMSClient]]]


class MessageIn(BaseModel):
    teacher_id: str = Field(min_length=1)
    text: str = Field(min_length=1, max_length=8000)


class ConfirmIn(BaseModel):
    teacher_id: str = Field(min_length=1)
    decision: Literal["approve", "edit", "reject"]
    args: dict[str, Any] | None = None  # edit: the tool's new arguments
    message: str | None = Field(default=None, max_length=2000)  # reject: why, for the analyst


class ReportIn(BaseModel):
    teacher_id: str = Field(min_length=1)
    assignment_id: str = Field(min_length=1)


class ThreadLocks:
    """One lock per conversation, so a thread runs one turn at a time."""

    def __init__(self):
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def get(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _steps(deps: Deps, classroom_id: str) -> list[dict] | None:
    r = deps.store.get_open(classroom_id)
    if r is None:
        return None
    engine.current_step(deps.store, r)
    return [{"id": s.id, "title": s.title, "status": s.status} for s in deps.store.get(r.id).steps]


def register_analyst_routes(app: FastAPI, s: Settings, service_token: Callable, env: AnalystEnv | None = None,
                            model: Callable[[], Any] | None = None, checkpointer: Any = None,
                            clock: Callable[[], datetime] | None = None) -> None:
    from agentic.service.app import ApiError  # defined there; this module is registered from create_app

    now = clock or (lambda: datetime.now(timezone.utc))
    locks = ThreadLocks()
    app.state.analyst_locks = locks
    cache: dict[str, Any] = {}

    @contextmanager
    def postgres_env(_classroom_id: str):
        conn = wiring.connect(s)
        try:
            yield wiring.build_analyst_deps(s, conn), wiring.CourseLMS(s)
        finally:
            conn.close()

    open_env = env or postgres_env

    def get_model():
        if model is not None:
            return model()
        if "model" not in cache:
            cache["model"] = wiring.build_agent_model(s)
        return cache["model"]

    def get_checkpointer():
        if checkpointer is not None:
            return checkpointer
        if "saver" not in cache:
            if s.fake_llm:
                from langgraph.checkpoint.memory import InMemorySaver

                cache["saver"] = InMemorySaver()
            else:
                cache["saver"] = wiring.build_analyst_checkpointer(s)
        return cache["saver"]

    def enter(classroom_id: str, teacher_id: str, stack: ExitStack):
        """Opens the class's stores, checks the teacher, and builds the analyst on the thread."""
        deps, lms = stack.enter_context(open_env(classroom_id))
        teacher = deps.data.teacher_of(classroom_id)
        if teacher is None:
            raise ApiError(404, "not_found", "unknown classroom")
        if teacher != teacher_id:
            raise ApiError(403, "forbidden", "not this class's teacher")
        ctx = AnalystContext(classroom_id=classroom_id, teacher_id=teacher_id, deps=deps, lms=lms, now=now)
        lifecycle.close_if_stale(deps, classroom_id, now())
        return deps, ctx, agent.build_analyst(ctx, get_model(), get_checkpointer())

    def locked(classroom_id: str, teacher_id: str, stack: ExitStack) -> threading.Lock:
        lock = locks.get(agent.thread_id(teacher_id, classroom_id))
        if not lock.acquire(blocking=False):
            raise ApiError(409, "busy", "the analyst is still answering in this conversation")
        stack.callback(lock.release)
        return lock

    def run_turn(stack: ExitStack, deps: Deps, classroom_id: str, graph, payload, cfg: dict) -> Iterator[str]:
        """Streams one turn, then the pending confirmation and step changes. Releases the stack when done."""
        try:
            before = _steps(deps, classroom_id)
            spoke = gap = False
            with agent.trace_scope(cfg):
                for mode, data in graph.stream(payload, cfg, stream_mode=["messages", "updates"]):
                    if mode != "messages":
                        continue
                    msg, meta = data
                    if "|" in (meta.get("checkpoint_ns") or "") or not isinstance(msg, (AIMessage, AIMessageChunk)):
                        continue  # a subagent's own calls, or a tool result
                    if msg.text:
                        # Text after a tool call is a new message: without a break it runs on from the last one.
                        yield _sse("text", {"delta": ("\n\n" if gap else "") + msg.text})
                        spoke, gap = True, False
                    for call in (getattr(msg, "tool_call_chunks", None) or msg.tool_calls or []):
                        if call.get("name"):
                            gap = gap or spoke
                            yield _sse("tool", {"name": call["name"]})
            report = deps.store.get_open(classroom_id)
            if spoke and report is not None:
                engine.note_agent_reply(deps.store, report.id)
            pending = agent.pending_confirmation(graph, cfg)
            if pending is not None:
                yield _sse("confirm", {k: pending[k] for k in ("id", "tool", "args", "count")})
            after = _steps(deps, classroom_id)
            if after != before:
                yield _sse("step", {"steps": after})
        except Exception as exc:  # noqa: BLE001 - report the class only; messages can echo student text
            log.warning("analyst turn failed for %s: %s", classroom_id, type(exc).__name__)
            yield _sse("error", {"type": type(exc).__name__})
        finally:
            stack.close()
        yield _sse("done", {})

    def stream_response(classroom_id: str, teacher_id: str, start: Callable) -> StreamingResponse:
        stack = ExitStack()
        try:
            deps, _ctx, graph = enter(classroom_id, teacher_id, stack)
            locked(classroom_id, teacher_id, stack)
            report = deps.store.get_open(classroom_id)
            step = engine.current_step(deps.store, report) if report else None
            cfg = agent.run_config(teacher_id, classroom_id, agent.thread_report(deps.store, classroom_id),
                                   step.id if step else None)
            payload = start(deps, graph, cfg, report)
        except BaseException:
            stack.close()
            raise
        return StreamingResponse(run_turn(stack, deps, classroom_id, graph, payload, cfg),
                                 media_type="text/event-stream")

    @app.post("/classrooms/{classroom_id}/analyst/messages", dependencies=[Depends(service_token)])
    def post_message(classroom_id: str, body: MessageIn):
        def start(deps, _graph, _cfg, report):
            if report is not None:
                engine.note_teacher_message(deps.store, report.id)
            return {"messages": [HumanMessage(body.text)]}

        return stream_response(classroom_id, body.teacher_id, start)

    @app.post("/classrooms/{classroom_id}/analyst/confirmations/{confirmation_id}",
              dependencies=[Depends(service_token)])
    def post_confirmation(classroom_id: str, confirmation_id: str, body: ConfirmIn):
        def start(_deps, graph, cfg, _report):
            pending = agent.pending_confirmation(graph, cfg)
            if pending is None or pending["id"] != confirmation_id:
                raise ApiError(409, "no_pending_confirmation", "that confirmation is not waiting")
            try:
                return agent.resume_command(pending, body.decision, body.args, body.message)
            except ValueError as exc:
                raise ApiError(422, "validation_failed", str(exc)) from None

        return stream_response(classroom_id, body.teacher_id, start)

    @app.get("/classrooms/{classroom_id}/analyst/thread", dependencies=[Depends(service_token)])
    def get_thread(classroom_id: str, teacher_id: str):
        with ExitStack() as stack:
            deps, _ctx, graph = enter(classroom_id, teacher_id, stack)
            report = deps.store.get_open(classroom_id)
            cfg = agent.run_config(teacher_id, classroom_id, agent.thread_report(deps.store, classroom_id))
            messages = []
            for m in graph.get_state(cfg).values.get("messages", []):
                if isinstance(m, HumanMessage):
                    messages.append({"role": "teacher", "text": m.text})
                elif isinstance(m, AIMessage) and m.text:
                    messages.append({"role": "analyst", "text": m.text})
            pending = agent.pending_confirmation(graph, cfg)
            return {"messages": messages,
                    "report": None if report is None else {"id": str(report.id), "assignment_id": report.assignment_id,
                                                           "steps": _steps(deps, classroom_id)},
                    "pending_confirmation": None if pending is None else {
                        k: pending[k] for k in ("id", "tool", "args", "count")}}

    @app.post("/classrooms/{classroom_id}/analyst/reports", status_code=201, dependencies=[Depends(service_token)])
    def post_report(classroom_id: str, body: ReportIn):
        with ExitStack() as stack:
            deps, _ctx, _graph = enter(classroom_id, body.teacher_id, stack)
            try:
                report = lifecycle.start_report(deps, classroom_id, body.assignment_id, now())
            except ValueError:
                raise ApiError(409, "report_open", "a report is already open for this assignment") from None
            return {"report_id": str(report.id)}
