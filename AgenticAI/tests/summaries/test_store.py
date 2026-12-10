from datetime import datetime, timedelta, timezone

from agentic.summaries.models import AssignmentSummaryRow, CommentRow, OverviewRow

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def _summary(fx, student, assignment, audience="teacher", released_at=None, based_on_id=None):
    return AssignmentSummaryRow(submission_id=fx.submissions[(student, assignment)], student_id=student,
                                classroom_id=fx.classroom_id, assignment_id=assignment, audience=audience,
                                body=f"{audience} body", citations=["9.W.1.A.a"], prompt_version="v1",
                                released_at=released_at, based_on_id=based_on_id)


def _overview(fx, student, body):
    return OverviewRow(student_id=student, classroom_id=fx.classroom_id, body=body, citations=["9.W.1.A.a"],
                       source="auto", mode="rewrite")


def test_overview_is_append_only(store_and_class):
    store, fx = store_and_class
    s = fx.students[0]
    first = store.add_overview(_overview(fx, s, "first"))
    store.add_overview(_overview(fx, s, "second"))
    latest = store.latest_overview(s, fx.classroom_id)
    assert latest.body == "second" and latest.id != first
    assert store.latest_overview(fx.students[1], fx.classroom_id) is None


def test_latest_overview_of_one_source(store_and_class):
    # The overview the teacher last approved, even after an automatic one replaced it as the latest.
    store, fx = store_and_class
    s = fx.students[0]
    store.add_overview(_overview(fx, s, "approved").model_copy(update={"source": "teacher_reviewed"}))
    store.add_overview(_overview(fx, s, "auto after"))
    assert store.latest_overview(s, fx.classroom_id).body == "auto after"
    assert store.latest_overview(s, fx.classroom_id, source="teacher_reviewed").body == "approved"
    assert store.latest_overview(fx.students[1], fx.classroom_id, source="teacher_reviewed") is None


def test_teacher_summaries_newest_first_and_teacher_only(store_and_class):
    store, fx = store_and_class
    s = fx.students[0]
    a1 = store.add_assignment_summary(_summary(fx, s, fx.assignment_id))
    store.add_assignment_summary(_summary(fx, s, fx.assignment2_id))
    store.add_assignment_summary(_summary(fx, s, fx.assignment_id, audience="student", based_on_id=a1))
    rows = store.teacher_summaries(s, fx.classroom_id, last_n=6)
    assert [r.assignment_id for r in rows] == [fx.assignment2_id, fx.assignment_id]
    assert store.teacher_summaries(s, fx.classroom_id, last_n=1)[0].assignment_id == fx.assignment2_id
    assert store.teacher_summary_for(fx.submissions[(s, fx.assignment_id)]).id == a1


def test_release_only_touches_unreleased_student_rows(store_and_class):
    store, fx = store_and_class
    s0, s1 = fx.students
    t0 = store.add_assignment_summary(_summary(fx, s0, fx.assignment_id))
    store.add_assignment_summary(_summary(fx, s0, fx.assignment_id, audience="student", based_on_id=t0))
    store.add_assignment_summary(_summary(fx, s1, fx.assignment_id, audience="student", released_at=NOW))
    assert store.release_student_summaries(fx.classroom_id, fx.assignment_id, NOW) == 1
    assert store.release_student_summaries(fx.classroom_id, fx.assignment_id, NOW) == 0
    assert store.teacher_summary_for(fx.submissions[(s0, fx.assignment_id)]).released_at is None
    released = store.student_summaries(fx.classroom_id, fx.assignment_id)
    assert len(released) == 2 and all(r.released_at is not None for r in released)


def test_student_comments_since_filters_by_time_and_role(store_and_class):
    store, fx = store_and_class
    s = fx.students[0]
    target = store.add_assignment_summary(_summary(fx, s, fx.assignment_id, audience="student"))
    store.add_comment(CommentRow(target_type="assignment_summary", target_id=target, author_role="student",
                                 author_id=s, body="bored by the story"))
    store.add_comment(CommentRow(target_type="assignment_summary", target_id=target, author_role="teacher",
                                 author_id="t", body="plan: conference"))
    got = store.student_comments_since(fx.classroom_id, NOW - timedelta(days=3650))
    assert [c.body for c in got] == ["bored by the story"]
    assert store.student_comments_since(fx.classroom_id, datetime.now(timezone.utc) + timedelta(days=1)) == []
    teacher = store.teacher_comments_for_student(s, fx.classroom_id, None)
    assert [c.body for c in teacher] == ["plan: conference"]
    assert len(store.comments_on("assignment_summary", target)) == 2


def test_student_id_of_comment_target(store_and_class):
    """Comments on an overview count for that overview's student."""
    store, fx = store_and_class
    s = fx.students[1]
    ov = store.add_overview(_overview(fx, s, "x"))
    store.add_comment(CommentRow(target_type="student_overview", target_id=ov, author_role="teacher",
                                 author_id="t", body="try graphic organizers"))
    assert [c.body for c in store.teacher_comments_for_student(s, fx.classroom_id, None)] == ["try graphic organizers"]
    assert store.teacher_comments_for_student(fx.students[0], fx.classroom_id, None) == []


def test_target_owner(store_and_class):
    """The (student, classroom) a comment target belongs to, so the analyst can refuse another class's records."""
    from uuid import uuid4

    store, fx = store_and_class
    s = fx.students[0]
    sid = store.add_assignment_summary(_summary(fx, s, fx.assignment_id))
    ov = store.add_overview(_overview(fx, s, "x"))
    assert store.target_owner("assignment_summary", sid) == (s, fx.classroom_id)
    assert store.target_owner("student_overview", ov) == (s, fx.classroom_id)
    assert store.target_owner("student_overview", sid) is None
    assert store.target_owner("assignment_summary", uuid4()) is None
