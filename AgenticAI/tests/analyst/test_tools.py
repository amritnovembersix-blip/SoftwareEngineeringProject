from agentic.analyst import engine, lifecycle, tools
from agentic.summaries.models import AssignmentSummaryRow, OverviewRow

from .conftest import T0


def _by_name(ctx):
    return {t.name: t for t in tools.build_tools(ctx)}


def _open(ctx):
    return lifecycle.on_analysis(ctx.deps, "c1", T0)


def test_assignment_defaults_to_the_open_report(ctx):
    ctx.deps.data.overviews[("c1", "a1")] = {"assignment_id": "a1", "reviewed": 2, "growth_areas": []}
    _open(ctx)
    t = _by_name(ctx)
    assert t["get_report_status"].invoke({})["assignment_id"] == "a1"
    assert t["get_class_assignment_overview"].invoke({})["reviewed"] == 2


def test_an_unknown_assignment_is_an_error_naming_the_open_one(ctx):
    # A guessed id (the LMS file id, say) must not read as "0 reviewed" or "no findings".
    _open(ctx)
    t = _by_name(ctx)
    for name, args in (("get_class_assignment_overview", {"assignment_id": "ela9v2-a01"}),
                       ("get_findings", {"student_id": "s0", "assignment_id": "ela9v2-a01"}),
                       ("get_submission_excerpt", {"student_id": "s0", "assignment_id": "ela9v2-a01", "segment": 1})):
        out = t[name].invoke(args)
        assert "ela9v2-a01" in out["error"] and "'a1'" in out["error"], name


def test_tool_names_match_groups(ctx):
    assert set(_by_name(ctx)) == set(tools.READ_TOOLS + tools.REPORT_TOOLS + tools.WRITE_TOOLS)
    assert len(tools.READ_TOOLS + tools.REPORT_TOOLS + tools.WRITE_TOOLS) == len(_by_name(ctx))


def test_excerpt_is_wrapped_and_not_stored(ctx):
    before = (len(ctx.deps.summaries.summaries), len(ctx.deps.summaries.overviews), len(ctx.deps.summaries.comments))
    out = _by_name(ctx)["get_submission_excerpt"].invoke({"student_id": "s0", "assignment_id": "a1", "segment": 2})
    assert out["excerpt"].startswith("<student_submission>") and "Second" in out["excerpt"]
    assert out["excerpt"].count("<student_submission>") == 1  # the student's own tag was stripped
    assert ctx.lms.fetched == ["u-s0"]
    assert before == (len(ctx.deps.summaries.summaries), len(ctx.deps.summaries.overviews),
                      len(ctx.deps.summaries.comments))


def test_excerpt_out_of_range(ctx):
    out = _by_name(ctx)["get_submission_excerpt"].invoke({"student_id": "s0", "assignment_id": "a1", "segment": 9})
    assert "error" in out


def test_other_class_student_refused(ctx):
    t = _by_name(ctx)
    for name, args in [("get_findings", {"student_id": "x0", "assignment_id": "a1"}),
                       ("get_student_overview", {"student_id": "x0"}),
                       ("get_submission_excerpt", {"student_id": "x0", "assignment_id": "a1", "segment": 1}),
                       ("draft_overview", {"student_id": "x0", "mode": "rewrite"})]:
        assert "not in this class" in t[name].invoke(args)["error"], name


def test_complete_step_returns_engine_reason(ctx):
    _open(ctx)
    out = _by_name(ctx)["complete_step"].invoke({"step_id": "overview"})
    assert out["ok"] is False and "teacher" in out["reason"]


def test_report_tools_without_open_report(ctx):
    out = _by_name(ctx)["get_report_status"].invoke({})
    assert out["open"] is False
    assert "error" in _by_name(ctx)["mark_student"].invoke({"student_id": "s0", "status": "discussed", "note": "n"})


