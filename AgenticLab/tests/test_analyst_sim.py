from datetime import datetime, timezone
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver

from agentic.analyst import agent, lifecycle
from agentic.analyst.config import load_analyst_config
from agentic.analyst.data import MemoryClassData
from agentic.analyst.report import MemoryReportStore
from agentic.analyst.tools import AnalystContext
from agentic.config import Settings
from agentic.llm.fake import FakeChatModel
from agentic.summaries.models import AssignmentSummaryRow, CommentRow
from agentic.summaries.overview import load_summary_config, write_baseline_overviews
from agentic.summaries.safety import Claim, SummaryDraft
from agentic.summaries.store import MemorySummaryStore
from agentic_lab import analyst_sim
from agentic_lab.analyst_sim import (RuleAnalystModel, SimStudent, SimTeacher, StudentComment, TeacherProfile,
                                     TeacherTurn)

S = Settings(fake_llm=True)
STUDENT = "s0"


class NoLMS:
    def get_assignment(self, *_):
        raise AssertionError("not used")

    def get_submission(self, *_):
        raise AssertionError("not used")


def _chat(approve=True, comment="I was bored by the story."):
    return FakeChatModel({
        SummaryDraft: lambda _s, _u: SummaryDraft(claims=[Claim(text="Organizes ideas well.",
                                                                citations=["9.W.1.A.a"])]),
        TeacherTurn: lambda _s, u: TeacherTurn(
            message=None if "PENDING" in u else "Thanks, I'll reteach claims next week.",
            decision=("approve" if approve else "reject") if "PENDING" in u else None),
        StudentComment: lambda _s, _u: StudentComment(comment=comment),
    })


def _env(chat, students=(STUDENT,)):
    data = MemoryClassData(teachers={"c1": "t1"}, enrolled_ids={"c1": list(students)})
    deps = lifecycle.Deps(store=MemoryReportStore(), summaries=MemorySummaryStore(), data=data, chat=chat,
                          cfg=load_analyst_config(S.config_dir, S.prompts_dir),
                          summary_cfg=load_summary_config(S.config_dir), prompts_dir=S.prompts_dir)
    ctx = AnalystContext(classroom_id="c1", teacher_id="t1", deps=deps, lms=NoLMS())
    graph = agent.build_analyst(ctx, RuleAnalystModel(), InMemorySaver())

    def review(assignment_id: str) -> str:
        """Stands in for review + analyze + after-analysis: a teacher summary, a baseline overview, a report."""
        for sid in students:
            deps.summaries.add_assignment_summary(AssignmentSummaryRow(
                submission_id=uuid4(), student_id=sid, classroom_id="c1", assignment_id=assignment_id,
                audience="teacher", body=f"Teacher view of {assignment_id}", citations=["9.W.1.A.a"],
                prompt_version="v1"))
        data.reviewed.setdefault("c1", []).append((assignment_id, datetime.now(timezone.utc)))
        write_baseline_overviews(chat, deps.summaries, data.concepts, "c1", list(students), deps.summary_cfg,
                                 S.prompts_dir)
        lifecycle.on_analysis(deps, "c1", datetime.now(timezone.utc))
        return assignment_id

    teacher = SimTeacher(chat, TeacherProfile(persona="A ninth-grade ELA teacher.", plans="Reteach claims.",
                                              approves="Approves saves that match the plan."))
    sims = {sid: SimStudent(chat, persona="A ninth grader.", engagement_note="bored by the story")
            for sid in students}
    return analyst_sim.Scenario(ctx=ctx, graph=graph, review=review, teacher=teacher, students=sims)


def test_scenario_closes_each_report(tmp_path):
    sc = _env(_chat())
    path = analyst_sim.run_scenario(sc, ["a1", "a2"], max_turns=12, reports_dir=tmp_path)
    text = path.read_text(encoding="utf-8")
    assert text.count("Report closed (closed)") == 2
    assert "**analyst:**" in text and "**teacher:**" in text


def test_max_turns_closes_incomplete(tmp_path):
    sc = _env(_chat(approve=False))
    path = analyst_sim.run_scenario(sc, ["a1"], max_turns=4, reports_dir=tmp_path)
    assert "Report closed (incomplete)" in path.read_text(encoding="utf-8")
    assert sc.ctx.deps.store.get_open("c1") is None


