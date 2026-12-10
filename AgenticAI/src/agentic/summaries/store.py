"""Target: where summaries, overviews and comments are saved. Adapters: in memory (tests) and Postgres (V12)."""
from __future__ import annotations

import itertools
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agentic.summaries.models import AssignmentSummaryRow, CommentRow, OverviewRow

Target = Literal["assignment_summary", "student_overview"]


class SummaryStore(Protocol):
    def add_assignment_summary(self, row: AssignmentSummaryRow) -> UUID: ...
    def teacher_summaries(self, student_id: str, classroom_id: str, last_n: int) -> list[AssignmentSummaryRow]: ...
    def teacher_summaries_for_assignment(self, classroom_id: str, assignment_id: str) -> list[AssignmentSummaryRow]: ...
    def teacher_summary_for(self, submission_id: UUID) -> AssignmentSummaryRow | None: ...
    def student_summaries(self, classroom_id: str, assignment_id: str) -> list[AssignmentSummaryRow]: ...
    def release_student_summaries(self, classroom_id: str, assignment_id: str, now: datetime) -> int: ...
    def add_overview(self, row: OverviewRow) -> UUID: ...
    def latest_overview(self, student_id: str, classroom_id: str,
                        source: str | None = None) -> OverviewRow | None: ...  # source: only that kind
    def add_comment(self, row: CommentRow) -> UUID: ...
    def comments_on(self, target_type: Target, target_id: UUID) -> list[CommentRow]: ...
    def target_owner(self, target_type: Target, target_id: UUID) -> tuple[str, str] | None: ...
    def student_comments_since(self, classroom_id: str, since: datetime | None) -> list[CommentRow]: ...
    def teacher_comments_for_student(self, student_id: str, classroom_id: str,
                                     since: datetime | None) -> list[CommentRow]: ...


class MemorySummaryStore:
    """Lists in memory. Creation order stands in for created_at ties."""

    def __init__(self):
        self.summaries: list[AssignmentSummaryRow] = []
        self.overviews: list[OverviewRow] = []
        self.comments: list[CommentRow] = []
        self._tick = itertools.count()

    def _now(self) -> datetime:  # strictly increasing, so "newest first" is well defined
        return datetime.now(timezone.utc).replace(microsecond=0) + next(self._tick) * (datetime.resolution * 1000)

    def _stamp(self, row):
        return row.model_copy(update={"id": row.id or uuid4(), "created_at": row.created_at or self._now()})

    def add_assignment_summary(self, row):
        row = self._stamp(row)
        self.summaries.append(row)
        return row.id

    def teacher_summaries(self, student_id, classroom_id, last_n):
        rows = [r for r in self.summaries
                if r.audience == "teacher" and r.student_id == student_id and r.classroom_id == classroom_id]
        return sorted(rows, key=lambda r: r.created_at, reverse=True)[:last_n]

    def teacher_summaries_for_assignment(self, classroom_id, assignment_id):
        return [r for r in self.summaries if r.audience == "teacher" and r.classroom_id == classroom_id
                and r.assignment_id == assignment_id]

    def teacher_summary_for(self, submission_id):
        rows = [r for r in self.summaries if r.audience == "teacher" and r.submission_id == submission_id]
        return max(rows, key=lambda r: r.created_at) if rows else None

    def student_summaries(self, classroom_id, assignment_id):
        return [r for r in self.summaries if r.audience == "student" and r.classroom_id == classroom_id
                and r.assignment_id == assignment_id]

    def release_student_summaries(self, classroom_id, assignment_id, now):
        n = 0
        for i, r in enumerate(self.summaries):
            if (r.audience == "student" and r.released_at is None and r.classroom_id == classroom_id
                    and r.assignment_id == assignment_id):
                self.summaries[i] = r.model_copy(update={"released_at": now})
                n += 1
        return n

    def add_overview(self, row):
        row = self._stamp(row)
        self.overviews.append(row)
        return row.id

    def latest_overview(self, student_id, classroom_id, source=None):
        rows = [r for r in self.overviews if r.student_id == student_id and r.classroom_id == classroom_id
                and (source is None or r.source == source)]
        return max(rows, key=lambda r: r.created_at) if rows else None

    def add_comment(self, row):
        row = self._stamp(row)
        self.comments.append(row)
        return row.id

    def comments_on(self, target_type, target_id):
        return [c for c in self.comments if c.target_type == target_type and c.target_id == target_id]

    def target_owner(self, target_type, target_id):
        rows = self.summaries if target_type == "assignment_summary" else self.overviews
        hit = next((r for r in rows if r.id == target_id), None)
        return (hit.student_id, hit.classroom_id) if hit else None

    def _target_owner(self, c: CommentRow) -> tuple[str, str] | None:
        return self.target_owner(c.target_type, c.target_id)

    def student_comments_since(self, classroom_id, since):
        return [c for c in self.comments if c.author_role == "student" and (since is None or c.created_at > since)
                and (self._target_owner(c) or ("", ""))[1] == classroom_id]

    def teacher_comments_for_student(self, student_id, classroom_id, since):
        return [c for c in self.comments if c.author_role == "teacher" and (since is None or c.created_at > since)
                and self._target_owner(c) == (student_id, classroom_id)]


_SUMMARY_COLS = ("id, submission_id, student_id, classroom_id, assignment_id, audience, body, citations, "
                 "injection_suspected, injection_segment, released_at, based_on_id, prompt_version, model, created_at")
_OVERVIEW_COLS = "id, student_id, classroom_id, body, citations, source, mode, based_on_id, report_id, created_at"
_COMMENT_COLS = "c.id, c.target_type, c.target_id, c.author_role, c.author_id, c.body, c.for_student, c.via, c.created_at"

