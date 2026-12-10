"""The report's step engine: which step is current and whether it is done. Code decides; the model only asks."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from agentic.analyst.config import CLOSE_OUT, AnalystConfig
from agentic.analyst.report import Report, ReportStore, StepState

LIST_OF_STEP = {"flagged": "flagged", "commenters": "commenter"}  # step student_list -> report list


@dataclass(frozen=True)
class ReportFacts:
    has_flagged_students: bool
    has_student_comments: bool
    has_open_questions: bool


@dataclass(frozen=True)
class StepResult:
    ok: bool
    reason: str


def snapshot(cfg: AnalystConfig) -> list[StepState]:
    return [StepState(id=s.id, title=s.title, prompt=s.prompt, when=s.when, done_when=s.done_when,
                      student_list=s.student_list, prompt_text=s.prompt_text) for s in cfg.steps]


def facts(store: ReportStore, report: Report) -> ReportFacts:
    rows = store.students(report.id)
    return ReportFacts(has_flagged_students=any(r.list == "flagged" for r in rows),
                       has_student_comments=any(r.list == "commenter" for r in rows),
                       has_open_questions=any(q.status == "open" for q in store.questions(report.id)))


def _holds(when: str, f: ReportFacts) -> bool:
    return when == "always" or getattr(f, when)


def current_step(store: ReportStore, report: Report) -> StepState | None:
    """The step the report is on. Pending steps whose condition is false when reached become `excluded`."""
    if report.status != "open":
        return None
    f = facts(store, report)
    changed = False
    current = None
    for step in report.steps:
        if step.status in ("done", "skipped", "excluded"):
            continue
        if step.status == "pending" and not _holds(step.when, f):
            step.status, changed = "excluded", True
            continue
        if step.status == "pending":
            step.status, changed = "current", True
        current = step
        break
    if changed:
        store.save_steps(report)
    return current


def _pending(store: ReportStore, report: Report, step: StepState) -> list[str]:
    return [r.student_id for r in store.students(report.id, LIST_OF_STEP[step.student_list]) if r.status == "pending"]


def _rule(store: ReportStore, report: Report, step: StepState) -> StepResult:
    if step.done_when == "teacher_responded":
        return StepResult(step.teacher_replied, "ok" if step.teacher_replied else
                          "the teacher has not replied since you presented this step; ask and wait")
    if step.done_when == "all_students_covered":
        left = _pending(store, report, step)
        return StepResult(not left, "ok" if not left else
                          "still to discuss or skip: " + ", ".join(left))
    if step.done_when == "all_questions_resolved":
        left = [q.question for q in store.questions(report.id) if q.status == "open"]
        return StepResult(not left, "ok" if not left else "unresolved questions: " + "; ".join(left))
    return StepResult(False, "this step closes only through close_report, which the teacher approves")


def complete_step(store: ReportStore, report_id: UUID, step_id: str) -> StepResult:
    report = store.get(report_id)
    if report is None or report.status != "open":
        return StepResult(False, "no open report")
    current = current_step(store, report)
    if current is None or current.id != step_id:
        return StepResult(False, f"the current step is {current.id if current else 'none'}, not {step_id}")
    if step_id == CLOSE_OUT:
        return StepResult(False, "close_out ends through close_report, which the teacher approves")
    res = _rule(store, report, current)
    if not res.ok:
        return res
    current.status = "done"
    store.save_steps(report)
    nxt = current_step(store, report)
    return StepResult(True, f"done; next step: {nxt.title if nxt else 'none'}")


def mark_close_out_done(store: ReportStore, report: Report) -> None:
    for step in report.steps:
        if step.id == CLOSE_OUT:
            step.status = "done"
    store.save_steps(report)


def note_agent_reply(store: ReportStore, report_id: UUID) -> None:
    report = store.get(report_id)
    step = current_step(store, report) if report else None
    if step is not None and not step.agent_replied:
        step.agent_replied = True
        store.save_steps(report)


def note_teacher_message(store: ReportStore, report_id: UUID) -> None:
    """Counts only after the analyst has spoken in this step, so a greeting can't complete a step."""
    report = store.get(report_id)
    step = current_step(store, report) if report else None
    if step is not None and step.agent_replied and not step.teacher_replied:
        step.teacher_replied = True
        store.save_steps(report)


def remaining_steps_text(store: ReportStore, report: Report) -> str:
    current_step(store, report)  # brings statuses up to date
    lines = [f"Open report on assignment {report.assignment_id}. Steps:"]
    for n, step in enumerate(report.steps, 1):
        lines.append(f"{n}. [{step.status}] {step.title}")
        if step.student_list and step.status in ("pending", "current"):
            left = _pending(store, report, step)
            lines.append("   students still to cover: " + (", ".join(s[:8] for s in left) or "none"))
    return "\n".join(lines)