def test_mark_student_and_status(ctx):
    r = _open(ctx)
    t = _by_name(ctx)
    assert t["mark_student"].invoke({"student_id": "s0", "status": "discussed", "note": "conference"})["ok"]
    assert ctx.deps.store.students(r.id, "flagged")[0].status == "discussed"
    status = t["get_report_status"].invoke({})
    assert status["open"] and status["current_step"] == "overview" and "Class overview" in status["steps"]
    assert status["to_cover"] == []  # the overview step has no student list


def test_status_lists_students_to_cover_with_full_ids(ctx):
    r = _open(ctx)
    engine.note_agent_reply(ctx.deps.store, r.id)
    engine.note_teacher_message(ctx.deps.store, r.id)
    engine.complete_step(ctx.deps.store, r.id, "overview")
    status = _by_name(ctx)["get_report_status"].invoke({})
    assert status["current_step"] == "student_review" and status["to_cover"] == ["s0"]


def test_questions_round_trip(ctx):
    r = _open(ctx)
    t = _by_name(ctx)
    qid = t["log_question"].invoke({"question": "Reteach as a class?", "reason": "2 of 2 share 9.W.1.A"})["id"]
    assert t["resolve_question"].invoke({"question_id": qid, "status": "answered", "answer": "yes"})["ok"]
    assert ctx.deps.store.questions(r.id)[0].status == "answered"


def test_draft_overview_stores_a_draft(ctx):
    r = _open(ctx)
    ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id="s0", classroom_id="c1", assignment_id="a1",
        audience="teacher", body="Teacher view", citations=["9.W.1.A.a"], prompt_version="v1"))
    out = _by_name(ctx)["draft_overview"].invoke({"student_id": "s0", "mode": "rewrite",
                                                  "teacher_note": "focus on evidence"})
    assert out["draft"] == "Organizes ideas well." and out["citations"] == ["9.W.1.A.a"]
    assert ctx.deps.store.drafts(r.id)[0].draft_body == "Organizes ideas well."
    assert "focus on evidence" in ctx.deps.chat.calls[-1][2]


def test_report_notes_stay_on_the_report_and_out_of_the_overview(ctx):
    # The teacher can ask about a recorded plan later (get_report); the overview tracks the student's work alone.
    r = _open(ctx)
    ctx.deps.store.mark_student(r.id, "flagged", "s0", "discussed", "one-on-one if it persists")
    ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id="s0", classroom_id="c1", assignment_id="a1",
        audience="teacher", body="Teacher view", citations=["9.W.1.A.a"], prompt_version="v1"))
    t = _by_name(ctx)
    t["draft_overview"].invoke({"student_id": "s0", "mode": "update"})
    assert "one-on-one" not in ctx.deps.chat.calls[-1][2]
    notes = [x["note"] for x in t["get_report"].invoke({"report_id": str(r.id)})["students"]]
    assert "one-on-one if it persists" in notes


def test_save_overviews_needs_the_text_the_teacher_approves(ctx):
    # The approval card shows the tool's args, so an overview saved as teacher-reviewed must carry its text there.
    r = _open(ctx)
    ctx.deps.store.set_draft(r.id, "s1", "Draft s1", "update", ["9.W.1.A.a"])
    out = _by_name(ctx)["save_overviews"].invoke({"overviews": [
        {"student_id": "s0", "text": "Teacher-approved text", "mode": "rewrite"}, {"student_id": "s1"}]})
    assert out["approved_by_teacher"] is True and out["saved"] == 1 and out["problems"] == [
        "s1: give the overview text, so the teacher sees what they approve"]
    s0 = ctx.deps.summaries.latest_overview("s0", "c1")
    assert (s0.body, s0.source, s0.report_id) == ("Teacher-approved text", "teacher_reviewed", r.id)
    assert ctx.deps.summaries.latest_overview("s1", "c1") is None
    assert [x.student_id for x in ctx.deps.store.drafts(r.id)] == ["s1"]


