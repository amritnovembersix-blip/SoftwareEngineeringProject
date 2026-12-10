"""A scripted semester for the class analyst: one or more synthetic students and one synthetic teacher.

For each assignment in order: each student comments on the released summary of the previous assignment, the
assignment is reviewed and the class analyzed (which writes baseline overviews and opens the report), then a
simulated teacher (an LLM with a persona) talks the report through with the analyst until it closes or the turn
budget runs out or the teacher leaves (then it closes as incomplete, as a stale report would). The transcript is written as Markdown to the reports folder.

Synthetic data only: the transcript can quote the student's synthetic work.
"""
from __future__ import annotations

import json
import tomllib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import BaseModel

from agentic.analyst import agent, engine, lifecycle
from agentic.analyst.tools import AnalystContext
from agentic.llm.base import ChatModel
from agentic.summaries.models import CommentRow
from agentic_lab.config import LAB_ROOT, SYNTHETIC_DIR

PROMPTS = LAB_ROOT / "prompts"
PROFILES = SYNTHETIC_DIR / "analyst_sim" / "profiles.toml"
TEACHER_OPENER = "I have a few minutes. What's in the new report?"


class TeacherTurn(BaseModel):
    message: str | None = None
    decision: Literal["approve", "edit", "reject"] | None = None
    leaving: bool = False  # going to check something outside the chat: the analyst replies once, then the chat ends


class StudentComment(BaseModel):
    comment: str | None = None


@dataclass(frozen=True)
class TeacherProfile:
    persona: str
    plans: str
    approves: str


def _template(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")


class SimTeacher:
    def __init__(self, chat: ChatModel, profile: TeacherProfile):
        self.chat, self.profile = chat, profile
        self.system = _template("sim_teacher.v1").format(persona=profile.persona, plans=profile.plans,
                                                         approves=profile.approves)

    def reply(self, transcript: list[dict], pending: dict | None) -> TeacherTurn:
        lines = [f"{t['role']}: {t['text']}" for t in transcript[-12:]]
        user = "Conversation so far:\n" + ("\n".join(lines) or "(nothing yet)")
        if pending:
            user += (f"\n\nPENDING write for your decision: {pending['tool']} "
                     f"{json.dumps(pending['args'], default=str)}")
        else:
            user += "\n\nNothing is pending: reply to the analyst."
        turn, _ = self.chat.complete(self.system, user, TeacherTurn)
        return turn


class SimStudent:
    def __init__(self, chat: ChatModel, persona: str, engagement_note: str | None = None):
        self.chat = chat
        self.system = _template("sim_student.v1").format(persona=persona,
                                                         engagement_note=engagement_note or "nothing in particular")

    def comment(self, summary_body: str, assignment_id: str) -> str | None:
        out, _ = self.chat.complete(self.system, f"Your summary for {assignment_id}:\n{summary_body}",
                                    StudentComment)
        return (out.comment or "").strip() or None


class RuleAnalystModel(BaseChatModel):
    """A stand-in analyst that follows the report by rule (tests and the no-key demo): it checks the status, then
    covers the next student, completes the step or asks to close, and says what happened."""

    model_name: str = "rule-analyst"

    @property
    def _llm_type(self) -> str:
        return "rule-analyst"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "RuleAnalystModel":
        return self

    @staticmethod
    def _call(name: str, args: dict) -> AIMessage:
        return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call-{uuid.uuid4().hex[:8]}"}])

    def _next(self, last: BaseMessage) -> AIMessage:
        if isinstance(last, HumanMessage):
            return self._call("get_report_status", {})
        if isinstance(last, ToolMessage) and last.name == "get_report_status":
            try:
                status = json.loads(last.content)
            except (TypeError, ValueError):
                return AIMessage(content="I could not read the report status.")
            if not status.get("open"):
                return AIMessage(content="There is no open report. Ask me anything about the class.")
            step = status.get("current_step")
            if step == "close_out":
                return self._call("close_report", {})
            if status.get("to_cover"):
                return self._call("mark_student", {"student_id": status["to_cover"][0], "status": "discussed",
                                                   "note": "talked it over with the teacher"})
            return self._call("complete_step", {"step_id": step})
        if isinstance(last, ToolMessage):
            return AIMessage(content=f"{last.name}: {str(last.content)[:200]}")
        return AIMessage(content="Go on.")

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next(messages[-1]))])