def test_student_comment_reaches_next_overview_prompt(tmp_path):
    chat = _chat()
    sc = _env(chat)
    analyst_sim.run_scenario(sc, ["a1", "a2"], max_turns=12, reports_dir=tmp_path)
    overview_prompts = [u for schema, _s, u in chat.calls if schema is SummaryDraft and "Mode:" in u]
    assert any("bored by the story" in u for u in overview_prompts)
    assert [x.student_id for r in sc.ctx.deps.store.list("c1")
            for x in sc.ctx.deps.store.students(r.id, "commenter")] == [STUDENT]


def test_teacher_prompt_shows_pending_write():
    chat = _chat()
    teacher = SimTeacher(chat, TeacherProfile(persona="p", plans="q", approves="r"))
    turn = teacher.reply([{"role": "analyst", "text": "May I close?"}], {"tool": "close_report", "args": {}})
    assert turn.decision == "approve"
    assert "close_report" in chat.calls[-1][2] and "May I close?" in chat.calls[-1][2]


def test_the_teacher_remembers_its_own_card_decisions(tmp_path):
    # A sim teacher approved a save_overviews card, then said "I did not authorize that save": its decisions never
    # reached the conversation it reads.
    chat = _chat(approve=False)  # a rejected close keeps the report going, so the teacher speaks again
    sc = _env(chat)
    analyst_sim.run_scenario(sc, ["a1"], max_turns=6, reports_dir=tmp_path)
    prompts = [u for schema, _s, u in chat.calls if schema is TeacherTurn]
    first = next(i for i, u in enumerate(prompts) if "PENDING" in u)
    later = prompts[first + 1:]
    assert later and all("teacher: [You rejected the close_report card]" in u for u in later)


def test_a_teacher_who_goes_to_check_offline_gets_one_more_analyst_reply_then_the_report_ends(tmp_path):
    # The sim teacher can't leave and come back: "I'll check it in SASS myself" looped until the stall guard.
    chat = _chat()
    chat._handlers[TeacherTurn] = lambda _s, u: TeacherTurn(
        decision="reject" if "PENDING" in u else None,
        message=None if "PENDING" in u else "I'll read segment 6 in the LMS myself first.", leaving=True)
    sc = _env(chat)
    text = analyst_sim.run_scenario(sc, ["a1"], max_turns=12, reports_dir=tmp_path).read_text(encoding="utf-8")
    assert "_The teacher leaves to check something outside the chat._" in text
    assert "Report closed (incomplete) after 2 turns." in text
    assert "leaving" in analyst_sim._template("sim_teacher.v1")


