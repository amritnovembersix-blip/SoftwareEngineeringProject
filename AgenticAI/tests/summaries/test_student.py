from datetime import datetime, timezone

from agentic.config import Settings
from agentic.llm.fake import FakeChatModel
from agentic.summaries.models import AssignmentSummaryRow, CommentRow
from agentic.summaries.overview import load_summary_config
from agentic.summaries.safety import Claim, SummaryDraft
from agentic.summaries.store import MemorySummaryStore
from agentic.summaries.student import write_student_summaries
from agentic.tuning import load_prompt

from .conftest import seed_memory

S = Settings(fake_llm=True)
NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def _chat():
    return FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(
        claims=[Claim(text="You organized your ideas well.", citations=["9.W.1.A.a"])])})


def _setup():
    fx = seed_memory()
    store = MemorySummaryStore()
    ids = {s: store.add_assignment_summary(AssignmentSummaryRow(
        submission_id=fx.submissions[(s, fx.assignment_id)], student_id=s, classroom_id=fx.classroom_id,
        assignment_id=fx.assignment_id, audience="teacher", body=f"Teacher view of {s}", citations=["9.W.1.A.a"],
        prompt_version="v1")) for s in fx.students}
    return fx, store, ids


def _run(chat, fx, store):
    return write_student_summaries(chat, store, fx.classroom_id, fx.assignment_id, load_summary_config(S.config_dir),
                                   S.prompts_dir, NOW)


def test_writes_and_releases_one_per_teacher_summary():
    fx, store, ids = _setup()
    assert _run(_chat(), fx, store) == 2
    rows = store.student_summaries(fx.classroom_id, fx.assignment_id)
    assert {r.based_on_id for r in rows} == set(ids.values())
    assert all(r.released_at == NOW and r.audience == "student" for r in rows)


def test_for_student_comment_reaches_prompt_and_plain_comment_does_not():
    fx, store, ids = _setup()
    s0 = fx.students[0]
    store.add_comment(CommentRow(target_type="assignment_summary", target_id=ids[s0], author_role="teacher",
                                 author_id="t", body="Tell them to reread chapter 3", for_student=True))
    store.add_comment(CommentRow(target_type="assignment_summary", target_id=ids[s0], author_role="teacher",
                                 author_id="t", body="Private note: parent meeting Friday"))
    chat = _chat()
    _run(chat, fx, store)
    prompt = next(u for _, _, u in chat.calls if f"Teacher view of {s0}" in u)
    assert "reread chapter 3" in prompt and "parent meeting" not in prompt


def _run_with(chat, fx, store, findings):
    return write_student_summaries(chat, store, fx.classroom_id, fx.assignment_id, load_summary_config(S.config_dir),
                                   S.prompts_dir, NOW, findings=findings)


def test_overruled_findings_never_reach_the_student():
    fx, store, _ = _setup()
    rows = [{"code": "9.W.1.A.a", "stance": "disagree"}, {"code": "9.W.1.B.a", "stance": None}]
    chat = FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(claims=[
        Claim(text="Overruled point", citations=["9.W.1.A.a"]), Claim(text="Live point", citations=["9.W.1.B.a"])])})
    store.summaries[0] = store.summaries[0].model_copy(update={"citations": ["9.W.1.A.a", "9.W.1.B.a"]})
    _run_with(chat, fx, store, lambda _c, _s, _a: rows)
    s0 = fx.students[0]
    mine = [r for r in store.student_summaries(fx.classroom_id, fx.assignment_id) if r.student_id == s0][0]
    assert mine.body == "Live point" and mine.citations == ["9.W.1.B.a"]
    prompt = next(u for _, _, u in chat.calls if f"Teacher view of {s0}" in u)
    assert "overruled" in prompt and "9.W.1.A.a" in prompt.split("overruled")[1]


def test_growth_areas_are_named_so_they_are_never_praised():
    fx, store, _ = _setup()
    chat = _chat()
    rows = [{"code": "9-10.RL.1.A", "stance": None}, {"code": "9-10.RL.1.D", "stance": "agree"}]
    _run_with(chat, fx, store, lambda _c, _s, _a: rows)
    prompt = chat.calls[0][2]
    line = next(x for x in prompt.splitlines() if x.startswith("Growth areas"))
    assert "9-10.RL.1.A" in line and "9-10.RL.1.D" in line and "never praise" in line


