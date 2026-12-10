"""Dev/demo tool: delete one classroom's review results so it can be reviewed again.

Never exposed over HTTP. In the product, findings are permanent (teachers annotate them, never delete
them). Keeps the standards, teacher, classroom, students and assignments.
"""


def reset_reviews(conn, lms_course_id: str) -> dict[str, int]:
    """Delete the submissions of the classroom with this LMS course ID, and everything hanging off
    them, in one transaction. Returns rows deleted per table."""
    counts: dict[str, int] = {}

    def delete(table: str, sql: str, params) -> None:
        counts[table] = conn.execute(f"DELETE FROM {table} WHERE {sql}", params).rowcount

    with conn.transaction():
        _delete_analytics(conn, lms_course_id, delete)
        subs = [r[0] for r in conn.execute(
            "SELECT s.id FROM submission s JOIN assignment a ON a.id = s.assignment_id "
            "JOIN classroom c ON c.id = a.classroom_id WHERE c.lms_course_id = %s", (lms_course_id,)).fetchall()]
        runs = [r[0] for r in conn.execute(
            "SELECT DISTINCT review_run_id FROM submission WHERE id = ANY(%s)", (subs,)).fetchall()]
        _delete_summaries(conn, lms_course_id, delete)
        findings = "finding_id IN (SELECT id FROM finding WHERE submission_id = ANY(%s))"
        delete("finding_link", findings, (subs,))
        delete("verdict", "submission_id = ANY(%s)", (subs,))
        delete("teacher_response", findings, (subs,))
        delete("finding_observation", findings, (subs,))
        delete("finding_standard", findings, (subs,))
        delete("finding", "submission_id = ANY(%s)", (subs,))
        delete("observation", "submission_id = ANY(%s)", (subs,))
        delete("submission", "id = ANY(%s)", (subs,))
        # Runs that nothing else still points at (other classrooms' submissions, trend insights).
        delete("review_run", "id = ANY(%s) AND NOT EXISTS (SELECT 1 FROM submission s WHERE s.review_run_id = review_run.id) "
               "AND NOT EXISTS (SELECT 1 FROM trend_insight t WHERE t.review_run_id = review_run.id)", (runs,))
    return counts


def _delete_summaries(conn, lms_course_id: str, delete) -> None:
    """The classroom's AI summaries, overviews, comments on them, and analyst reports (V12), children first."""
    row = conn.execute("SELECT id FROM classroom WHERE lms_course_id = %s", (lms_course_id,)).fetchone()
    cid = row[0] if row else None
    delete("summary_comment",
           "(target_type = 'assignment_summary' AND target_id IN (SELECT id FROM assignment_summary "
           "WHERE classroom_id = %s)) OR (target_type = 'student_overview' AND target_id IN "
           "(SELECT id FROM student_overview WHERE classroom_id = %s))", (cid, cid))
    delete("assignment_summary", "classroom_id = %s", (cid,))
    delete("student_overview", "classroom_id = %s", (cid,))
    reports = "report_id IN (SELECT id FROM class_report WHERE classroom_id = %s)"
    delete("report_student", reports, (cid,))
    delete("analyst_question", reports, (cid,))
    delete("class_report", "classroom_id = %s", (cid,))
    # The analyst's conversations (threads "<teacher>:<classroom>" and "<teacher>:<classroom>:report:<id>",
    # agent.thread_id) talk about those reports. Its tables exist only once the analyst has run against this database.
    if cid is not None and conn.execute("SELECT to_regclass('checkpoints')").fetchone()[0] is not None:
        for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):  # exact matches: ids hold "_"
            delete(table, "right(thread_id, %s) = %s OR strpos(thread_id, %s) > 0",
                   (len(cid) + 1, f":{cid}", f":{cid}:report:"))


