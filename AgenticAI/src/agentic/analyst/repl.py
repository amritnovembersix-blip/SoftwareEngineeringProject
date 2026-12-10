"""A terminal chat with one class's analyst, for local testing: replies, step changes and write approvals."""
from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage

from agentic.analyst import agent, engine, lifecycle
from agentic.analyst.tools import AnalystContext


def _steps_line(ctx: AnalystContext) -> str:
    r = ctx.deps.store.get_open(ctx.classroom_id)
    if r is None:
        return "No open report"
    step = engine.current_step(ctx.deps.store, r)
    return f"Report on {r.assignment_id}; current step: {step.title if step else 'none'}"


def _ask(read: Callable[[str], str], write: Callable[[str], None], pending: dict):
    write(f"[confirm] {pending['tool']} {json.dumps(pending['args'], default=str)}")
    while True:
        answer = read("approve / edit / reject? ").strip().lower()
        if answer in ("approve", "a"):
            return agent.resume_command(pending, "approve")
        if answer in ("reject", "r"):
            return agent.resume_command(pending, "reject", message=read("why (optional)? ").strip() or None)
        if answer in ("edit", "e") and pending["count"] == 1:
            try:
                return agent.resume_command(pending, "edit", json.loads(read("new args as JSON> ")))
            except (ValueError, TypeError) as exc:
                write(f"not valid: {exc}")


def chat_loop(ctx: AnalystContext, graph, read: Callable[[str], str], write: Callable[[str], None],
              now: Callable[[], datetime]) -> None:
    """Reads teacher lines until EOF or /quit; each runs one turn (and any approvals it asks for)."""
    deps, cid, store = ctx.deps, ctx.classroom_id, ctx.deps.store
    write(f"[{_steps_line(ctx)}]")
    while True:
        try:
            text = read("teacher> ").strip()
        except EOFError:
            break
        if text in ("/quit", "/exit"):
            break
        if not text:
            continue
        lifecycle.close_if_stale(deps, cid, now())
        if (report := store.get_open(cid)) is not None:
            engine.note_teacher_message(store, report.id)
        payload = {"messages": [HumanMessage(text)]}
        while payload is not None:
            before = _steps_line(ctx)
            report = store.get_open(cid)
            step = engine.current_step(store, report) if report else None
            cfg = agent.run_config(ctx.teacher_id, cid, agent.thread_report(store, cid), step.id if step else None)
            with agent.trace_scope(cfg):
                out = graph.invoke(payload, cfg)
            last = out["messages"][-1] if out.get("messages") else None
            if isinstance(last, AIMessage) and last.text:
                write(f"analyst> {last.text}")
                if (report := store.get_open(cid)) is not None:
                    engine.note_agent_reply(store, report.id)
            if (after := _steps_line(ctx)) != before:
                write(f"[{after}]")
            pending = agent.pending_confirmation(graph, cfg)
            payload = _ask(read, write, pending) if pending else None