def test_cited_codes_are_described_so_a_strength_is_not_guessed():
    fx, store, _ = _setup()
    chat = _chat()
    write_student_summaries(chat, store, fx.classroom_id, fx.assignment_id, load_summary_config(S.config_dir),
                            S.prompts_dir, NOW, describe=lambda codes: {c: f"meaning of {c}" for c in codes})
    assert "- 9.W.1.A.a: meaning of 9.W.1.A.a" in chat.calls[0][2]


def test_instructions_are_listed_oldest_first_and_the_newer_wins():
    fx, store, ids = _setup()
    s0 = fx.students[0]
    for body in ("Ask about the ending", "Ask which quote proves the claim instead"):
        store.add_comment(CommentRow(target_type="assignment_summary", target_id=ids[s0], author_role="teacher",
                                     author_id="t", body=body, for_student=True))
    chat = _chat()
    _run(chat, fx, store)
    prompt = next(u for _, _, u in chat.calls if f"Teacher view of {s0}" in u)
    assert prompt.index("Ask about the ending") < prompt.index("Ask which quote")
    assert "a later one replaces an earlier one it conflicts with" in prompt


def test_only_the_newest_instructions_up_to_the_cap_are_followed():
    # A teacher's replacement supersedes the old instruction; history stays in the comments.
    fx, store, ids = _setup()
    s0 = fx.students[0]
    for body in ("Ask about the ending", "Ask which quote proves the claim instead"):
        store.add_comment(CommentRow(target_type="assignment_summary", target_id=ids[s0], author_role="teacher",
                                     author_id="t", body=body, for_student=True))
    chat = _chat()
    write_student_summaries(chat, store, fx.classroom_id, fx.assignment_id, load_summary_config(S.config_dir),
                            S.prompts_dir, NOW, max_instructions=1)
    prompt = next(u for _, _, u in chat.calls if f"Teacher view of {s0}" in u)
    assert "Ask which quote" in prompt and "Ask about the ending" not in prompt


def test_the_instructions_step_offers_none_class_wide_or_grouped():
    text = load_prompt(S.prompts_dir, "analyst/student_instructions.v1")
    for choice in ("No instructions", "One class-wide instruction", "Grouped instructions", "submission_type",
                   "suggest_instruction_groups", "save_student_instructions"):
        assert choice in text, choice


def test_the_instructions_step_asks_one_plain_question_per_student():
    text = load_prompt(S.prompts_dir, "analyst/student_instructions.v1")
    for rule in ("one instruction per report", "never put a code in it", "not_in_a_group", "replace=True",
                 "Save each instruction once", "Show before you save", "Never save in the same reply"):
        assert rule in text, rule


def test_prompt_keeps_review_terms_out_of_the_student_text():
    text = load_prompt(S.prompts_dir, load_summary_config(S.config_dir).student_prompt)
    assert "no segment numbers" in text


def test_prompt_never_praises_a_growth_area():
    text = load_prompt(S.prompts_dir, load_summary_config(S.config_dir).student_prompt)
    assert "Never praise a growth area" in text


def test_prompt_asks_strengths_then_questions():
    text = load_prompt(S.prompts_dir, load_summary_config(S.config_dir).student_prompt)
    assert "did well" in text and "question" in text and "parent" in text


def test_idempotent_release():
    fx, store, _ = _setup()
    _run(_chat(), fx, store)
    chat = _chat()
    assert _run(chat, fx, store) == 0 and chat.calls == []


def test_a_draft_with_no_usable_claim_is_not_saved():
    # Every claim cites a code the teacher's summary doesn't: nothing is left, so no empty summary is released.
    fx, store, _ = _setup()
    chat = FakeChatModel({SummaryDraft: lambda _s, _u: SummaryDraft(
        claims=[Claim(text="You did well.", citations=["5.L.1.A.d"])])})
    assert _run(chat, fx, store) == 0
    assert store.student_summaries(fx.classroom_id, fx.assignment_id) == []


def test_an_empty_teacher_summary_gets_no_student_summary():
    fx, store, _ = _setup()
    s_new = fx.students[0]
    store.add_assignment_summary(AssignmentSummaryRow(  # an old empty row, newest for this submission
        submission_id=fx.submissions[(s_new, fx.assignment_id)], student_id=s_new, classroom_id=fx.classroom_id,
        assignment_id=fx.assignment_id, audience="teacher", body="", citations=[], prompt_version="v1"))
    chat = _chat()
    assert _run(chat, fx, store) == 1
    assert len(chat.calls) == 1 and f"Teacher view of {fx.students[1]}" in chat.calls[0][2]
    assert [r.student_id for r in store.student_summaries(fx.classroom_id, fx.assignment_id)] == [fx.students[1]]