def test_save_teacher_comment(ctx):
    sid = ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id="s0", classroom_id="c1", assignment_id="a1",
        audience="teacher", body="Teacher view", citations=[], prompt_version="v1"))
    out = _by_name(ctx)["save_teacher_comment"].invoke({"target_type": "assignment_summary", "target_id": str(sid),
                                                        "text": "Reread chapter 3"})
    assert out["ok"] and out["approved_by_teacher"] is True
    c = ctx.deps.summaries.comments_on("assignment_summary", sid)[0]
    assert (c.author_id, c.via, c.for_student) == ("t1", "analyst", False)


def test_a_teacher_comment_is_never_a_student_instruction(ctx):
    # A module sim saved checklists and segment numbers as instructions through save_teacher_comment(for_student),
    # past the one-per-student cap and repeat check; instructions go through save_student_instructions only.
    assert "for_student" not in _by_name(ctx)["save_teacher_comment"].args


def test_teacher_disagreement_is_recorded_on_the_finding(ctx):
    ctx.deps.data.finding_rows[("c1", "s0", "a1")] = [{"id": "f1", "code": "9.W.1.A.a", "summary": "x"}]
    t = _by_name(ctx)
    out = t["record_finding_response"].invoke({"finding_id": "f1", "stance": "disagree", "reason": "misread"})
    assert out["ok"] and out["approved_by_teacher"] is True
    got = t["get_findings"].invoke({"student_id": "s0", "assignment_id": "a1"})["findings"][0]
    assert (got["id"], got["stance"], got["response_reason"]) == ("f1", "disagree", "misread")
    assert ctx.deps.data.responses["f1"][-1][:2] == ("t1", "disagree")


def test_an_overruled_finding_is_kept_from_the_student_summary_at_close(ctx):
    ctx.deps.data.finding_rows[("c1", "s0", "a1")] = [{"id": "f1", "code": "9.W.1.A.a", "summary": "x"}]
    ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id="s0", classroom_id="c1", assignment_id="a1",
        audience="teacher", body="Teacher view", citations=["9.W.1.A.a"], prompt_version="v1"))
    r = _open(ctx)
    _by_name(ctx)["record_finding_response"].invoke({"finding_id": "f1", "stance": "dismiss", "reason": "minor"})
    lifecycle.close_incomplete(ctx.deps, r.id, T0)
    prompt = next(u for _s, _sys, u in ctx.deps.chat.calls if "Teacher view" in u)
    assert "never mention them): 9.W.1.A.a" in prompt
    assert ctx.deps.summaries.student_summaries("c1", "a1") == []  # its only claim cited the overruled code


def test_finding_response_refusals(ctx):
    ctx.deps.data.finding_rows[("c1", "s0", "a1")] = [{"id": "f1", "code": "9.W.1.A.a", "summary": "x"}]
    ctx.deps.data.finding_rows[("c2", "s0", "a9")] = [{"id": "f9", "code": "9.W.1.A.a", "summary": "x"}]
    tool = _by_name(ctx)["record_finding_response"]
    assert "reason" in tool.invoke({"finding_id": "f1", "stance": "dismiss", "reason": " "})["error"]
    assert tool.invoke({"finding_id": "f9", "stance": "agree", "reason": ""}) == {
        "error": "no such finding in this class"}
    assert tool.invoke({"finding_id": "f1", "stance": "agree", "reason": ""})["ok"]  # agree needs no reason


def test_read_tools_give_the_ids_a_comment_targets(ctx):
    # Without them the model invents a target_id, and the approved comment is refused.
    ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id="s0", classroom_id="c1", assignment_id="a1",
        audience="teacher", body="Teacher view", citations=[], prompt_version="v1"))
    ctx.deps.summaries.add_overview(OverviewRow(student_id="s0", classroom_id="c1", body="Overview", citations=[],
                                                source="auto", mode="rewrite"))
    t = _by_name(ctx)
    sid = t["get_assignment_summaries"].invoke({"student_id": "s0"})["summaries"][0]["id"]
    oid = t["get_student_overview"].invoke({"student_id": "s0"})["id"]
    for target_type, target_id in (("assignment_summary", sid), ("student_overview", oid)):
        assert t["save_teacher_comment"].invoke({"target_type": target_type, "target_id": target_id,
                                                 "text": "x"})["ok"], target_type