@dataclass
class Scenario:
    ctx: AnalystContext
    graph: Any
    review: Callable[[str], str]  # review + analyze + after-analysis of one assignment; returns its SASS id
    teacher: SimTeacher
    students: dict[str, SimStudent]  # student id -> its simulated student, in transcript order
    prompt_sizes: list[list[int]] = field(default_factory=list)  # per report: each analyst call's prompt tokens


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _student_comment(sc: Scenario, student_id: str, assignment_id: str, lines: list[str]) -> None:
    deps, who = sc.ctx.deps, student_id[:8]
    rows = [r for r in deps.summaries.student_summaries(sc.ctx.classroom_id, assignment_id)
            if r.student_id == student_id and r.released_at is not None]
    if not rows:
        lines.append(f"_No released summary of {assignment_id} for {who}; no student comment._\n")
        return
    teacher = deps.summaries.teacher_summary_for(rows[-1].submission_id)
    notes = [c.body for c in deps.summaries.comments_on("assignment_summary", teacher.id)
             if c.for_student] if teacher else []
    lines.append(f"_Teacher instructions for {who} on {assignment_id}:_ {' | '.join(notes) or 'none'}\n")
    lines.append(f"_Summary {who} received for {assignment_id}:_ {rows[-1].body}\n")
    text = sc.students[student_id].comment(rows[-1].body, assignment_id)
    if text is None:
        lines.append(f"_Student {who} left no comment on {assignment_id}._\n")
        return
    deps.summaries.add_comment(CommentRow(target_type="assignment_summary", target_id=rows[-1].id,
                                          author_role="student", author_id=student_id, body=text,
                                          created_at=_now()))
    lines.append(f"**student {who} (on {assignment_id}):** {text}\n")


def _overviews(sc: Scenario, when: str, lines: list[str]) -> None:
    for sid in sc.students:
        overview = sc.ctx.deps.summaries.latest_overview(sid, sc.ctx.classroom_id)
        if overview is not None:
            lines.append(f"_Overview of {sid[:8]} {when} the report ({overview.source}):_ {overview.body}\n")


STALL_TURNS = 4  # teacher turns in a row with no tool call or approval before the sim ends a report
PRICE_TIER = 100_000  # Haiku 5.5 bills input and output at 5x once a prompt passes this many tokens


def prompt_sizes(messages: list[BaseMessage]) -> list[int]:
    """Each analyst model call's whole prompt in tokens (cache reads and writes included), from its reply."""
    return [m.usage_metadata["input_tokens"] for m in messages
            if isinstance(m, AIMessage) and m.usage_metadata and m.usage_metadata.get("input_tokens")]


def prompt_line(sizes: list[int]) -> str:
    if not sizes:
        return "_Analyst prompt size: not reported by the model._\n"
    over = sum(n > PRICE_TIER for n in sizes)
    return (f"_Analyst prompt size: largest {max(sizes):,} tokens, average {sum(sizes) // len(sizes):,}, over "
            f"{len(sizes)} model calls; {over} above the 100K price tier._\n")


