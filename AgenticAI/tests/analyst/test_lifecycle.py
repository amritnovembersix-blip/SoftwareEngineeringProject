from datetime import datetime, timedelta, timezone

import pytest

from agentic.analyst import engine, lifecycle
from agentic.analyst.data import MemoryClassData
from agentic.analyst.report import MemoryReportStore
from agentic.config import Settings
from agentic.llm.fake import FakeChatModel
from agentic.summaries.models import AssignmentSummaryRow, CommentRow
from agentic.summaries.overview import load_summary_config
from agentic.summaries.safety import Claim, SummaryDraft
from agentic.summaries.store import MemorySummaryStore

S = Settings(fake_llm=True)
T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


def _chat():
    return FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(
        claims=[Claim(text="You organized your ideas well.", citations=["9.W.1.A.a"])])})


@pytest.fixture
def deps(cfg):
    data = MemoryClassData(teachers={"c1": "t1"}, enrolled_ids={"c1": ["s0", "s1", "s2"]})
    return lifecycle.Deps(store=MemoryReportStore(), summaries=MemorySummaryStore(), data=data, chat=_chat(),
                          cfg=cfg, summary_cfg=load_summary_config(S.config_dir), prompts_dir=S.prompts_dir)


def _review(deps, assignment_id, at, flagged=()):
    deps.data.reviewed.setdefault("c1", []).append((assignment_id, at))
    deps.data.flagged[("c1", assignment_id)] = list(flagged)


def _teacher_summary(deps, student, assignment_id):
    from uuid import uuid4
    return deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=uuid4(), student_id=student, classroom_id="c1", assignment_id=assignment_id,
        audience="teacher", body=f"Teacher view of {student}", citations=["9.W.1.A.a"], prompt_version="v1"))


def test_no_reviewed_assignment_opens_nothing(deps):
    assert lifecycle.on_analysis(deps, "c1", T0) is None
    assert deps.store.get_open("c1") is None


def test_new_assignment_opens_report_with_lists(deps):
    _review(deps, "a1", T0, flagged=["s0"])
    sid = _teacher_summary(deps, "s1", "a0")
    deps.summaries.add_comment(CommentRow(target_type="assignment_summary", target_id=sid, author_role="student",
                                          author_id="s1", body="this was hard", created_at=T0))
    r = lifecycle.on_analysis(deps, "c1", T0 + timedelta(hours=1))
    assert r.assignment_id == "a1" and r.teacher_id == "t1" and r.status == "open"
    assert [x.student_id for x in deps.store.students(r.id, "flagged")] == ["s0"]
    assert [x.student_id for x in deps.store.students(r.id, "commenter")] == ["s1"]
    assert r.config_hash == deps.cfg.config_hash


def test_same_assignment_extends_lists_and_keeps_statuses(deps):
    _review(deps, "a1", T0, flagged=["s0"])
    r = lifecycle.on_analysis(deps, "c1", T0)
    deps.store.mark_student(r.id, "flagged", "s0", "discussed", "n")
    _review(deps, "a1", T0 + timedelta(hours=2), flagged=["s0", "s2"])
    again = lifecycle.on_analysis(deps, "c1", T0 + timedelta(hours=3))
    assert again.id == r.id
    assert {x.student_id: x.status for x in deps.store.students(r.id, "flagged")} == {
        "s0": "discussed", "s2": "pending"}


def test_closed_report_not_reopened_without_a_newer_review(deps):
    _review(deps, "a1", T0, flagged=["s0"])
    r = lifecycle.on_analysis(deps, "c1", T0 + timedelta(hours=1))
    lifecycle.close_incomplete(deps, r.id, T0 + timedelta(hours=2))
    assert lifecycle.on_analysis(deps, "c1", T0 + timedelta(hours=3)) is None


def test_newer_assignment_closes_old_incomplete_and_carries(deps):
    _review(deps, "a1", T0, flagged=["s0", "s1"])
    old = lifecycle.on_analysis(deps, "c1", T0)
    deps.store.mark_student(old.id, "flagged", "s1", "discussed", None)
    qid = deps.store.add_question(old.id, "s0", "Skill gap or engagement?", "comment says bored")
    _review(deps, "a2", T0 + timedelta(days=2), flagged=["s2"])
    new = lifecycle.on_analysis(deps, "c1", T0 + timedelta(days=2))
    assert deps.store.get(old.id).status == "incomplete"
    assert new.carried_from == old.id and new.assignment_id == "a2"
    assert {x.student_id for x in deps.store.students(new.id, "flagged")} == {"s0", "s2"}  # s0 carried, s1 done
    assert [q.question for q in deps.store.questions(new.id)] == ["Skill gap or engagement?"]
    assert next(q for q in deps.store.questions(old.id) if q.id == qid).status == "dismissed"


def test_stale_after_7_days(deps):
    _review(deps, "a1", T0)
    r = lifecycle.on_analysis(deps, "c1", T0)
    assert lifecycle.close_if_stale(deps, "c1", T0 + timedelta(days=7))
    assert deps.store.get(r.id).status == "incomplete"


