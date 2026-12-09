"""The teacher's AI summary of one reviewed submission, written right after the review."""
from __future__ import annotations

import logging

from agentic.llm.base import ChatModel, Usage
from agentic.models import Finding, Verdict
from agentic.summaries.safety import UNTRUSTED_NOTICE, SummaryDraft, filter_claims, wrap_untrusted

SUMMARY_PROMPT = "summary_assignment.v2"
log = logging.getLogger(__name__)


def _review_block(submission_type: str, findings: list[Finding], verdicts: list[Verdict]) -> str:
    lines = [f"Assignment type: {submission_type}", f"Findings ({len(findings)}):"]
    for f in sorted(findings, key=lambda f: -(f.confidence or 0)):
        conf = f"confidence {f.confidence:.1f}" if f.confidence is not None else "confidence unknown"
        where = f", segments {f.paragraphs}" if f.paragraphs else ""  # none when the source has no real segments
        lines.append(f"- {f.standard_code} (growth area, {f.support_level or 'n/a'} support, {conf}{where}): "
                     f"{f.summary}")
    met = [v for v in verdicts if v.verdict == "meets"]
    if met:
        lines.append("Standards met:")
        lines += [f"- {v.standard_code}" + (f" (notable strength: {v.strength_note})" if v.notable_strength else "")
                  for v in met]
    return "\n".join(lines)


def _numbered(text: str) -> str:
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    return "\n\n".join(f"[{i}] {p}" for i, p in enumerate(paras, 1))


def summarize_assignment(chat: ChatModel, template: str, submission_type: str, findings: list[Finding],
                         verdicts: list[Verdict], text: str | None) -> tuple[SummaryDraft, Usage]:
    """`text` is the submission (None for multiple choice); it stays in memory. Claims citing a standard that is
    not in this review are dropped."""
    system = template.replace("{notice}", UNTRUSTED_NOTICE)
    user = _review_block(submission_type, findings, verdicts)
    if text:
        user += "\n\nThe submission, by segment:\n" + wrap_untrusted("student_submission", _numbered(text))
    draft, usage = chat.complete(system, user, SummaryDraft)
    allowed = {f.standard_code for f in findings} | {v.standard_code for v in verdicts}
    kept = filter_claims(draft, allowed)
    if len(kept.claims) < len(draft.claims):  # codes only, never claim text (it may quote the student)
        bad = sorted({code for c in draft.claims for code in c.citations if code not in allowed})
        log.warning("summary dropped %d of %d claims (no citation, or cites %s)",
                    len(draft.claims) - len(kept.claims), len(draft.claims), bad or "nothing")
    return kept, usage