def test_save_teacher_comment_refuses_another_class_target(ctx):
    sid = ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id="s0", classroom_id="other-class", assignment_id="a1",
        audience="teacher", body="Teacher view", citations=[], prompt_version="v1"))
    tool = _by_name(ctx)["save_teacher_comment"]
    out = tool.invoke({"target_type": "assignment_summary", "target_id": str(sid), "text": "x"})
    assert out == {"error": "no such assignment_summary in this class"}
    assert tool.invoke({"target_type": "student_overview", "target_id": "not-a-uuid", "text": "x"}) == {
        "error": "no such student_overview in this class"}
    assert ctx.deps.summaries.comments_on("assignment_summary", sid) == []


def test_close_report_refused_before_close_out(ctx):
    r = _open(ctx)
    out = _by_name(ctx)["close_report"].invoke({})
    assert out["ok"] is False and "close_out" in out["reason"]
    assert ctx.deps.store.get(r.id).status == "open"


def test_close_report_at_close_out(ctx):
    ctx.deps.data.flagged[("c1", "a1")] = []
    r = _open(ctx)
    engine.note_agent_reply(ctx.deps.store, r.id)
    engine.note_teacher_message(ctx.deps.store, r.id)
    engine.complete_step(ctx.deps.store, r.id, "overview")
    engine.note_agent_reply(ctx.deps.store, r.id)
    engine.note_teacher_message(ctx.deps.store, r.id)
    engine.complete_step(ctx.deps.store, r.id, "student_instructions")
    out = _by_name(ctx)["close_report"].invoke({})
    assert out["ok"] and out["approved_by_teacher"] is True  # the tool runs only after the approval card
    assert ctx.deps.store.get(r.id).status == "closed"


def test_past_reports_filter_by_student(ctx):
    r = _open(ctx)
    lifecycle.close_incomplete(ctx.deps, r.id, T0)
    t = _by_name(ctx)
    assert [x["id"] for x in t["list_past_reports"].invoke({"student_id": "s0"})["reports"]] == [str(r.id)]
    assert t["list_past_reports"].invoke({"student_id": "s1"})["reports"] == []
    got = t["get_report"].invoke({"report_id": str(r.id)})
    assert got["status"] == "incomplete" and got["students"][0]["student_id"] == "s0"


def test_get_report_from_other_class_refused(ctx):
    other = ctx.deps.store.open("c2", "a9", "t2", engine.snapshot(ctx.deps.cfg), "h", None, T0)
    assert "error" in _by_name(ctx)["get_report"].invoke({"report_id": str(other.id)})


def test_other_class_assignment_gives_nothing(ctx):
    # s0 is in c1; a9 is an assignment of another class s0 is also in. c1's analyst must not read it.
    ctx.deps.data.finding_rows[("c2", "s0", "a9")] = [{"code": "9.W.1.A.a", "summary": "x"}]
    ctx.deps.data.refs[("c2", "s0", "a9")] = ctx.deps.data.refs[("c1", "s0", "a1")]
    t = _by_name(ctx)
    assert t["get_findings"].invoke({"student_id": "s0", "assignment_id": "a9"}) == {
        "error": "no assignment 'a9' in this class"}
    assert "error" in t["get_submission_excerpt"].invoke({"student_id": "s0", "assignment_id": "a9", "segment": 1})
    assert ctx.lms.fetched == []


