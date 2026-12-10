"""AI summaries for the fill-demo data (spec 2026-12-08). fill-demo saves answer-key reviews with no model calls, so
they have no summaries; this writes the teacher's assignment summaries, the baseline overviews and the released student
summaries a real review run would have left. Lab only: it rebuilds the answer-key results instead of reading reviews
back from Postgres. Essay text stays in memory; nothing here prints or logs it, or the model's output."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from agentic import dataset, wiring
from agentic.config import Settings
from agentic.coursedata import CourseDir, SubmissionRow
from agentic.llm.base import ChatModel, model_label
from agentic.models import Finding, ReviewResult
from agentic.summaries.assignment import SUMMARY_PROMPT, summarize_assignment
from agentic.summaries.models import AssignmentSummaryRow
from agentic.summaries.safety import body_of, citations_of
from agentic.tuning import load_conditions, load_prompt
from agentic_lab.fill_demo import VERSIONS, demo_results
from agentic_lab.synth.families import load_families

log = logging.getLogger(__name__)
DEMO_PREFIX = "Demo data, not a real review: "
DEMO_REASON_PREFIX = "Demo data: "


@dataclass(frozen=True)
class BackfillCounts:
    pending: int
    written: int
    empty: int
    failed: int
    overviews: int
    released: int


def submission_text(row: SubmissionRow, submission_type: str) -> str | None:
    """What the review graph would send the summary model: none for multiple choice."""
    if submission_type == "multiple_choice":
        return None
    if row.paragraphs is not None:
        return "\n\n".join(row.paragraphs)
    return "\n\n".join(a.text for a in row.answers or [] if a.text)


def for_prompt(findings: list[Finding], descriptions: dict[str, str]) -> list[Finding]:
    """What a real reviewer's finding would tell the summary model. fill-demo's findings all share one generic label
    and made-up segment numbers, so the model guessed what each code meant. Each finding instead carries its
    standard's text and the observation reason fill-demo wrote, and no segments."""
    out = []
    for f in findings:
        seen = (f.reasons[0] if f.reasons else "").removeprefix(DEMO_REASON_PREFIX)
        desc = descriptions.get(f.standard_code)
        summary = " ".join(p for p in (f"Standard: {desc}" if desc else "", f"Observed: {seen}" if seen else "") if p)
        out.append(f.model_copy(update={"summary": summary or f.summary.removeprefix(DEMO_PREFIX), "paragraphs": []}))
    return out


@dataclass(frozen=True)
class _Job:
    result: ReviewResult
    submission_id: str  # submission.id (uuid as text)
    student_id: str
    classroom_id: str
    assignment_id: str
    text: str | None


def _pending(conn, s: Settings, through_week: int) -> list[_Job]:
    families = load_families(Path(s.data_dir) / "skill_families.json")
    conditions = load_conditions(s.config_dir)
    jobs = []
    for v in VERSIONS:
        cd = CourseDir(s.data_dir, v)
        rows = {r.submission_id: r for a in cd.assignments() for r in cd.submissions(a.id)}
        for r in demo_results(s.data_dir, v, through_week, families, conditions):
            ref = r.submission_ref
            hit = conn.execute(
                "SELECT s.id::text, s.student_id, a.classroom_id, s.assignment_id FROM submission s "
                "JOIN assignment a ON a.id = s.assignment_id WHERE s.lms_submission_id = %s AND s.attempt = %s "
                "AND NOT EXISTS (SELECT 1 FROM assignment_summary x WHERE x.submission_id = s.id "
                "AND x.audience = 'teacher')", (ref.submission_id, ref.attempt)).fetchone()
            if hit is None:  # not saved (reset-reviews) or already summarized
                continue
            jobs.append(_Job(r, *hit, text=submission_text(rows[ref.submission_id], r.submission_type)))
    return jobs


def _classrooms(conn) -> list[str]:
    return [conn.execute("SELECT id FROM classroom WHERE lms_course_id = %s", (dataset.course_id(v),)).fetchone()[0]
            for v in VERSIONS]


def _release_past(s: Settings, conn, chat: ChatModel, classroom_id: str) -> int:
    """Student summaries for every reviewed assignment except the open report's, as if each report was skipped."""
    from agentic.analyst.data import PostgresClassData
    from agentic.summaries.overview import load_summary_config
    from agentic.summaries.store import PostgresSummaryStore
    from agentic.summaries.student import write_student_summaries

    open_row = conn.execute("SELECT assignment_id FROM class_report WHERE classroom_id = %s AND status = 'open'",
                            (classroom_id,)).fetchone()
    held = open_row[0] if open_row else None
    assignments = [r[0] for r in conn.execute(
        "SELECT DISTINCT a.id FROM assignment a JOIN submission s ON s.assignment_id = a.id "
        "WHERE a.classroom_id = %s ORDER BY a.id", (classroom_id,))]
    data, store, cfg = PostgresClassData(conn), PostgresSummaryStore(conn), load_summary_config(s.config_dir)
    released = 0
    for aid in assignments:
        if aid == held:
            continue
        with conn.transaction():
            released += write_student_summaries(chat, store, classroom_id, aid, cfg, s.prompts_dir,
                                                datetime.now(timezone.utc), findings=data.findings,
                                                describe=data.describe)
    return released


def backfill(s: Settings, through_week: int = 11, workers: int = 4, dry_run: bool = False,
             chat: ChatModel | None = None) -> BackfillCounts:
    from agentic.summaries.store import PostgresSummaryStore

    conn = wiring.connect(s)
    try:
        jobs = _pending(conn, s, through_week)
        if dry_run:
            return BackfillCounts(len(jobs), 0, 0, 0, 0, 0)
        chat = chat or wiring.build_chat(s)
        template = load_prompt(s.prompts_dir, SUMMARY_PROMPT)
        store, label = PostgresSummaryStore(conn), model_label(chat)
        descriptions = dict(conn.execute("SELECT code, description FROM standard").fetchall())
        written = empty = failed = 0

        def run(job: _Job):
            r = job.result
            findings = for_prompt(r.findings, descriptions)
            return summarize_assignment(chat, template, r.submission_type, findings, r.verdicts, job.text)[0]

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(run, j): j for j in jobs}
            for n, fut in enumerate(as_completed(futures), 1):
                job = futures[fut]
                try:
                    draft = fut.result()
                except Exception as err:  # noqa: BLE001 - class only: a message may quote the essay
                    log.warning("summary failed (%s); rerun to retry", type(err).__name__)
                    failed += 1
                    continue
                if not draft.claims:
                    empty += 1
                    continue
                with conn.transaction():
                    store.add_assignment_summary(AssignmentSummaryRow(
                        submission_id=job.submission_id, student_id=job.student_id, classroom_id=job.classroom_id,
                        assignment_id=job.assignment_id, audience="teacher", body=body_of(draft),
                        citations=citations_of(draft), injection_suspected=draft.injection_suspected,
                        injection_segment=draft.injection_segment, prompt_version=SUMMARY_PROMPT, model=label))
                written += 1
                if n % 25 == 0:
                    print(f"  summaries {n}/{len(jobs)}", flush=True)
        overviews = released = 0
        for cid in _classrooms(conn):
            overviews += wiring.after_analysis(s, cid).get("overviews", 0)
            released += _release_past(s, conn, chat, cid)
        return BackfillCounts(len(jobs), written, empty, failed, overviews, released)
    finally:
        conn.close()