def test_not_stale_at_6_days(deps):
    _review(deps, "a1", T0)
    r = lifecycle.on_analysis(deps, "c1", T0)
    assert not lifecycle.close_if_stale(deps, "c1", T0 + timedelta(days=6))
    assert deps.store.get(r.id).status == "open"


def test_incomplete_close_saves_drafts_not_reviewed_and_releases(deps):
    _review(deps, "a1", T0, flagged=["s0"])
    _teacher_summary(deps, "s0", "a1")
    r = lifecycle.on_analysis(deps, "c1", T0)
    deps.store.set_draft(r.id, "s0", "Draft for s0", "rewrite", ["9.W.1.A.a"])
    lifecycle.close_incomplete(deps, r.id, T0 + timedelta(days=1))
    ov = deps.summaries.latest_overview("s0", "c1")
    assert (ov.body, ov.source, ov.report_id, ov.citations) == ("Draft for s0", "not_reviewed", r.id, ["9.W.1.A.a"])
    assert [x.released_at for x in deps.summaries.student_summaries("c1", "a1")] == [T0 + timedelta(days=1)]
    done = deps.store.get(r.id)
    assert done.status == "incomplete" and done.closed_at == T0 + timedelta(days=1)
    assert {s.status for s in done.steps} <= {"skipped", "excluded", "done"}


def test_complete_close_saves_unapproved_drafts_as_not_reviewed(deps):
    # The close confirmation shows no drafts, so a draft the teacher never approved through save_overviews
    # must not be labelled as reviewed by them.
    _review(deps, "a1", T0)
    _teacher_summary(deps, "s0", "a1")
    r = lifecycle.on_analysis(deps, "c1", T0)
    deps.store.set_draft(r.id, "s0", "Draft for s0", "update", ["9.W.1.A.a"])
    lifecycle.close_complete(deps, r.id, T0 + timedelta(hours=1))
    ov = deps.summaries.latest_overview("s0", "c1")
    assert (ov.source, ov.mode, ov.report_id) == ("not_reviewed", "update", r.id)
    done = deps.store.get(r.id)
    assert done.status == "closed"
    assert next(s for s in done.steps if s.id == "close_out").status == "done"
    assert deps.summaries.student_summaries("c1", "a1")[0].released_at is not None


def test_close_on_a_closed_report_does_nothing(deps):
    _review(deps, "a1", T0)
    r = lifecycle.on_analysis(deps, "c1", T0)
    lifecycle.close_complete(deps, r.id, T0)
    lifecycle.close_incomplete(deps, r.id, T0 + timedelta(days=1))
    assert deps.store.get(r.id).status == "closed"


def test_on_analysis_keeps_engine_usable(deps):
    _review(deps, "a1", T0, flagged=["s0"])
    r = lifecycle.on_analysis(deps, "c1", T0)
    assert engine.current_step(deps.store, deps.store.get(r.id)).id == "overview"


def test_start_report_opens_carries_and_refuses_a_duplicate(deps):
    _review(deps, "a1", T0, flagged=["s0"])
    old = lifecycle.on_analysis(deps, "c1", T0)
    with pytest.raises(ValueError):
        lifecycle.start_report(deps, "c1", "a1", T0)
    new = lifecycle.start_report(deps, "c1", "a2", T0 + timedelta(hours=1))
    assert new.assignment_id == "a2" and new.carried_from == old.id
    assert deps.store.get(old.id).status == "incomplete"
    assert [x.student_id for x in deps.store.students(new.id, "flagged")] == ["s0"]  # carried pending student


def test_unknown_classroom_has_no_teacher(deps):
    assert deps.data.teacher_of("nope") is None


def test_late_review_of_an_earlier_assignment_keeps_the_open_report(deps):
    deps.data.due = {"a3": T0, "a5": T0 + timedelta(days=14)}
    _review(deps, "a5", T0 + timedelta(days=14), flagged=["s0"])
    open5 = lifecycle.on_analysis(deps, "c1", T0 + timedelta(days=14))
    _review(deps, "a3", T0 + timedelta(days=15), flagged=["s1"])  # a late a3 essay, reviewed after a5
    again = lifecycle.on_analysis(deps, "c1", T0 + timedelta(days=15))
    assert again.id == open5.id and again.assignment_id == "a5" and again.status == "open"


def test_comment_written_while_a_report_is_open_reaches_the_next_report(deps):
    sid = _teacher_summary(deps, "s1", "a0")
    _review(deps, "a1", T0)
    first = lifecycle.on_analysis(deps, "c1", T0)
    lifecycle.close_incomplete(deps, first.id, T0 + timedelta(hours=1))
    _review(deps, "a2", T0 + timedelta(days=1))
    second = lifecycle.on_analysis(deps, "c1", T0 + timedelta(days=1))
    deps.summaries.add_comment(CommentRow(target_type="assignment_summary", target_id=sid, author_role="student",
                                          author_id="s1", body="late thought", created_at=T0 + timedelta(days=2)))
    lifecycle.close_incomplete(deps, second.id, T0 + timedelta(days=3))
    _review(deps, "a3", T0 + timedelta(days=4))
    third = lifecycle.on_analysis(deps, "c1", T0 + timedelta(days=4))
    assert [x.student_id for x in deps.store.students(third.id, "commenter")] == ["s1"]