def test_excerpt_is_capped_to_a_short_quote(ctx):
    # The excerpt stays in the checkpointed conversation, so it must be a short quote, never a whole paragraph.
    ctx.segment_fn = lambda _sub, _a: [" ".join(f"w{i}" for i in range(500))]
    out = _by_name(ctx)["get_submission_excerpt"].invoke({"student_id": "s0", "assignment_id": "a1", "segment": 1})
    words = out["excerpt"].removeprefix("<student_submission>").removesuffix("</student_submission>").split()
    assert len(words) == ctx.deps.cfg.excerpt_max_words + 1 and words[-1] == "…"
    assert out["truncated"] is True


def _teacher_summary(ctx, student, aid="a1"):
    return ctx.deps.summaries.add_assignment_summary(AssignmentSummaryRow(
        submission_id=__import__("uuid").uuid4(), student_id=student, classroom_id="c1", assignment_id=aid,
        audience="teacher", body=f"Teacher view of {student}", citations=["9.W.1.A.a"], prompt_version="v1"))


def test_instruction_groups_are_students_sharing_a_live_finding(ctx):
    rows = ctx.deps.data.finding_rows
    rows[("c1", "s0", "a1")] = [{"id": "f1", "code": "9-10.RL.1.A", "confidence": 0.9},
                                {"id": "f2", "code": "5.L.1.B.b", "confidence": 0.9}]
    rows[("c1", "s1", "a1")] = [{"id": "f3", "code": "9-10.RL.1.A", "confidence": 0.85},
                                {"id": "f4", "code": "5.L.1.B.b", "confidence": 0.9},
                                {"id": "f5", "code": "9-10.RL.1.D", "confidence": 0.9}]
    ctx.deps.data.descriptions["9-10.RL.1.A"] = "Cite evidence"
    ctx.deps.data.overviews[("c1", "a1")] = {"assignment_id": "a1", "title": "Quiz", "submission_type": "quiz"}
    ctx.deps.data.responses["f4"] = [("t1", "dismiss", "minor")]  # overruled: s1 leaves the 5.L.1.B.b group
    _open(ctx)
    out = _by_name(ctx)["suggest_instruction_groups"].invoke({})
    assert out["assignment_id"] == "a1" and out["students"] == ["s0", "s1"]
    assert out["submission_type"] == "quiz"  # so a question fits the work (no quotes in a quiz)
    assert out["groups"] == [{"codes": ["9-10.RL.1.A"], "descriptions": ["Cite evidence"], "students": ["s0", "s1"]}]
    assert out["not_in_a_group"] == []


def test_codes_shared_by_the_same_students_make_one_group(ctx):
    rows = ctx.deps.data.finding_rows
    for s in ("s0", "s1"):
        rows[("c1", s, "a1")] = [{"id": f"{s}b", "code": "5.L.1.B.b", "confidence": 0.9},
                                 {"id": f"{s}c", "code": "5.L.1.B.c", "confidence": 0.9}]
    ctx.deps.data.enrolled_ids["c1"] = ["s0", "s1", "s2"]
    _open(ctx)
    out = _by_name(ctx)["suggest_instruction_groups"].invoke({})
    assert [(g["codes"], g["students"]) for g in out["groups"]] == [(["5.L.1.B.b", "5.L.1.B.c"], ["s0", "s1"])]
    assert out["not_in_a_group"] == ["s2"]  # for a class-wide question


def test_a_student_in_two_groups_is_suggested_for_the_one_with_their_strongest_finding(ctx):
    rows = ctx.deps.data.finding_rows
    rows[("c1", "s0", "a1")] = [{"id": "1", "code": "A", "confidence": 0.95}, {"id": "2", "code": "B", "confidence": 0.8}]
    rows[("c1", "s1", "a1")] = [{"id": "3", "code": "A", "confidence": 0.9}]
    rows[("c1", "s2", "a1")] = [{"id": "4", "code": "B", "confidence": 0.9}]
    rows[("c1", "s3", "a1")] = [{"id": "5", "code": "B", "confidence": 0.9}]
    ctx.deps.data.enrolled_ids["c1"] = ["s0", "s1", "s2", "s3"]
    _open(ctx)
    out = _by_name(ctx)["suggest_instruction_groups"].invoke({})
    assert sorted((g["codes"][0], g["students"]) for g in out["groups"]) == [("A", ["s0", "s1"]), ("B", ["s2", "s3"])]