def _delete_analytics(conn, lms_course_id: str, delete) -> None:
    """The classroom's analytics snapshots, its peer pairs, and its trend-analysis runs (found by
    scope->>'classroom_id'), children first."""
    row = conn.execute("SELECT id FROM classroom WHERE lms_course_id = %s", (lms_course_id,)).fetchone()
    cid = row[0] if row else None
    runs = "SELECT id FROM review_run WHERE run_type = 'trend_analysis' AND scope->>'classroom_id' = %s"
    pairs = "SELECT id FROM peer_pair_suggestion WHERE classroom_id = %s"
    delete("peer_pair_seen", f"review_run_id IN ({runs}) OR pair_id IN ({pairs})", (cid, cid))
    delete("peer_pair_suggestion", "classroom_id = %s", (cid,))
    delete("reteach_group_member",
           f"group_id IN (SELECT id FROM reteach_group WHERE classroom_id = %s OR review_run_id IN ({runs}))",
           (cid, cid))
    delete("reteach_group", f"classroom_id = %s OR review_run_id IN ({runs})", (cid, cid))
    delete("concept_status", f"classroom_id = %s OR review_run_id IN ({runs})", (cid, cid))
    delete("class_concept_week", f"classroom_id = %s OR review_run_id IN ({runs})", (cid, cid))
    delete("review_run", "run_type = 'trend_analysis' AND scope->>'classroom_id' = %s", (cid,))


MIN_PREFIX = 6  # a student id prefix this long names one student (ids are 64-char hashes)


def unreview_submissions(conn, lms_course_id: str, assignment: str, students: list[str]) -> dict[str, int]:
    """Dev/demo: make some students' work on one assignment look unreviewed (e.g. late essays to
    review live), keeping everyone else's. Deletes those submissions and everything hanging off them,
    in one transaction, so "Review class" reviews them again.

    `assignment` is the LMS assignment ID or its curriculum ID (`ela9v2-a22` matches
    `ela9v2-a22@2.00-control`); `students` are student id prefixes, at least MIN_PREFIX characters.
    Rerun the class analysis afterwards for the "before" picture."""
    if not students:
        raise ValueError("name at least one student; reset_reviews clears a whole class")
    if any(len(p) < MIN_PREFIX for p in students):
        raise ValueError(f"student id prefixes need at least {MIN_PREFIX} characters")
    counts: dict[str, int] = {}

    def delete(table: str, sql: str, params) -> None:
        counts[table] = conn.execute(f"DELETE FROM {table} WHERE {sql}", params).rowcount

    with conn.transaction():
        subs = [r[0] for r in conn.execute(
            "SELECT s.id FROM submission s JOIN assignment a ON a.id = s.assignment_id "
            "JOIN classroom c ON c.id = a.classroom_id "
            "WHERE c.lms_course_id = %s AND (a.lms_assignment_id = %s OR a.lms_assignment_id LIKE %s) "
            "AND s.student_id LIKE ANY(%s)",
            (lms_course_id, assignment, assignment + "@%", [p + "%" for p in students])).fetchall()]
        runs = [r[0] for r in conn.execute(
            "SELECT DISTINCT review_run_id FROM submission WHERE id = ANY(%s)", (subs,)).fetchall()]
        # Their AI summaries (V12) point at the submissions: those go first, with any comments on them.
        delete("summary_comment", "target_type = 'assignment_summary' AND target_id IN "
               "(SELECT id FROM assignment_summary WHERE submission_id = ANY(%s))", (subs,))
        delete("assignment_summary", "submission_id = ANY(%s)", (subs,))
        findings = "finding_id IN (SELECT id FROM finding WHERE submission_id = ANY(%s))"
        delete("finding_link", findings, (subs,))
        delete("verdict", "submission_id = ANY(%s)", (subs,))
        delete("teacher_response", findings, (subs,))
        delete("finding_observation", findings, (subs,))
        delete("finding_standard", findings, (subs,))
        delete("finding", "submission_id = ANY(%s)", (subs,))
        delete("observation", "submission_id = ANY(%s)", (subs,))
        delete("submission", "id = ANY(%s)", (subs,))
        delete("review_run", "id = ANY(%s) AND NOT EXISTS (SELECT 1 FROM submission s WHERE s.review_run_id = review_run.id) "
               "AND NOT EXISTS (SELECT 1 FROM trend_insight t WHERE t.review_run_id = review_run.id)", (runs,))
    return counts
