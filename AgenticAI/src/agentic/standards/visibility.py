"""The visibility record: per standard, whether it is reviewed, whether it may be planted in synthetic work, which
assignment types can show it, and which review rules apply. It is the extra columns of `reviewability-v2.csv`
(Justin's review by assignment type, 2026-11-27; `docs/superpowers/specs/2026-11-27-visibility-record-design.md`).

Columns: code, reviewable, reason, plant, multiple_choice, short_answer, paragraph, essay, rules. `reviewable` and
`plant` are `true` or `false`; a type column is `true`, `false` or blank (blank means false); `rules` holds
space-separated tags. A file with only the first three columns loads with `plant = reviewable` and no types.
"""
import csv
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

SUBMISSION_TYPES = ("multiple_choice", "short_answer", "paragraph", "essay")
RULE_TAGS = frozenset({"assignment", "depth", "mastery", "final_draft", "course_grade"})
VISIBILITY_COLUMNS = ("plant", *SUBMISSION_TYPES, "rules")

_FLAGS = {"true": True, "false": False}


@dataclass(frozen=True)
class Visibility:
    code: str
    reviewable: bool
    plant: bool
    types: frozenset[str]
    rules: frozenset[str]

    def shows(self, submission_type: str) -> bool:
        return submission_type in self.types


def load_visibility(path: Path) -> dict[str, Visibility]:
    path = Path(path)
    out: dict[str, Visibility] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for d in reader:
            code = (d.get("code") or "").strip()

            def bad(column: str, value: str) -> ValueError:
                return ValueError(f"{path.name} line {reader.line_num}: code {code}: {column} {value!r} is not valid")

            def flag(column: str, blank: bool | None) -> bool:
                raw = (d.get(column) or "").strip()
                if not raw and blank is not None:
                    return blank
                value = _FLAGS.get(raw.lower())
                if value is None:
                    raise bad(column, raw)
                return value

            reviewable = flag("reviewable", None)
            plant = flag("plant", reviewable) if "plant" in d else reviewable
            types = frozenset(t for t in SUBMISSION_TYPES if flag(t, False))
            rules = frozenset((d.get("rules") or "").split())
            for tag in rules - RULE_TAGS:
                raise bad("rules", tag)
            out[code] = Visibility(code, reviewable, plant, types, rules)
    return out


def visible(record: Mapping[str, Visibility], code: str, submission_type: str) -> bool:
    v = record.get(code)
    return v is not None and v.shows(submission_type)