def test_a_student_gets_one_instruction_per_report_unless_the_teacher_replaces_it(ctx):
    sid = _teacher_summary(ctx, "s0")
    _open(ctx)
    save = _by_name(ctx)["save_student_instructions"]
    assert save.invoke({"text": "Ask which quote proves it.", "students": ["s0"]})["students"] == ["s0"]
    out = save.invoke({"text": "Ask about the comma rule.", "students": ["s0"]})
    assert out["students"] == [] and out["skipped"] == ["s0: already has an instruction (replace=True to change it)"]
    assert save.invoke({"text": "Ask about the comma rule.", "students": ["s0"], "replace": True})["students"] == ["s0"]
    assert [c.body for c in ctx.deps.summaries.comments_on("assignment_summary", sid)] == [
        "Ask which quote proves it.", "Ask about the comma rule."]


def test_the_same_instruction_twice_is_skipped(ctx):
    _teacher_summary(ctx, "s0")
    _open(ctx)
    save = _by_name(ctx)["save_student_instructions"]
    save.invoke({"text": "Ask which quote proves it.", "students": ["s0"]})
    out = save.invoke({"text": "Ask which quote proves it. ", "students": ["s0"], "replace": True})
    assert out["skipped"] == ["s0: already has this instruction"]


def test_class_wide_instruction_reaches_every_student_summary(ctx):
    ids = {s: _teacher_summary(ctx, s) for s in ("s0", "s1")}
    _open(ctx)
    out = _by_name(ctx)["save_student_instructions"].invoke({"text": "Ask what the ending meant to them."})
    assert out["ok"] and out["approved_by_teacher"] is True and out["students"] == ["s0", "s1"]
    for s, sid in ids.items():
        (c,) = ctx.deps.summaries.comments_on("assignment_summary", sid)
        assert (c.body, c.for_student, c.via, c.author_id) == ("Ask what the ending meant to them.", True,
                                                                 "analyst", "t1")


def test_group_instruction_reaches_only_its_students(ctx):
    ids = {s: _teacher_summary(ctx, s) for s in ("s0", "s1")}
    _open(ctx)
    out = _by_name(ctx)["save_student_instructions"].invoke({"text": "Ask which quote proves it.",
                                                             "students": ["s1", "x0", "s9"]})
    assert out["students"] == ["s1"] and out["skipped"] == ["x0: not in this class", "s9: not in this class"]
    assert ctx.deps.summaries.comments_on("assignment_summary", ids["s0"]) == []
    assert len(ctx.deps.summaries.comments_on("assignment_summary", ids["s1"])) == 1


def test_instructions_skip_a_released_or_missing_summary_and_need_a_report(ctx):
    t = _by_name(ctx)
    assert "error" in t["save_student_instructions"].invoke({"text": "x"})
    _teacher_summary(ctx, "s0")
    r = _open(ctx)
    lifecycle.close_incomplete(ctx.deps, r.id, T0)  # releases s0's student summary for a1
    ctx.deps.store.open("c1", "a1", "t1", engine.snapshot(ctx.deps.cfg), "h", None, T0)
    out = t["save_student_instructions"].invoke({"text": "x", "students": ["s0", "s1"]})
    assert out["students"] == [] and out["skipped"] == ["s0: summary already released", "s1: no summary yet"]


