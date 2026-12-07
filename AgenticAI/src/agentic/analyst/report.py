"""Target: where analyst reports, their student lists, drafts and questions are kept. Adapters: memory, Postgres."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel

StepStatus = Literal["pending", "current", "done", "skipped", "excluded"]
ListName = Literal["flagged", "commenter", "other"]


class StepState(BaseModel):
    id: str
    title: str
    prompt: str
    when: str
    done_when: str
    student_list: str | None = None
    prompt_text: str = ""
    status: StepStatus = "pending"
    agent_replied: bool = False  # the analyst has spoken since this step became current
    teacher_replied: bool = False  # ...and the teacher answered after that


class Report(BaseModel):
    id: UUID
    classroom_id: str
    assignment_id: str
    teacher_id: str
    status: Literal["open", "closed", "incomplete"]
    steps: list[StepState]
    config_hash: str
    carried_from: UUID | None = None
    opened_at: datetime
    closed_at: datetime | None = None


class ReportStudent(BaseModel):
    student_id: str
    list: ListName
    status: Literal["pending", "discussed", "skipped"] = "pending"
    note: str | None = None
    draft_body: str | None = None
    draft_mode: Literal["rewrite", "update"] | None = None
    draft_citations: list[str] | None = None


class Question(BaseModel):
    id: UUID
    student_id: str | None
    question: str
    reason: str
    status: Literal["open", "answered", "dismissed"] = "open"
    answer: str | None = None


class ReportStore(Protocol):
    def open(self, classroom_id: str, assignment_id: str, teacher_id: str, steps: list[StepState], config_hash: str,
             carried_from: UUID | None, now: datetime) -> Report: ...
    def get(self, report_id: UUID) -> Report | None: ...
    def get_open(self, classroom_id: str) -> Report | None: ...
    def list(self, classroom_id: str, student_id: str | None = None) -> list[Report]: ...
    def save_steps(self, report: Report) -> None: ...
    def set_status(self, report_id: UUID, status: str, closed_at: datetime | None) -> None: ...
    def set_students(self, report_id: UUID, list_name: ListName, student_ids: list[str]) -> None: ...
    def students(self, report_id: UUID, list_name: ListName | None = None) -> list[ReportStudent]: ...
    def mark_student(self, report_id: UUID, list_name: ListName, student_id: str, status: str,
                     note: str | None) -> bool: ...
    def student_notes(self, classroom_id: str, student_id: str) -> list[str]: ...  # "<assignment>: <note>", oldest first
    def set_draft(self, report_id: UUID, student_id: str, body: str, mode: str, citations: list[str]) -> None: ...
    def clear_draft(self, report_id: UUID, student_id: str) -> None: ...
    def drafts(self, report_id: UUID) -> list[ReportStudent]: ...
    def add_question(self, report_id: UUID, student_id: str | None, question: str, reason: str) -> UUID: ...
    def resolve_question(self, question_id: UUID, status: str, answer: str | None) -> bool: ...
    def questions(self, report_id: UUID) -> list[Question]: ...


def _one_per_student(rows: list[ReportStudent]) -> list[ReportStudent]:
    out: dict[str, ReportStudent] = {}
    for r in rows:
        if r.draft_body is not None and r.student_id not in out:
            out[r.student_id] = r
    return list(out.values())


class MemoryReportStore:
    def __init__(self):
        self.reports: dict[UUID, Report] = {}
        self.rows: dict[UUID, list[ReportStudent]] = {}
        self.qs: dict[UUID, tuple[UUID, Question]] = {}

    def open(self, classroom_id, assignment_id, teacher_id, steps, config_hash, carried_from, now):
        if self.get_open(classroom_id) is not None:
            raise ValueError("this class already has an open report")
        r = Report(id=uuid4(), classroom_id=classroom_id, assignment_id=assignment_id, teacher_id=teacher_id,
                   status="open", steps=[s.model_copy() for s in steps], config_hash=config_hash,
                   carried_from=carried_from, opened_at=now)
        self.reports[r.id], self.rows[r.id] = r, []
        return r.model_copy(deep=True)

    def get(self, report_id):
        r = self.reports.get(report_id)
        return r.model_copy(deep=True) if r else None

    def get_open(self, classroom_id):
        return next((r.model_copy(deep=True) for r in self.reports.values()
                     if r.classroom_id == classroom_id and r.status == "open"), None)

    def list(self, classroom_id, student_id=None):
        rs = [r for r in self.reports.values() if r.classroom_id == classroom_id and (
            student_id is None or any(x.student_id == student_id for x in self.rows[r.id]))]
        return [r.model_copy(deep=True) for r in sorted(rs, key=lambda r: r.opened_at, reverse=True)]

    def save_steps(self, report):
        self.reports[report.id].steps = [s.model_copy() for s in report.steps]

    def set_status(self, report_id, status, closed_at):
        self.reports[report_id].status, self.reports[report_id].closed_at = status, closed_at

    def set_students(self, report_id, list_name, student_ids):
        have = {x.student_id for x in self.rows[report_id] if x.list == list_name}
        self.rows[report_id] += [ReportStudent(student_id=s, list=list_name) for s in student_ids if s not in have]

    def students(self, report_id, list_name=None):
        return [x.model_copy() for x in self.rows[report_id] if list_name is None or x.list == list_name]

    def mark_student(self, report_id, list_name, student_id, status, note):
        hit = [x for x in self.rows[report_id] if x.list == list_name and x.student_id == student_id]
        for x in hit:
            x.status, x.note = status, note
        return bool(hit)

    def student_notes(self, classroom_id, student_id):
        reports = sorted((r for r in self.reports.values() if r.classroom_id == classroom_id),
                         key=lambda r: r.opened_at)
        return [f"{r.assignment_id}: {x.note}" for r in reports for x in self.rows[r.id]
                if x.student_id == student_id and x.note]

    def set_draft(self, report_id, student_id, body, mode, citations):
        hit = [x for x in self.rows[report_id] if x.student_id == student_id]
        if not hit:
            hit = [ReportStudent(student_id=student_id, list="other", status="discussed")]
            self.rows[report_id] += hit
        for x in hit:
            x.draft_body, x.draft_mode, x.draft_citations = body, mode, list(citations)

    def clear_draft(self, report_id, student_id):
        for x in self.rows[report_id]:
            if x.student_id == student_id:
                x.draft_body = x.draft_mode = x.draft_citations = None

    def drafts(self, report_id):
        return _one_per_student([x.model_copy() for x in self.rows[report_id]])

    def add_question(self, report_id, student_id, question, reason):
        q = Question(id=uuid4(), student_id=student_id, question=question, reason=reason)
        self.qs[q.id] = (report_id, q)
        return q.id

    def resolve_question(self, question_id, status, answer):
        if question_id not in self.qs:
            return False
        q = self.qs[question_id][1]
        q.status, q.answer = status, answer
        return True

    def questions(self, report_id):
        return [q.model_copy() for rid, q in self.qs.values() if rid == report_id]


_REPORT_COLS = ("id, classroom_id, assignment_id, teacher_id, status, steps, config_hash, carried_from, opened_at, "
                "closed_at")


class PostgresReportStore:
    def __init__(self, conn):
        self.conn = conn

    def _reports(self, sql, params) -> list[Report]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return [Report(**r) for r in cur.fetchall()]

    def open(self, classroom_id, assignment_id, teacher_id, steps, config_hash, carried_from, now):
        import psycopg

        try:
            with self.conn.transaction():
                rid = self.conn.execute(
                    "INSERT INTO class_report (classroom_id, assignment_id, teacher_id, steps, config_hash, "
                    "carried_from, opened_at) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (classroom_id, assignment_id, teacher_id, Jsonb([s.model_dump() for s in steps]), config_hash,
                     carried_from, now)).fetchone()[0]
        except psycopg.errors.UniqueViolation:
            raise ValueError("this class already has an open report") from None
        return self.get(rid)

    def get(self, report_id):
        rs = self._reports(f"SELECT {_REPORT_COLS} FROM class_report WHERE id = %s", (report_id,))
        return rs[0] if rs else None

    def get_open(self, classroom_id):
        rs = self._reports(f"SELECT {_REPORT_COLS} FROM class_report WHERE classroom_id = %s AND status = 'open'",
                           (classroom_id,))
        return rs[0] if rs else None

    def list(self, classroom_id, student_id=None):
        if student_id is None:
            return self._reports(f"SELECT {_REPORT_COLS} FROM class_report WHERE classroom_id = %s "
                                 "ORDER BY opened_at DESC", (classroom_id,))
        return self._reports(f"SELECT {_REPORT_COLS} FROM class_report r WHERE classroom_id = %s AND EXISTS "
                             "(SELECT 1 FROM report_student x WHERE x.report_id = r.id AND x.student_id = %s) "
                             "ORDER BY opened_at DESC", (classroom_id, student_id))

    def save_steps(self, report):
        self.conn.execute("UPDATE class_report SET steps = %s WHERE id = %s",
                          (Jsonb([s.model_dump() for s in report.steps]), report.id))

    def set_status(self, report_id, status, closed_at):
        self.conn.execute("UPDATE class_report SET status = %s, closed_at = %s WHERE id = %s",
                          (status, closed_at, report_id))

    def set_students(self, report_id, list_name, student_ids):
        for s in student_ids:
            self.conn.execute("INSERT INTO report_student (report_id, student_id, list) VALUES (%s, %s, %s) "
                              "ON CONFLICT DO NOTHING", (report_id, s, list_name))

    def students(self, report_id, list_name=None):
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT student_id, list, status, note, draft_body, draft_mode, draft_citations FROM report_student "
                        "WHERE report_id = %s AND (%s::text IS NULL OR list = %s) ORDER BY student_id, list",
                        (report_id, list_name, list_name))
            return [ReportStudent(**r) for r in cur.fetchall()]

    def mark_student(self, report_id, list_name, student_id, status, note):
        return self.conn.execute("UPDATE report_student SET status = %s, note = %s WHERE report_id = %s AND list = %s "
                                 "AND student_id = %s", (status, note, report_id, list_name, student_id)).rowcount > 0

    def student_notes(self, classroom_id, student_id):
        rows = self.conn.execute(
            "SELECT r.assignment_id, x.note FROM report_student x JOIN class_report r ON r.id = x.report_id "
            "WHERE r.classroom_id = %s AND x.student_id = %s AND x.note IS NOT NULL AND x.note <> '' "
            "ORDER BY r.opened_at, x.list", (classroom_id, student_id)).fetchall()
        return [f"{a}: {n}" for a, n in rows]

    def set_draft(self, report_id, student_id, body, mode, citations):
        n = self.conn.execute("UPDATE report_student SET draft_body = %s, draft_mode = %s, draft_citations = %s "
                              "WHERE report_id = %s AND student_id = %s",
                              (body, mode, Jsonb(list(citations)), report_id, student_id)).rowcount
        if n == 0:
            self.conn.execute("INSERT INTO report_student (report_id, student_id, list, status, draft_body, draft_mode, "
                              "draft_citations) VALUES (%s, %s, 'other', 'discussed', %s, %s, %s)",
                              (report_id, student_id, body, mode, Jsonb(list(citations))))

    def clear_draft(self, report_id, student_id):
        self.conn.execute("UPDATE report_student SET draft_body = NULL, draft_mode = NULL, draft_citations = NULL "
                          "WHERE report_id = %s AND student_id = %s", (report_id, student_id))

    def drafts(self, report_id):
        return _one_per_student(self.students(report_id))

    def add_question(self, report_id, student_id, question, reason):
        return self.conn.execute("INSERT INTO analyst_question (report_id, student_id, question, reason) "
                                 "VALUES (%s, %s, %s, %s) RETURNING id",
                                 (report_id, student_id, question, reason)).fetchone()[0]

    def resolve_question(self, question_id, status, answer):
        return self.conn.execute("UPDATE analyst_question SET status = %s, answer = %s WHERE id = %s",
                                 (status, answer, question_id)).rowcount > 0

    def questions(self, report_id):
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT id, student_id, question, reason, status, answer FROM analyst_question "
                        "WHERE report_id = %s ORDER BY created_at, id", (report_id,))
            return [Question(**r) for r in cur.fetchall()]
