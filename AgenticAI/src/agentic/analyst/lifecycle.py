"""When a class report opens, grows, goes stale and closes. Code decides; the analyst never opens or closes one alone."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

from agentic.analyst import engine
from agentic.analyst.config import AnalystConfig
from agentic.analyst.data import ClassData
from agentic.analyst.report import Report, ReportStore
from agentic.llm.base import ChatModel
from agentic.summaries.models import OverviewRow
from agentic.summaries.overview import SummaryConfig
from agentic.summaries.store import SummaryStore
from agentic.summaries.student import write_student_summaries

CARRIED_ANSWER = "carried to the next report"


@dataclass
class Deps:
    store: ReportStore
    summaries: SummaryStore
    data: ClassData
    chat: ChatModel
    cfg: AnalystConfig
    summary_cfg: SummaryConfig
    prompts_dir: Path


def _since(deps: Deps, classroom_id: str, before: UUID | None = None) -> datetime | None:
    """When the previous report filled its lists (it opened): student comments after that are new for the next one,
    including those written while it was open."""
    past = [r for r in deps.store.list(classroom_id) if r.id != before and r.status != "open"]
    return past[0].opened_at if past else None


def _fill_lists(deps: Deps, report: Report) -> None:
    cid = report.classroom_id
    flagged = deps.data.flagged_students(cid, report.assignment_id, deps.cfg.flag_min_confidence)
    deps.store.set_students(report.id, "flagged", flagged)
    since = _since(deps, cid, before=report.id)
    commenters = sorted({c.author_id for c in deps.summaries.student_comments_since(cid, since)})
    deps.store.set_students(report.id, "commenter", commenters)


def on_analysis(deps: Deps, classroom_id: str, now: datetime) -> Report | None:
    """After a class analysis: open, extend or replace the class's report. Returns the open report, or None."""
    latest = deps.data.latest_reviewed_assignment(classroom_id)
    if latest is None:
        return None
    assignment_id, reviewed_at = latest
    current = deps.store.get_open(classroom_id)
    if current is not None and current.assignment_id == assignment_id:
        _fill_lists(deps, current)
        return deps.store.get(current.id)
    if current is None:
        past = [r for r in deps.store.list(classroom_id) if r.assignment_id == assignment_id]
        if past and past[0].opened_at >= reviewed_at:
            return None  # this review already had its report
    return _replace(deps, classroom_id, assignment_id, current, now)


def start_report(deps: Deps, classroom_id: str, assignment_id: str, now: datetime) -> Report:
    """The teacher's "Review class": a report on the assignment now. Raises ValueError when one is already open
    for it; a report open on another assignment closes incomplete and carries over."""
    current = deps.store.get_open(classroom_id)
    if current is not None and current.assignment_id == assignment_id:
        raise ValueError("a report is already open for this assignment")
    return _replace(deps, classroom_id, assignment_id, current, now)


def _replace(deps: Deps, classroom_id: str, assignment_id: str, current: Report | None, now: datetime) -> Report:
    if current is not None:
        close_incomplete(deps, current.id, now)
    report = deps.store.open(classroom_id, assignment_id, deps.data.teacher_of(classroom_id),
                             engine.snapshot(deps.cfg), deps.cfg.config_hash,
                             current.id if current else None, now)
    if current is not None:
        for name in ("flagged", "commenter"):
            left = [x.student_id for x in deps.store.students(current.id, name) if x.status == "pending"]
            deps.store.set_students(report.id, name, left)
        for q in deps.store.questions(current.id):
            if q.status == "open":
                deps.store.add_question(report.id, q.student_id, q.question, q.reason)
                deps.store.resolve_question(q.id, "dismissed", CARRIED_ANSWER)
    _fill_lists(deps, report)
    return deps.store.get(report.id)


def close_if_stale(deps: Deps, classroom_id: str, now: datetime) -> bool:
    report = deps.store.get_open(classroom_id)
    if report is None or now - report.opened_at < timedelta(days=deps.cfg.report_stale_days):
        return False
    close_incomplete(deps, report.id, now)
    return True


def _save_drafts(deps: Deps, report: Report, source: str) -> None:
    for d in deps.store.drafts(report.id):
        prev = deps.summaries.latest_overview(d.student_id, report.classroom_id)
        deps.summaries.add_overview(OverviewRow(
            student_id=d.student_id, classroom_id=report.classroom_id, body=d.draft_body,
            citations=d.draft_citations or [], source=source, mode=d.draft_mode or "rewrite",
            based_on_id=prev.id if prev else None, report_id=report.id))
        deps.store.clear_draft(report.id, d.student_id)


def _release(deps: Deps, report: Report, now: datetime) -> None:
    write_student_summaries(deps.chat, deps.summaries, report.classroom_id, report.assignment_id,
                            deps.summary_cfg, deps.prompts_dir, now, findings=deps.data.findings,
                            describe=deps.data.describe, max_instructions=deps.cfg.instructions_per_student)


def close_incomplete(deps: Deps, report_id: UUID, now: datetime) -> None:
    """Saves unreviewed drafts as `not_reviewed`, releases student summaries, skips unfinished steps."""
    report = deps.store.get(report_id)
    if report is None or report.status != "open":
        return
    _save_drafts(deps, report, "not_reviewed")
    _release(deps, report, now)
    for step in report.steps:
        if step.status in ("pending", "current"):
            step.status = "skipped"
    deps.store.save_steps(report)
    deps.store.set_status(report_id, "incomplete", now)


def close_complete(deps: Deps, report_id: UUID, now: datetime) -> None:
    """The teacher approved close-out: student summaries are released. Overviews the teacher approved were saved by
    save_overviews; any draft left was never shown in an approval, so it is saved as `not_reviewed`."""
    report = deps.store.get(report_id)
    if report is None or report.status != "open":
        return
    _save_drafts(deps, report, "not_reviewed")
    _release(deps, report, now)
    engine.mark_close_out_done(deps.store, deps.store.get(report_id))
    deps.store.set_status(report_id, "closed", now)