def test_list_assignments_gives_the_ids_so_the_teacher_is_never_asked(ctx):
    # The analyst asked a teacher for "the previous assignment's ID", which a teacher never sees.
    ctx.deps.data.assignment_rows["c1"] = [
        {"assignment_id": "a2", "title": "Essay 2", "submission_type": "essay", "due_at": "2027-02-01", "reviewed": 2},
        {"assignment_id": "a1", "title": "Essay 1", "submission_type": "essay", "due_at": "2027-01-15", "reviewed": 2}]
    out = _by_name(ctx)["list_assignments"].invoke({})
    assert [a["assignment_id"] for a in out["assignments"]] == ["a2", "a1"]


def test_class_findings_gather_every_student_with_a_skill(ctx):
    # "Any common theme for the 9 students with argument findings?" got "the grouping tool only shows each
    # student's strongest finding". This reads every student's findings on a code or code prefix.
    rows = ctx.deps.data.finding_rows
    rows[("c1", "s0", "a1")] = [{"id": "f1", "code": "9-10.W.1.A", "confidence": 0.9, "reasons": ["Claim is vague"]},
                                {"id": "f2", "code": "5.L.1.B.b", "confidence": 0.9}]
    rows[("c1", "s1", "a1")] = [{"id": "f3", "code": "9-10.W.1.B", "confidence": 0.7, "segments": [3]}]
    ctx.deps.data.descriptions.update({"9-10.W.1.A": "Introduce a claim", "9-10.W.1.B": "Develop the claim"})
    _open(ctx)
    t = _by_name(ctx)
    out = t["get_class_findings"].invoke({"code": "9-10.W.1"})
    assert out["assignment_id"] == "a1" and out["count"] == 2
    assert [(s["student_id"], [f["code"] for f in s["findings"]]) for s in out["students"]] == [
        ("s0", ["9-10.W.1.A"]), ("s1", ["9-10.W.1.B"])]
    assert out["descriptions"] == {"9-10.W.1.A": "Introduce a claim", "9-10.W.1.B": "Develop the claim"}
    assert t["get_class_findings"].invoke({"code": "9-10.W.1.A"})["count"] == 1
    assert t["get_class_findings"].invoke({"code": "9-10.W"})["count"] == 2
    assert t["get_class_findings"].invoke({"code": "9-10.W.1.A.b"})["count"] == 0
    assert t["get_class_findings"].invoke({"code": "9-10.W.1.AB"})["count"] == 0  # whole parts, not letters


def test_describe_standards_reads_the_missouri_catalog(ctx):
    # Asked "what is 4.L.1.A.c?", the analyst answered from Common Core instead of the standards SASS reviews.
    ctx.deps.data.descriptions["4.L.1.A.c"] = "Use relative adverbs"
    out = _by_name(ctx)["describe_standards"].invoke({"codes": ["4.L.1.A.c", "9.Z.9"]})
    assert out == {"standards": {"4.L.1.A.c": "Use relative adverbs"}, "unknown": ["9.Z.9"]}


def test_a_cut_off_excerpt_says_the_rest_is_unseen(ctx):
    # The analyst called a cut-off excerpt "clean" though the rest of the segment was never shown to it.
    ctx.segment_fn = lambda _sub, _a: [" ".join(f"w{i}" for i in range(500)), "short one"]
    t = _by_name(ctx)
    cut = t["get_submission_excerpt"].invoke({"student_id": "s0", "assignment_id": "a1", "segment": 1})
    assert "not shown" in cut["note"]
    whole = t["get_submission_excerpt"].invoke({"student_id": "s0", "assignment_id": "a1", "segment": 2})
    assert "note" not in whole


def test_instruction_groups_name_the_students_with_no_summary(ctx):
    # Every save skipped ("no summary yet") and the analyst still went on to close; the tool says so up front.
    ctx.deps.data.finding_rows[("c1", "s0", "a1")] = [{"id": "f1", "code": "9-10.RL.1.A", "confidence": 0.9}]
    _teacher_summary(ctx, "s1")
    _open(ctx)
    out = _by_name(ctx)["suggest_instruction_groups"].invoke({})
    assert out["no_summary_yet"] == ["s0"]