def drive_report(sc: Scenario, max_turns: int, lines: list[str]) -> str:
    """Talks the open report through. Returns how it closed: closed, incomplete, or none (no report)."""
    ctx, store, cid = sc.ctx, sc.ctx.deps.store, sc.ctx.classroom_id
    report = store.get_open(cid)
    if report is None:
        lines.append("_No report opened._\n")
        return "none"
    transcript: list[dict] = []
    thread = agent.run_config(ctx.teacher_id, cid, report, None)
    seen = len((sc.graph.get_state(thread).values or {}).get("messages", []))  # earlier reports' messages
    payload: Any = {"messages": [HumanMessage(TEACHER_OPENER)]}
    lines.append(f"**teacher:** {TEACHER_OPENER}\n")
    turns = stalled = 0
    leaving = False
    tools_seen = sum(isinstance(m, ToolMessage) for m in (sc.graph.get_state(thread).values or {}).get("messages", []))
    while turns < max_turns and store.get(report.id).status == "open":
        turns += 1
        if isinstance(payload, dict):
            engine.note_teacher_message(store, report.id)
            transcript.append({"role": "teacher", "text": payload["messages"][0].content})
        step = engine.current_step(store, store.get(report.id))
        cfg = agent.run_config(ctx.teacher_id, cid, store.get(report.id), step.id if step else None)
        with agent.trace_scope(cfg):
            out = sc.graph.invoke(payload, cfg)
        last = out["messages"][-1] if out.get("messages") else None
        if isinstance(last, AIMessage) and last.text:
            lines.append(f"**analyst:** {last.text}\n")
            transcript.append({"role": "analyst", "text": last.text})
            if store.get(report.id).status == "open":
                engine.note_agent_reply(store, report.id)
        elif isinstance(last, AIMessage) and not last.tool_calls:
            stop = (last.response_metadata or {}).get("stop_reason", "unknown")
            lines.append(f"_The analyst gave no reply (stop reason: {stop})._\n")
        if store.get(report.id).status != "open":
            break
        pending = agent.pending_confirmation(sc.graph, cfg)
        if leaving and not pending:  # the analyst had its reply (and any close card was decided)
            lines.append("_The teacher leaves to check something outside the chat._\n")
            break
        tools_now = sum(isinstance(m, ToolMessage) for m in out.get("messages", []))
        stalled = 0 if pending or tools_now > tools_seen else stalled + 1
        tools_seen = tools_now
        if stalled >= STALL_TURNS:
            lines.append(f"_No progress in {STALL_TURNS} turns (no tool call or approval); the sim ends this report._\n")
            break
        turn = sc.teacher.reply(transcript, pending)
        leaving = leaving or (turn.leaving and not pending)
        if pending:
            decision = turn.decision if turn.decision in ("approve", "reject") else "reject"  # edit: ask to redo
            lines.append(f"_teacher {decision}s {pending['tool']}{': ' + turn.message if turn.message else ''}_\n")
            # The teacher reads only `transcript`: without this line it forgets the cards it decided.
            transcript.append({"role": "teacher", "text": f"[You {decision.rstrip('e')}ed the {pending['tool']} card"
                                                          f"{': ' + turn.message if turn.message else ''}]"})
            payload = agent.resume_command(pending, decision, message=turn.message)
        elif turn.message is None:
            lines.append("_The teacher leaves the chat._\n")
            break
        else:
            lines.append(f"**teacher:** {turn.message}\n")
            payload = {"messages": [HumanMessage(turn.message)]}
    if store.get(report.id).status == "open":
        lifecycle.close_incomplete(sc.ctx.deps, report.id, _now())
    status = store.get(report.id).status
    lines.append(f"Report closed ({status}) after {turns} turns.\n")
    sizes = prompt_sizes((sc.graph.get_state(thread).values or {}).get("messages", [])[seen:])
    sc.prompt_sizes.append(sizes)
    lines.append(prompt_line(sizes))
    return status


def run_scenario(sc: Scenario, assignments: list[str], max_turns: int, reports_dir: Path) -> Path:
    lines = [f"# Analyst scenario: class {sc.ctx.classroom_id}, students {', '.join(s[:8] for s in sc.students)}\n",
             f"_{_now():%Y-%m-%d %H:%M} UTC, {len(assignments)} assignments, at most {max_turns} turns each._\n"]
    previous = None
    try:
        for assignment_id in assignments:
            lines.append(f"\n## {assignment_id}\n")
            if previous is not None:
                for sid in sc.students:
                    _student_comment(sc, sid, previous, lines)
            db_assignment = sc.review(assignment_id)
            _overviews(sc, "before", lines)
            drive_report(sc, max_turns, lines)
            _overviews(sc, "after", lines)
            previous = db_assignment
    except Exception as err:
        lines.append(f"\n_Stopped by {type(err).__name__}._\n")  # class only: a message may quote student text
        raise
    finally:
        lines.append("\n## Analyst prompt check\n")
        lines.append("Each report is its own conversation, so a prompt grows only within its report. Above "
                     f"{PRICE_TIER:,} tokens a call bills at 5x.\n")
        for aid, sizes in zip(assignments, sc.prompt_sizes):
            lines.append(f"- {aid}: " + prompt_line(sizes).strip("_\n"))
        reports_dir.mkdir(parents=True, exist_ok=True)
        path = reports_dir / f"analyst-sim-{_now():%Y%m%dT%H%M%S%f}.md"
        path.write_text("\n".join(lines), encoding="utf-8")
    return path