# The (student, classroom) a comment's target belongs to.
_COMMENT_OWNER = """
  FROM summary_comment c
  LEFT JOIN assignment_summary s ON c.target_type = 'assignment_summary' AND s.id = c.target_id
  LEFT JOIN student_overview o ON c.target_type = 'student_overview' AND o.id = c.target_id
"""


class PostgresSummaryStore:
    def __init__(self, conn):
        self.conn = conn

    def _rows(self, sql: str, params: tuple, model):
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return [model(**r) for r in cur.fetchall()]

    def _insert(self, sql: str, params: tuple) -> UUID:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()[0]

    def add_assignment_summary(self, r):
        return self._insert(
            "INSERT INTO assignment_summary (submission_id, student_id, classroom_id, assignment_id, audience, body, "
            "citations, injection_suspected, injection_segment, released_at, based_on_id, prompt_version, model, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp()) RETURNING id",
            (r.submission_id, r.student_id, r.classroom_id, r.assignment_id, r.audience, r.body, Jsonb(r.citations),
             r.injection_suspected, r.injection_segment, r.released_at, r.based_on_id, r.prompt_version, r.model))

    def teacher_summaries(self, student_id, classroom_id, last_n):
        return self._rows(f"SELECT {_SUMMARY_COLS} FROM assignment_summary WHERE audience = 'teacher' "
                          "AND student_id = %s AND classroom_id = %s ORDER BY created_at DESC, id LIMIT %s",
                          (student_id, classroom_id, last_n), AssignmentSummaryRow)

    def teacher_summaries_for_assignment(self, classroom_id, assignment_id):
        return self._rows(f"SELECT {_SUMMARY_COLS} FROM assignment_summary WHERE audience = 'teacher' "
                          "AND classroom_id = %s AND assignment_id = %s ORDER BY created_at",
                          (classroom_id, assignment_id), AssignmentSummaryRow)

    def teacher_summary_for(self, submission_id):
        rows = self._rows(f"SELECT {_SUMMARY_COLS} FROM assignment_summary WHERE audience = 'teacher' "
                          "AND submission_id = %s ORDER BY created_at DESC LIMIT 1", (submission_id,),
                          AssignmentSummaryRow)
        return rows[0] if rows else None

    def student_summaries(self, classroom_id, assignment_id):
        return self._rows(f"SELECT {_SUMMARY_COLS} FROM assignment_summary WHERE audience = 'student' "
                          "AND classroom_id = %s AND assignment_id = %s ORDER BY created_at",
                          (classroom_id, assignment_id), AssignmentSummaryRow)

    def release_student_summaries(self, classroom_id, assignment_id, now):
        with self.conn.cursor() as cur:
            cur.execute("UPDATE assignment_summary SET released_at = %s WHERE audience = 'student' "
                        "AND released_at IS NULL AND classroom_id = %s AND assignment_id = %s",
                        (now, classroom_id, assignment_id))
            return cur.rowcount

    def add_overview(self, r):
        return self._insert(
            "INSERT INTO student_overview (student_id, classroom_id, body, citations, source, mode, based_on_id, "
            "report_id, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp()) RETURNING id",
            (r.student_id, r.classroom_id, r.body, Jsonb(r.citations), r.source, r.mode, r.based_on_id, r.report_id))

    def latest_overview(self, student_id, classroom_id, source=None):
        rows = self._rows(f"SELECT {_OVERVIEW_COLS} FROM student_overview WHERE student_id = %s AND classroom_id = %s "
                          "AND (%s::text IS NULL OR source = %s) ORDER BY created_at DESC LIMIT 1",
                          (student_id, classroom_id, source, source), OverviewRow)
        return rows[0] if rows else None

    def add_comment(self, r):
        return self._insert(
            "INSERT INTO summary_comment (target_type, target_id, author_role, author_id, body, for_student, via, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, clock_timestamp()) RETURNING id",
            (r.target_type, r.target_id, r.author_role, r.author_id, r.body, r.for_student, r.via))

    def comments_on(self, target_type, target_id):
        return self._rows(f"SELECT {_COMMENT_COLS} FROM summary_comment c WHERE c.target_type = %s "
                          "AND c.target_id = %s ORDER BY c.created_at", (target_type, target_id), CommentRow)

    def target_owner(self, target_type, target_id):
        table = "assignment_summary" if target_type == "assignment_summary" else "student_overview"
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f"SELECT student_id, classroom_id FROM {table} WHERE id = %s", (target_id,))
            row = cur.fetchone()
        return (row["student_id"], row["classroom_id"]) if row else None

    def student_comments_since(self, classroom_id, since):
        return self._rows(f"SELECT {_COMMENT_COLS} {_COMMENT_OWNER} WHERE c.author_role = 'student' "
                          "AND coalesce(s.classroom_id, o.classroom_id) = %s "
                          "AND (%s::timestamptz IS NULL OR c.created_at > %s) ORDER BY c.created_at",
                          (classroom_id, since, since), CommentRow)

    def teacher_comments_for_student(self, student_id, classroom_id, since):
        return self._rows(f"SELECT {_COMMENT_COLS} {_COMMENT_OWNER} WHERE c.author_role = 'teacher' "
                          "AND coalesce(s.student_id, o.student_id) = %s "
                          "AND coalesce(s.classroom_id, o.classroom_id) = %s "
                          "AND (%s::timestamptz IS NULL OR c.created_at > %s) ORDER BY c.created_at",
                          (student_id, classroom_id, since, since), CommentRow)
