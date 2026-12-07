"""The analyst's report steps, from agentic/config/analyst.toml. Turning a step off or adding one needs no code
when it uses an existing condition (`when`) and completion rule (`done_when`)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agentic.tuning import _read_toml, load_prompt

CONDITIONS = ("always", "has_flagged_students", "has_student_comments", "has_open_questions")
RULES = ("teacher_responded", "all_students_covered", "all_questions_resolved", "teacher_confirms")
CLOSE_OUT = "close_out"


@dataclass(frozen=True)
class StepDef:
    id: str
    enabled: bool
    title: str
    prompt: str  # prompt ref, e.g. "analyst/overview.v1"
    when: str
    done_when: str
    student_list: Literal["flagged", "commenters"] | None = None
    prompt_text: str = ""


@dataclass(frozen=True)
class AnalystConfig:
    steps: tuple[StepDef, ...]  # enabled steps only, in file order
    report_stale_days: int
    flag_min_confidence: float
    system_prompt: str
    config_hash: str
    excerpt_max_words: int = 60  # get_submission_excerpt's cap: the excerpt is kept in the conversation
    instructions_per_student: int = 1  # instructions a student summary follows per report (the newest)


def _step(raw: dict, prompts_dir: Path) -> StepDef:
    sid = raw.get("id", "?")
    if raw.get("when") not in CONDITIONS:
        raise ValueError(f"analyst.toml step {sid}: unknown when {raw.get('when')!r}; choose from {CONDITIONS}")
    if raw.get("done_when") not in RULES:
        raise ValueError(f"analyst.toml step {sid}: unknown done_when {raw.get('done_when')!r}; choose from {RULES}")
    if raw["done_when"] == "all_students_covered" and raw.get("student_list") not in ("flagged", "commenters"):
        raise ValueError(f"analyst.toml step {sid}: all_students_covered needs student_list = flagged or commenters")
    return StepDef(id=sid, enabled=bool(raw.get("enabled", True)), title=str(raw["title"]), prompt=str(raw["prompt"]),
                   when=raw["when"], done_when=raw["done_when"], student_list=raw.get("student_list"),
                   prompt_text=load_prompt(prompts_dir, str(raw["prompt"])))


def load_analyst_config(config_dir: Path, prompts_dir: Path) -> AnalystConfig:
    path = Path(config_dir) / "analyst.toml"
    raw = _read_toml(path)
    steps = [_step(r, prompts_dir) for r in raw.get("step", [])]
    close = [s for s in steps if s.id == CLOSE_OUT]
    if not close or not close[0].enabled:
        raise ValueError("analyst.toml: the close_out step is required and cannot be disabled")
    if steps[-1].id != CLOSE_OUT:
        raise ValueError("analyst.toml: close_out must be the last step")
    system_ref = str(raw["system_prompt"])
    system = load_prompt(prompts_dir, system_ref)
    digest = hashlib.sha256(path.read_bytes())
    for text in [system] + [s.prompt_text for s in steps]:
        digest.update(text.encode("utf-8"))
    return AnalystConfig(steps=tuple(s for s in steps if s.enabled), report_stale_days=int(raw["report_stale_days"]),
                         flag_min_confidence=float(raw["flag_min_confidence"]), system_prompt=system,
                         config_hash=digest.hexdigest()[:16],
                         excerpt_max_words=int(raw.get("excerpt_max_words", 60)),
                         instructions_per_student=int(raw.get("instructions_per_student", 1)))
