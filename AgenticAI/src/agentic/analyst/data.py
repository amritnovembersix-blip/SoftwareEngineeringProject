"""Target: what the analyst reads about a class (reviews, findings, trends, enrollment). Adapters: memory, Postgres.

Never returns student text: findings and verdicts are the agent's own words, codes, levels and segment numbers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from psycopg.rows import dict_row

from agentic.models import SubmissionRef


class ClassData(Protocol):
    def teacher_of(self, classroom_id: str) -> str | None: ...  # None: no such class
    def latest_reviewed_assignment(self, classroom_id: str) -> tuple[str, datetime] | None: ...
    def has_assignment(self, classroom_id: str, assignment_id: str) -> bool: ...
    # The class's assignments, latest due first: assignment_id, title, submission_type, due_at, reviewed (students).
    def assignments(self, classroom_id: str) -> list[dict]: ...
    def flagged_students(self, classroom_id: str, assignment_id: str, min_confidence: float) -> list[str]: ...
    def class_assignment_overview(self, classroom_id: str, assignment_id: str) -> dict: ...
    def students(self, classroom_id: str) -> list[dict]: ...
    def enrolled(self, classroom_id: str, student_id: str) -> bool: ...
    def findings(self, classroom_id: str, student_id: str, assignment_id: str) -> list[dict]: ...
    # Each finding has its id, the review's short reasons, and the teacher's latest response (stance,
    # response_reason; None when none).
    def respond(self, classroom_id: str, finding_id: str, teacher_id: str, stance: str, reason: str | None) -> bool: ...
    def describe(self, codes: list[str]) -> dict[str, str]: ...  # code -> the standard's text
    def concepts(self, classroom_id: str, student_id: str | None) -> list[dict]: ...
    def submission_ref(self, classroom_id: str, student_id: str, assignment_id: str) -> SubmissionRef | None: ...


@dataclass
class MemoryClassData:
    """Plain dicts a test fills in."""
    teachers: dict[str, str] = field(default_factory=dict)
    enrolled_ids: dict[str, list[str]] = field(default_factory=dict)
    reviewed: dict[str, list[tuple[str, datetime]]] = field(default_factory=dict)
    flagged: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    overviews: dict[tuple[str, str], dict] = field(default_factory=dict)
    finding_rows: dict[tuple[str, str, str], list[dict]] = field(default_factory=dict)  # (class, student, assignment)
    concept_rows: dict[str, list[dict]] = field(default_factory=dict)  # classroom -> rows with student_id
    refs: dict[tuple[str, str, str], SubmissionRef] = field(default_factory=dict)  # (class, student, assignment)
    descriptions: dict[str, str] = field(default_factory=dict)  # standard code -> text
    due: dict[str, datetime] = field(default_factory=dict)  # assignment -> due date (missing: no due date)
    assignment_rows: dict[str, list[dict]] = field(default_factory=dict)  # classroom -> assignments() rows
    # finding id -> the teacher's responses, oldest first: (teacher, stance, reason)
    responses: dict[str, list[tuple[str, str, str | None]]] = field(default_factory=dict)

    def teacher_of(self, classroom_id):
        return self.teachers.get(classroom_id)

    def latest_reviewed_assignment(self, classroom_id):
        newest: dict[str, datetime] = {}
        for aid, at in self.reviewed.get(classroom_id, []):
            newest[aid] = max(at, newest.get(aid, at))
        if not newest:
            return None
        # Like Postgres: latest due date first (no due date last), then the newest review.
        aid = max(newest, key=lambda a: (a in self.due, self.due[a].timestamp() if a in self.due else 0, newest[a]))
        return aid, newest[aid]

    def has_assignment(self, classroom_id, assignment_id):
        known = ({a for a, _ in self.reviewed.get(classroom_id, [])}
                 | {a for c, a in (*self.flagged, *self.overviews) if c == classroom_id}
                 | {a for c, _s, a in (*self.finding_rows, *self.refs) if c == classroom_id})
        return assignment_id in known

    def assignments(self, classroom_id):
        return list(self.assignment_rows.get(classroom_id, []))

    def flagged_students(self, classroom_id, assignment_id, min_confidence):
        return sorted(self.flagged.get((classroom_id, assignment_id), []))

    def class_assignment_overview(self, classroom_id, assignment_id):
        return self.overviews.get((classroom_id, assignment_id),
                                  {"assignment_id": assignment_id, "reviewed": 0, "growth_areas": []})

    def students(self, classroom_id):
        return [{"student_id": s} for s in sorted(self.enrolled_ids.get(classroom_id, []))]

    def enrolled(self, classroom_id, student_id):
        return student_id in self.enrolled_ids.get(classroom_id, [])

    def findings(self, classroom_id, student_id, assignment_id):
        out = []
        for row in self.finding_rows.get((classroom_id, student_id, assignment_id), []):
            last = self.responses.get(row.get("id"), [(None, None, None)])[-1]
            out.append({**row, "stance": last[1], "response_reason": last[2]})
        return out

    def respond(self, classroom_id, finding_id, teacher_id, stance, reason):
        if not any(r.get("id") == finding_id for (c, _s, _a), rows in self.finding_rows.items()
                   if c == classroom_id for r in rows):
            return False
        self.responses.setdefault(finding_id, []).append((teacher_id, stance, reason))
        return True

    def concepts(self, classroom_id, student_id):
        return [r for r in self.concept_rows.get(classroom_id, []) if student_id is None or r["student_id"] == student_id]

    def describe(self, codes):
        return {c: self.descriptions[c] for c in codes if c in self.descriptions}

    def submission_ref(self, classroom_id, student_id, assignment_id):
        return self.refs.get((classroom_id, student_id, assignment_id))


# The latest reviewed, non-superseded submission per student for an assignment.
_LATEST_SUB = ("SELECT DISTINCT ON (s.student_id) s.id, s.student_id FROM submission s "
               "WHERE s.assignment_id = %s AND s.review_status = 'succeeded' AND s.superseded_at IS NULL "
               "ORDER BY s.student_id, s.attempt DESC")


class PostgresClassData:
    def __init__(self, conn):
        self.conn = conn

    def _rows(self, sql, params) -> list[dict]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def has_assignment(self, classroom_id, assignment_id) -> bool:
        return self.conn.execute("SELECT 1 FROM assignment WHERE id = %s AND classroom_id = %s",
                                 (assignment_id, classroom_id)).fetchone() is not None


    def assignments(self, classroom_id):
        return self._rows(
            "SELECT a.id AS assignment_id, a.title, a.submission_type, a.due_at::text AS due_at, "
            "count(DISTINCT s.student_id) FILTER (WHERE s.review_status = 'succeeded' AND s.superseded_at IS NULL) "
            "AS reviewed FROM assignment a LEFT JOIN submission s ON s.assignment_id = a.id "
            "WHERE a.classroom_id = %s GROUP BY a.id ORDER BY a.due_at DESC NULLS LAST, a.id", (classroom_id,))

    def teacher_of(self, classroom_id):
        row = self.conn.execute("SELECT teacher_id FROM classroom WHERE id = %s", (classroom_id,)).fetchone()
        return row[0] if row else None

    def latest_reviewed_assignment(self, classroom_id):
        row = self.conn.execute(
            # The class's latest assignment by due date that has reviews, so a late submission on an earlier
            # assignment never replaces the open report; with no due dates, the newest review decides.
            "SELECT s.assignment_id, max(s.reviewed_at) FROM submission s JOIN assignment a ON a.id = s.assignment_id "
            "WHERE a.classroom_id = %s AND s.review_status = 'succeeded' GROUP BY s.assignment_id, a.due_at "
            "ORDER BY a.due_at DESC NULLS LAST, 2 DESC, 1 LIMIT 1", (classroom_id,)).fetchone()
        return (row[0], row[1]) if row else None

    def flagged_students(self, classroom_id, assignment_id, min_confidence):
        rows = self.conn.execute(
            f"SELECT DISTINCT l.student_id FROM ({_LATEST_SUB}) l JOIN finding f ON f.submission_id = l.id "
            "WHERE f.confidence >= %s "
            "UNION SELECT c.student_id FROM concept_status_latest c JOIN enrollment e "
            "ON e.classroom_id = c.classroom_id AND e.student_id = c.student_id "
            "WHERE c.classroom_id = %s AND (c.status = 'needs_attention' OR c.trend = 'declining') ORDER BY 1",
            (assignment_id, min_confidence, classroom_id)).fetchall()
        return [r[0] for r in rows]

    def class_assignment_overview(self, classroom_id, assignment_id):
        head = self._rows("SELECT id AS assignment_id, title, submission_type FROM assignment "
                          "WHERE id = %s AND classroom_id = %s", (assignment_id, classroom_id))
        if not head:
            return {"assignment_id": assignment_id, "reviewed": 0, "growth_areas": []}
        reviewed = self.conn.execute(f"SELECT count(*) FROM ({_LATEST_SUB}) l", (assignment_id,)).fetchone()[0]
        areas = self._rows(
            f"SELECT st.code, count(DISTINCT l.student_id) AS students, round(avg(f.confidence)::numeric, 2)::float "
            f"AS avg_confidence FROM ({_LATEST_SUB}) l JOIN finding f ON f.submission_id = l.id "
            "JOIN finding_standard fs ON fs.finding_id = f.id JOIN standard st ON st.id = fs.standard_id "
            "GROUP BY st.code ORDER BY 2 DESC, 1 LIMIT 15", (assignment_id,))
        return {**head[0], "reviewed": reviewed, "growth_areas": areas}

    def students(self, classroom_id):
        return self._rows("SELECT student_id FROM enrollment WHERE classroom_id = %s ORDER BY student_id",
                          (classroom_id,))

    def enrolled(self, classroom_id, student_id):
        return self.conn.execute("SELECT 1 FROM enrollment WHERE classroom_id = %s AND student_id = %s",
                                 (classroom_id, student_id)).fetchone() is not None

    def findings(self, classroom_id, student_id, assignment_id):
        if not self.has_assignment(classroom_id, assignment_id):
            return []
        return self._rows(
            "SELECT f.id::text AS id, st.code, f.summary, f.support_level, f.confidence, f.pattern, f.skill_state, "
            "coalesce(v.segments::int[], '{}') AS segments, t.stance, t.reason AS response_reason, "
            "(SELECT coalesce(array_agg(o.reason ORDER BY o.chunk_index), '{}') FROM finding_observation fo "
            "JOIN observation o ON o.id = fo.observation_id WHERE fo.finding_id = f.id) AS reasons FROM ("
            + _LATEST_SUB.replace("WHERE s.assignment_id = %s", "WHERE s.assignment_id = %s AND s.student_id = %s")
            + ") l JOIN finding f ON f.submission_id = l.id JOIN finding_standard fs ON fs.finding_id = f.id "
            "JOIN standard st ON st.id = fs.standard_id "
            "LEFT JOIN verdict v ON v.submission_id = l.id AND v.standard_id = fs.standard_id "
            "LEFT JOIN LATERAL (SELECT stance, reason FROM teacher_response WHERE finding_id = f.id "
            "ORDER BY responded_at DESC, id DESC LIMIT 1) t ON true "
            "ORDER BY f.confidence DESC NULLS LAST, st.code", (assignment_id, student_id))

    def respond(self, classroom_id, finding_id, teacher_id, stance, reason):
        try:
            fid = UUID(finding_id)
        except ValueError:
            return False
        return self.conn.execute(
            "INSERT INTO teacher_response (finding_id, teacher_id, stance, reason, responded_at) "
            "SELECT f.id, %s, %s, %s, clock_timestamp() "
            "FROM finding f JOIN submission s ON s.id = f.submission_id JOIN assignment a ON a.id = s.assignment_id "
            "WHERE f.id = %s AND a.classroom_id = %s", (teacher_id, stance, reason, fid, classroom_id)).rowcount > 0

    def concepts(self, classroom_id, student_id):
        return self._rows(
            "SELECT student_id, concept_code AS concept, status, trend, basis, current_level FROM concept_status_latest "
            "WHERE classroom_id = %s AND (%s::text IS NULL OR student_id = %s) ORDER BY student_id, concept_code",
            (classroom_id, student_id, student_id))

    def describe(self, codes):
        rows = self.conn.execute("SELECT code, description FROM standard WHERE code = ANY(%s)",
                                 (list(codes),)).fetchall()
        return {c: d for c, d in rows}

    def submission_ref(self, classroom_id, student_id, assignment_id):
        rows = self._rows(
            "SELECT c.lms_course_id AS course_id, a.lms_assignment_id AS assignment_id, st.lms_user_id AS user_id, "
            "s.lms_submission_id AS submission_id, s.attempt, s.submitted_at FROM submission s "
            "JOIN assignment a ON a.id = s.assignment_id JOIN classroom c ON c.id = a.classroom_id "
            "JOIN student st ON st.id = s.student_id WHERE s.student_id = %s AND s.assignment_id = %s "
            "AND a.classroom_id = %s ORDER BY s.attempt DESC LIMIT 1", (student_id, assignment_id, classroom_id))
        return SubmissionRef(**rows[0]) if rows else None
