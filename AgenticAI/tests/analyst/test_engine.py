from dataclasses import replace
from datetime import datetime, timezone

import pytest

from agentic.analyst import engine

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def _open(store, fx, teacher, cfg, flagged=(), commenters=()):
    r = store.open(fx.classroom_id, fx.assignment_id, teacher, engine.snapshot(cfg), cfg.config_hash, None, NOW)
    store.set_students(r.id, "flagged", list(flagged))
    store.set_students(r.id, "commenter", list(commenters))
    return store.get(r.id)


def _say(store, rid):
    """The analyst speaks in the current step, then the teacher replies."""
    engine.note_agent_reply(store, rid)
    engine.note_teacher_message(store, rid)


def _status(store, rid):
    return {s.id: s.status for s in store.get(rid).steps}


def test_first_step_is_current(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg, flagged=[fx.students[0]])
    assert engine.current_step(store, store.get(r.id)).id == "overview"


def test_teacher_responded_needs_a_reply_after_the_analyst_spoke(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg)
    engine.note_teacher_message(store, r.id)  # "hi" before the analyst gave the overview
    assert not engine.complete_step(store, r.id, "overview").ok
    _say(store, r.id)
    assert engine.complete_step(store, r.id, "overview").ok


def test_all_students_covered_rule(report_env, cfg):
    store, fx, t = report_env
    s0, s1, _ = fx.students
    r = _open(store, fx, t, cfg, flagged=[s0, s1])
    _say(store, r.id)
    engine.complete_step(store, r.id, "overview")
    res = engine.complete_step(store, r.id, "student_review")
    assert not res.ok and s0 in res.reason and s1 in res.reason
    store.mark_student(r.id, "flagged", s0, "discussed", "plan: conference")
    store.mark_student(r.id, "flagged", s1, "skipped", "teacher: doing fine")
    assert engine.complete_step(store, r.id, "student_review").ok


def test_student_notes_are_the_teacher_decisions_on_that_student(report_env, cfg):
    # Report notes record what the teacher decided; the student's later overviews must carry them forward.
    store, fx, t = report_env
    s0, s1, _ = fx.students
    r = _open(store, fx, t, cfg, flagged=[s0, s1], commenters=[s0])
    store.mark_student(r.id, "flagged", s0, "discussed", "Friday small group on claims")
    store.mark_student(r.id, "commenter", s0, "skipped", None)
    store.mark_student(r.id, "flagged", s1, "discussed", "doing fine")
    assert store.student_notes(fx.classroom_id, s0) == [f"{fx.assignment_id}: Friday small group on claims"]
    assert store.student_notes("other_class", s0) == []


def test_questions_step_excluded_without_questions(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg, flagged=[fx.students[0]])
    _say(store, r.id)
    engine.complete_step(store, r.id, "overview")
    store.mark_student(r.id, "flagged", fx.students[0], "discussed", None)
    engine.complete_step(store, r.id, "student_review")
    assert _status(store, r.id)["teacher_questions"] == "excluded"
    assert engine.current_step(store, store.get(r.id)).id == "student_instructions"


def test_questions_step_needs_every_question_resolved(report_env, cfg):
    store, fx, t = report_env
    s0 = fx.students[0]
    r = _open(store, fx, t, cfg, flagged=[s0])
    _say(store, r.id)
    engine.complete_step(store, r.id, "overview")
    q1 = store.add_question(r.id, s0, "Skill gap or engagement?", "comment says bored")
    q2 = store.add_question(r.id, None, "Reteach as a class?", "6 of 9 share 9.W.1.A")
    store.mark_student(r.id, "flagged", s0, "discussed", None)
    engine.complete_step(store, r.id, "student_review")
    assert engine.current_step(store, store.get(r.id)).id == "teacher_questions"
    store.resolve_question(q1, "answered", "engagement")
    _say(store, r.id)  # a teacher's own question in between: still refused
    assert not engine.complete_step(store, r.id, "teacher_questions").ok
    store.resolve_question(q2, "dismissed", None)
    assert engine.complete_step(store, r.id, "teacher_questions").ok


def test_no_flags_no_comments_goes_overview_to_student_instructions(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg)
    _say(store, r.id)
    assert engine.complete_step(store, r.id, "overview").ok
    st = _status(store, r.id)
    assert [st[k] for k in ("student_review", "student_feedback", "teacher_questions")] == ["excluded"] * 3
    assert st["student_instructions"] == "current" and st["close_out"] == "pending"


def test_close_out_refuses_complete_step(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg)
    _say(store, r.id)
    engine.complete_step(store, r.id, "overview")
    _say(store, r.id)
    assert engine.complete_step(store, r.id, "student_instructions").ok
    res = engine.complete_step(store, r.id, "close_out")
    assert not res.ok and "close_report" in res.reason


def test_cannot_complete_non_current_step(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg, flagged=[fx.students[0]])
    res = engine.complete_step(store, r.id, "student_review")
    assert not res.ok and "overview" in res.reason


def test_unknown_step_and_closed_report_refused(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg)
    assert not engine.complete_step(store, r.id, "nope").ok
    store.set_status(r.id, "closed", NOW)
    assert not engine.complete_step(store, r.id, "overview").ok


def test_snapshot_survives_config_change(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg)
    smaller = replace(cfg, steps=tuple(s for s in cfg.steps if s.id != "student_feedback"))
    assert len(engine.snapshot(smaller)) == 5
    assert len(store.get(r.id).steps) == 6


def test_remaining_steps_text_marks_current(report_env, cfg):
    store, fx, t = report_env
    r = _open(store, fx, t, cfg, flagged=[fx.students[0]])
    text = engine.remaining_steps_text(store, store.get(r.id))
    assert "[current] Class overview" in text and "Close out" in text
    assert fx.students[0][:8] in text  # the flagged students still to cover


def test_one_open_report_per_class(report_env, cfg):
    store, fx, t = report_env
    _open(store, fx, t, cfg)
    with pytest.raises(ValueError):
        store.open(fx.classroom_id, fx.assignment2_id, t, engine.snapshot(cfg), cfg.config_hash, None, NOW)


def test_set_students_keeps_statuses_and_lists_by_student(report_env, cfg):
    store, fx, t = report_env
    s0, s1, s2 = fx.students
    r = _open(store, fx, t, cfg, flagged=[s0])
    store.mark_student(r.id, "flagged", s0, "discussed", "n")
    store.set_students(r.id, "flagged", [s0, s1])
    got = {x.student_id: x.status for x in store.students(r.id, "flagged")}
    assert got == {s0: "discussed", s1: "pending"}
    store.set_draft(r.id, s2, "Draft for s2", "rewrite", ["9.W.1.A.a"])  # on no list
    assert [(d.student_id, d.draft_body, d.draft_citations) for d in store.drafts(r.id)] == [
        (s2, "Draft for s2", ["9.W.1.A.a"])]
    store.clear_draft(r.id, s2)
    assert store.drafts(r.id) == []
    assert [x.id for x in store.list(fx.classroom_id, student_id=s1)] == [r.id]
    assert store.list(fx.classroom_id, student_id="nobody") == []