def test_teacher_who_leaves_ends_the_report_incomplete(tmp_path):
    chat = _chat()
    chat._handlers[TeacherTurn] = lambda _s, _u: TeacherTurn(message=None, decision=None)
    sc = _env(chat)
    path = analyst_sim.run_scenario(sc, ["a1"], max_turns=12, reports_dir=tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "_The teacher leaves the chat._" in text and "Report closed (incomplete) after 1 turns." in text


def test_an_empty_analyst_reply_is_shown_with_its_stop_reason(tmp_path):
    from langchain_core.messages import AIMessage

    class Silent(RuleAnalystModel):
        def _next(self, last):
            return AIMessage(content="", response_metadata={"stop_reason": "max_tokens"})

    sc = _env(_chat())
    sc.graph = agent.build_analyst(sc.ctx, Silent(), InMemorySaver())
    text = analyst_sim.run_scenario(sc, ["a1"], max_turns=2, reports_dir=tmp_path).read_text(encoding="utf-8")
    assert "_The analyst gave no reply (stop reason: max_tokens)._" in text


def test_a_report_that_stalls_ends_after_four_turns_without_progress(tmp_path):
    # Two models agreeing to "keep it open until I check" can talk forever; no tool call or approval is a stall.
    from langchain_core.messages import AIMessage

    class Chatty(RuleAnalystModel):
        def _next(self, last):
            return AIMessage(content="Understood, the report stays open until you check.")

    sc = _env(_chat())
    sc.graph = agent.build_analyst(sc.ctx, Chatty(), InMemorySaver())
    text = analyst_sim.run_scenario(sc, ["a1"], max_turns=12, reports_dir=tmp_path).read_text(encoding="utf-8")
    assert "_No progress in 4 turns (no tool call or approval); the sim ends this report._" in text
    assert "Report closed (incomplete) after 4 turns." in text


def test_a_failed_run_still_writes_its_transcript_and_reraises(tmp_path):
    import pytest

    sc = _env(_chat())

    def broken(_assignment):
        raise RuntimeError("model said no")

    sc.review = broken
    with pytest.raises(RuntimeError):
        analyst_sim.run_scenario(sc, ["a1"], max_turns=4, reports_dir=tmp_path)
    [path] = tmp_path.glob("analyst-sim-*.md")
    assert "_Stopped by RuntimeError._" in path.read_text(encoding="utf-8")


def test_each_student_comments_and_gets_an_overview(tmp_path):
    sc = _env(_chat(), students=("s0", "s1"))
    text = analyst_sim.run_scenario(sc, ["a1", "a2"], max_turns=12, reports_dir=tmp_path).read_text(encoding="utf-8")
    assert "students s0, s1" in text.splitlines()[0]
    for sid in ("s0", "s1"):
        assert f"**student {sid} (on a1):**" in text
        assert f"_Overview of {sid} before the report (auto):_" in text
        assert f"_Overview of {sid} after the report" in text


def test_transcript_shows_the_instructions_a_summary_followed():
    sc = _env(_chat())
    sc.review("a1")
    deps = sc.ctx.deps
    teacher = deps.summaries.teacher_summaries_for_assignment("c1", "a1")[0]
    deps.summaries.add_comment(CommentRow(target_type="assignment_summary", target_id=teacher.id,
                                          author_role="teacher", author_id="t1", body="Ask which quote proves it.",
                                          for_student=True, via="analyst"))
    lifecycle.close_incomplete(deps, deps.store.get_open("c1").id, datetime.now(timezone.utc))
    lines: list[str] = []
    analyst_sim._student_comment(sc, STUDENT, "a1", lines)
    text = "".join(lines)
    assert text.index("_Teacher instructions for s0 on a1:_ Ask which quote proves it.") < text.index("_Summary s0")


def test_transcript_shows_the_summary_each_student_answers(tmp_path):
    sc = _env(_chat(), students=("s0", "s1"))
    text = analyst_sim.run_scenario(sc, ["a1", "a2"], max_turns=12, reports_dir=tmp_path).read_text(encoding="utf-8")
    for sid in ("s0", "s1"):
        body = [r.body for r in sc.ctx.deps.summaries.student_summaries("c1", "a1") if r.student_id == sid][-1]
        shown = text.index(f"_Summary {sid} received for a1:_ {body}")
        assert shown < text.index(f"**student {sid} (on a1):**")


def test_prompt_check_reads_the_analyst_replies_token_counts():
    from langchain_core.messages import AIMessage, HumanMessage

    msgs = [HumanMessage("hi"), AIMessage("a", usage_metadata={"input_tokens": 40_000, "output_tokens": 10,
                                                               "total_tokens": 40_010}),
            AIMessage("b"), AIMessage("c", usage_metadata={"input_tokens": 120_000, "output_tokens": 5,
                                                           "total_tokens": 120_005})]
    assert analyst_sim.prompt_sizes(msgs) == [40_000, 120_000]
    line = analyst_sim.prompt_line([40_000, 120_000])
    assert "largest 120,000" in line and "2 model calls" in line and "1 above the 100K price tier" in line
    assert "not reported" in analyst_sim.prompt_line([])


def test_each_report_and_the_run_get_a_prompt_check(tmp_path):
    sc = _env(_chat())
    text = analyst_sim.run_scenario(sc, ["a1", "a2"], max_turns=12, reports_dir=tmp_path).read_text(encoding="utf-8")
    assert text.count("_Analyst prompt size:") == 2
    assert "## Analyst prompt check" in text
