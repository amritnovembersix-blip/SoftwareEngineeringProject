"""The class analyst: a deepagents agent over the analyst tools. Each report is its own conversation (the analyst
reads earlier reports through its tools). After a report closes, the chat goes on in its conversation until the next
report opens; before the class's first report, the teacher chats on the class's thread.

The report's remaining steps are added to the system prompt on every model call (steps_middleware), so the agent
never has to remember where it was. Write tools stop for the teacher's approval (LangGraph interrupt).
"""
from __future__ import annotations

from deepagents import create_deep_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.types import Command

from agentic import tracing
from agentic.analyst import engine
from agentic.analyst.report import Report
from agentic.analyst.tools import READ_TOOLS, WRITE_TOOLS, AnalystContext, build_tools
from agentic.summaries.safety import UNTRUSTED_NOTICE
from agentic.tuning import load_prompt

STUDENT_READER_PROMPT = "analyst/student_reader.v1"
NO_REPORT = "No open report: answer questions."
RECURSION_LIMIT = 60


def thread_id(teacher_id: str, classroom_id: str, report_id: object | None = None) -> str:
    """The conversation's checkpoint thread: the class's, or one report's. results.reset matches both forms."""
    base = f"{teacher_id}:{classroom_id}"
    return base if report_id is None else f"{base}:report:{report_id}"


def thread_report(store, classroom_id: str) -> Report | None:
    """The report whose conversation a chat turn joins: the open one, else the latest. A teacher who asks about the
    report just closed must reach the conversation that holds it (the analyst once denied what it had just said)."""
    report = store.get_open(classroom_id)
    if report is None:
        past = store.list(classroom_id)
        report = past[0] if past else None
    return report


def report_text(ctx: AnalystContext) -> str:
    """The part of the system prompt that says where the open report stands, or that there is none."""
    store = ctx.deps.store
    report = store.get_open(ctx.classroom_id)
    if report is None:
        past = store.list(ctx.classroom_id)
        if not past:
            return NO_REPORT
        last = past[0]
        return (f"{NO_REPORT} The latest report ({last.id}, on assignment {last.assignment_id}) is {last.status}. "
                "This conversation may be the one you had during it: what you said earlier in it stands. "
                "get_report gives its steps, notes and questions.")
    step = engine.current_step(store, report)
    text = (f"## Open report\nAssignment: {report.assignment_id} (the tools' default assignment_id)\n"
            + engine.remaining_steps_text(store, store.get(report.id)))
    if step is not None:
        text += f"\n\n## Current step: {step.title}\n{step.prompt_text}"
    return text


def steps_middleware(ctx: AnalystContext):
    @dynamic_prompt
    def analyst_steps(request: ModelRequest) -> str:
        return f"{request.system_prompt or ''}\n\n{report_text(ctx)}"

    return analyst_steps


def build_analyst(ctx: AnalystContext, model: BaseChatModel, checkpointer):
    prompts = ctx.deps.prompts_dir
    tools = build_tools(ctx)
    reader = {
        "name": "student-reader",
        "description": "Reads one student's overview, summaries, findings, trends and comments and returns a brief "
                       "of 150 words or fewer. Give it the student id and the assignment id.",
        "system_prompt": load_prompt(prompts, STUDENT_READER_PROMPT).replace("{notice}", UNTRUSTED_NOTICE),
        "tools": [t for t in tools if t.name in READ_TOOLS],
    }
    system = (ctx.deps.cfg.system_prompt.replace("{notice}", UNTRUSTED_NOTICE)
              + f"\n\nClass: {ctx.classroom_id}. Teacher: {ctx.teacher_id}.")
    return create_deep_agent(model=model, tools=tools, system_prompt=system, subagents=[reader],
                             interrupt_on={name: True for name in WRITE_TOOLS}, checkpointer=checkpointer,
                             middleware=[steps_middleware(ctx)])


def pending_confirmation(graph, cfg: dict) -> dict | None:
    """The write-tool call waiting for the teacher, if any: {id, tool, args, count}."""
    for intr in graph.get_state(cfg).interrupts:
        reqs = (intr.value or {}).get("action_requests") or []
        if reqs:
            return {"id": intr.id, "tool": reqs[0]["name"], "args": reqs[0]["args"], "count": len(reqs)}
    return None


def resume_command(pending: dict, decision: str, args: dict | None = None, message: str | None = None) -> Command:
    """The teacher's answer to a pending write. One decision covers every call in the interrupt; edit needs one."""
    if decision == "approve":
        return Command(resume={"decisions": [{"type": "approve"}] * pending["count"]})
    if decision == "reject":
        return Command(resume={"decisions": [{"type": "reject", **({"message": message} if message else {})}]
                               * pending["count"]})
    if decision != "edit" or pending["count"] != 1 or args is None:
        raise ValueError("edit needs args and a single pending action")
    return Command(resume={"decisions": [{"type": "edit", "edited_action": {"name": pending["tool"], "args": args}}]})


def trace_scope(cfg: dict):
    """Wrap one turn's invoke in this, so Langfuse files every observation under the conversation's session."""
    meta = cfg["metadata"]
    session = meta["langfuse_session_id"]
    return tracing.attributes(session_id=session, user_id=session.split(":")[0],
                              metadata={k: v for k, v in meta.items() if k != "langfuse_session_id"},
                              trace_name="analyst-turn")


def run_config(teacher_id: str, classroom_id: str, report: Report | None, step: str | None = None) -> dict:
    """LangGraph run config for one chat turn: the report's thread (thread_report picks it; None: the class's),
    Langfuse callbacks and trace metadata. The Langfuse session is the class's, so every report's turns group together."""
    tid = thread_id(teacher_id, classroom_id)
    return {
        "configurable": {"thread_id": thread_id(teacher_id, classroom_id, report.id if report else None)},
        "recursion_limit": RECURSION_LIMIT,
        "callbacks": tracing.langchain_callbacks(),
        "metadata": {"langfuse_session_id": tid, "classroom": classroom_id,
                     "assignment": report.assignment_id if report else None,
                     "report_id": str(report.id) if report else None, "step": step,
                     "config_hash": report.config_hash if report else None},
    }
