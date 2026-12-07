"""The student's (and parent's) AI summary of one reviewed assignment, written from the teacher's summary and the
teacher's instructions for the student, and released when the class report closes."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from agentic.llm.base import ChatModel, model_label
from agentic.summaries.models import AssignmentSummaryRow
from agentic.summaries.overview import SummaryConfig
from agentic.summaries.safety import UNTRUSTED_NOTICE, SummaryDraft, body_of, citations_of, filter_claims
from agentic.summaries.store import SummaryStore
from agentic.tuning import load_prompt

log = logging.getLogger(__name__)


def _latest_per_submission(rows: list[AssignmentSummaryRow]) -> list[AssignmentSummaryRow]:
    latest: dict = {}
    for r in rows:  # oldest first, so a later row wins
        latest[r.submission_id] = r
    return list(latest.values())


FindingsReader = Callable[[str, str, str], list[dict]]  # (classroom, student, assignment) -> findings with stance
OVERRULED = ("disagree", "dismiss")


def _growth_and_overruled(rows: list[dict]) -> tuple[list[str], list[str]]:
    """The codes still standing as growth areas, and those whose every finding the teacher overruled."""
    growth = sorted({r["code"] for r in rows if r.get("stance") not in OVERRULED})
    return growth, sorted({r["code"] for r in rows if r.get("stance") in OVERRULED} - set(growth))


def write_student_summaries(chat: ChatModel, store: SummaryStore, classroom_id: str, assignment_id: str,
                            cfg: SummaryConfig, prompts_dir: Path, now: datetime,
                            findings: FindingsReader | None = None,
                            describe: Callable[[list[str]], dict[str, str]] | None = None,
                            max_instructions: int | None = None) -> int:
    """One student summary per reviewed submission of the assignment that has none yet, then releases every
    unreleased one. Returns how many were released. A finding the teacher overruled never reaches the student.
    max_instructions: follow only the newest this many of the teacher's instructions (a replacement supersedes)."""
    done = {r.submission_id for r in store.student_summaries(classroom_id, assignment_id)}
    template = load_prompt(prompts_dir, cfg.student_prompt)
    system = template.replace("{notice}", UNTRUSTED_NOTICE)
    for teacher in _latest_per_submission(store.teacher_summaries_for_assignment(classroom_id, assignment_id)):
        if teacher.submission_id in done or not teacher.body.strip():
            continue
        notes = [c.body for c in store.comments_on("assignment_summary", teacher.id) if c.for_student]
        notes = notes[-max_instructions:] if max_instructions else notes
        growth, overruled = _growth_and_overruled(findings(classroom_id, teacher.student_id, assignment_id)
                                                  if findings else [])
        meanings = describe(sorted(set(teacher.citations) | set(growth))) if describe else {}
        means = ("What the codes mean (a met code is a strength only in what it describes):\n"
                 + "".join(f"- {c}: {m}\n" for c, m in sorted(meanings.items())) + "\n") if meanings else ""
        user = (f"The teacher's summary (cites {', '.join(teacher.citations)}):\n{teacher.body}\n\n{means}"
                f"Growth areas from the review (the student still needs support here; never praise them or the work "
                f"behind them): {', '.join(growth) or 'none'}\n"
                f"Findings the teacher overruled (they were wrong or not worth acting on; never mention them): "
                f"{', '.join(overruled) or 'none'}\n\n"
                "The teacher's instructions for this student's summary, oldest first (follow these; a later one "
                "replaces an earlier one it conflicts with):\n"
                + ("\n".join(f"- {n}" for n in notes) if notes else "- none"))
        draft, _ = chat.complete(system, user, SummaryDraft)
        draft = filter_claims(draft, set(teacher.citations) - set(overruled))
        if not draft.claims:  # nothing usable: release nothing rather than an empty summary (rewritten next close)
            log.warning("student summary had no usable claim; none saved")
            continue
        store.add_assignment_summary(AssignmentSummaryRow(
            submission_id=teacher.submission_id, student_id=teacher.student_id, classroom_id=classroom_id,
            assignment_id=assignment_id, audience="student", body=body_of(draft), citations=citations_of(draft),
            based_on_id=teacher.id, prompt_version=cfg.student_prompt, model=model_label(chat)))
    return store.release_student_summaries(classroom_id, assignment_id, now)