def live_run(s, course: str, prefixes: list[str], n_assignments: int, max_turns: int,
             source: Literal["review", "answer-key"] = "review") -> Path:
    """The scenario on Postgres with real models: reviews through `python -m agentic review --persist` (or, with
    source answer-key, the planted findings plus a real teacher summary) and `analyze` (which writes the baseline
    overviews and opens the report). No prefixes: every student on the roster. Needs a scratch database."""
    import os
    from urllib.parse import urlparse

    from agentic import dataset, wiring
    from agentic.__main__ import main as agentic_main
    from agentic.coursedata import CourseDir, lms_assignment_id

    if urlparse(s.database_url_local).port in (5441, 5442):
        raise ValueError("analyst-sim writes reviews and reports: point DATABASE_URL_LOCAL at a scratch database")
    os.environ.setdefault("DATA_DIR", str(s.data_dir))
    os.environ.setdefault("LMS_SOURCE", "coursedir")
    cd = CourseDir(s.data_dir, course)
    prefixes = prefixes or [r.student_hash[:8] for r in cd.roster()]
    students = {prefix: cd.resolve_student(prefix) for prefix in prefixes}
    if len(set(students.values())) != len(students):
        raise ValueError("two --student prefixes name the same student")
    files = [a.id for a in cd.assignments()][:n_assignments]

    def classroom() -> str | None:
        reader = wiring.build_analytics_reader(s)
        try:
            return reader.classroom_for_course(dataset.course_id(course))
        finally:
            reader.close()

    if classroom() is None and agentic_main(["seed-demo", "--classroom", course]) != 0:
        raise RuntimeError("seed-demo failed")
    classroom_id = classroom()

    chat = wiring.build_chat(s)

    def answer_key(file_id: str) -> None:
        from agentic.analyst.data import PostgresClassData
        from agentic.tuning import load_prompt

        from agentic_lab import answer_key_source as aks

        results = aks.answer_key_results(s.data_dir, s.config_dir, course, file_id, set(students.values()))
        with wiring.connect(s) as conn:
            meanings = PostgresClassData(conn).describe(sorted({f.standard_code for r in results
                                                                for f in r.findings}))
        template, lms = load_prompt(s.prompts_dir, aks.SUMMARY_PROMPT), wiring.build_lms(s, course)
        writer = wiring.build_results_writer(s)
        try:
            for r in results:
                r = aks.with_summary(aks.as_teacher_review(r, meanings), chat, template, aks.submission_text(lms, r))
                writer.save(r, trigger="manual")
        finally:
            getattr(writer, "close", lambda: None)()

    def review(file_id: str) -> str:
        if source == "answer-key":
            answer_key(file_id)
        for prefix in prefixes if source == "review" else []:
            if agentic_main(["review", "--course", course, "--assignment", file_id, "--student", prefix,
                             "--persist"]) != 0:
                raise RuntimeError(f"review of {file_id} failed")
        if agentic_main(["analyze", "--classroom", course]) != 0:
            raise RuntimeError("analyze failed")
        with wiring.connect(s) as conn:
            return conn.execute("SELECT id FROM assignment WHERE lms_assignment_id = %s",
                                (lms_assignment_id(file_id, course),)).fetchone()[0]

    teacher_profile, _ = load_profiles()
    sims = {sid: SimStudent(chat, **load_profiles(student_prefix=prefix)[1]) for prefix, sid in students.items()}
    with wiring.analyst_session(s, classroom_id) as (deps, lms, saver, model):
        ctx = AnalystContext(classroom_id=classroom_id, teacher_id=deps.data.teacher_of(classroom_id), deps=deps,
                             lms=lms)
        sc = Scenario(ctx=ctx, graph=agent.build_analyst(ctx, model, saver), review=review,
                      teacher=SimTeacher(chat, teacher_profile), students=sims)
        return run_scenario(sc, files, max_turns, s.reports_dir)


def load_profiles(path: Path = PROFILES, student_prefix: str = "default") -> tuple[TeacherProfile, dict]:
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    students = raw.get("student", {})
    student = students.get(student_prefix) or students.get("default", {})
    return TeacherProfile(**raw["teacher"]), student
