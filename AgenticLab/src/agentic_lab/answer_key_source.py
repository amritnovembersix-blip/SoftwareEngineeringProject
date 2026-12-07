"""Lab only: an assignment "review" from the v2 answer key, for analyst-sim runs that test summaries, overviews and
the class analyst without paying for (or being thrown by) real reviews.

Findings and verdicts are the planted ones (fill_demo's demo_results). The teacher's assignment summary is then
written by the real summary model, from those findings and the submission text, exactly as the review graph's
summarize step does. Demo labels are reworded so the summary model reads a review, not demo data: the finding's
summary becomes the support level plus the standard's text. Segment numbers are the demo's one-per-finding
numbers, not the submission's real paragraphs."""
from __future__ import annotations

from pathlib import Path

from agentic.coursedata import lms_assignment_id
from agentic.lms.base import LMSClient
from agentic.llm.base import ChatModel, model_label
from agentic.models import ReviewResult
from agentic.summaries.assignment import SUMMARY_PROMPT, summarize_assignment
from agentic.tuning import load_conditions

from agentic_lab.fill_demo import demo_results
from agentic_lab.synth.families import load_families

DEMO = "Demo data: "


def _plain(text: str | None) -> str | None:
    return text.removeprefix(DEMO) if text else text


MAX_SUMMARY_WORDS = 40  # the finding table's check (V4)


def _finding_summary(support: str | None, meaning: str) -> str:
    words = f"{(support or 'n/a').capitalize()} support: {meaning}".split()
    return " ".join(words) if len(words) <= MAX_SUMMARY_WORDS else " ".join(words[:MAX_SUMMARY_WORDS - 1]) + " …"


def as_teacher_review(result: ReviewResult, meanings: dict[str, str]) -> ReviewResult:
    """The answer-key result with its demo labels reworded as a review would word them."""
    findings = [f.model_copy(update={
        "summary": _finding_summary(f.support_level, meanings.get(f.standard_code, "see the standard")),
        "reasons": [_plain(r) for r in f.reasons]}) for f in result.findings]
    verdicts = [v.model_copy(update={"strength_note": "Strong evidence on this standard." if v.notable_strength
                                     else None}) for v in result.verdicts]
    observations = [o.model_copy(update={"reason": _plain(o.reason)}) for o in result.observations]
    links = [x.model_copy(update={"rationale": "The same skill, traced to its lower-grade root."})
             for x in result.links]
    return result.model_copy(update={"findings": findings, "verdicts": verdicts, "observations": observations,
                                     "links": links})


def with_summary(result: ReviewResult, chat: ChatModel, template: str, text: str | None) -> ReviewResult:
    """The teacher's assignment summary from the real summary model; none when no claim survives."""
    draft, usage = summarize_assignment(chat, template, result.submission_type, result.findings, result.verdicts,
                                        text)
    return result.model_copy(update={
        "assignment_summary": draft if draft.claims else None,
        "prompt_versions": {**result.prompt_versions, "summary": SUMMARY_PROMPT},
        "models": {**result.models, "summary": model_label(chat)},
        "usage": {**result.usage, "summary": usage}})


def answer_key_results(data_dir: Path, config_dir: Path, course: str, file_id: str,
                       students: set[str]) -> list[ReviewResult]:
    """The answer key's results for one assignment and these students (full hashes)."""
    families = load_families(Path(data_dir) / "skill_families.json")
    wanted = lms_assignment_id(file_id, course)
    return [r for r in demo_results(data_dir, course, 10_000, families, load_conditions(config_dir))
            if r.submission_ref.assignment_id == wanted and r.submission_ref.user_id in students]


def submission_text(lms: LMSClient, result: ReviewResult) -> str | None:
    """The work, in memory only (none for multiple choice, as in the review graph)."""
    if result.submission_type == "multiple_choice":
        return None
    ref = result.submission_ref
    return lms.get_submission(ref.course_id, ref.assignment_id, ref.user_id).body
