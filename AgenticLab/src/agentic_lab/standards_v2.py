"""Reviewability catalog for synthetic data v2.

Which MLS standards can an essay show evidence for? A rule-based draft (`draft_reviewability`) is written
to `reviewability-v2.csv`, a human edits it, and `build_reviewable_xlsx` filters the corpus down to the
reviewable rows.
"""
import csv
from pathlib import Path

import openpyxl
from pydantic import BaseModel

from agentic.config import PACKAGE_ROOT
from agentic.standards.loader import StandardRow, normalize_rows, read_xlsx
from agentic.standards.visibility import SUBMISSION_TYPES, VISIBILITY_COLUMNS, load_visibility

# Through the installed package: the folder is agentic/ in the lab and AgenticAI/ in the team repo.
STANDARDS_DIR = PACKAGE_ROOT / "standards"
REVIEWABILITY_CSV = STANDARDS_DIR / "reviewability-v2.csv"
REVIEWABLE_XLSX = STANDARDS_DIR / "mls-ela-reviewable-v2.xlsx"
SOURCE_XLSX = STANDARDS_DIR / "curr-mls-standards-ela-2-12-sboe-2016.xlsx"

KEPT_STRANDS = {"R", "RL", "RI", "W", "L"}  # RF and SL are dropped

# (keywords, reason, sub_expectation_only); first matching rule wins. Rules flagged True ignore the MLS
# description fallback, because core word-meaning standards (RL/RI.1.B) mention dictionaries there.
_RULES: list[tuple[tuple[str, ...], str, bool]] = [
    (("legib",), "handwriting legibility is not visible in typed text", False),
    (("cursive",), "cursive handwriting is not visible in typed text", False),
    (("alphabetiz", "alphabetical order"), "alphabetical order is not shown in an essay", False),
    (("dictionary", "glossary", "thesaurus", "reference materials", "reference sources"),
     "reference-tool use is not visible in the finished text", True),
    (("keyboard",), "keyboarding skill is not visible in the finished text", False),
    (("technology",), "technology use is not visible in the finished text", False),
    (("generate a list",), "list generation is not an essay skill", False),
    (("take simple notes", "notes"), "note-taking is not part of the finished essay", False),
    (("bibliograph",), "bibliographies are not part of the essay text", False),
]


# Slips in the state's file, fixed in the reviewable copy (the source stays as published): (a code, or a concept
# that covers all its codes; column header; wrong text; right text). Only rows kept are fixed; a fix whose wrong text
# is not in the cell is an error, so a corrected source shows up as a stale fix.
CORRECTIONS: list[tuple[str, str, str, str]] = [
    ("3.W.2.A.f", "MLS", "g", "f"),
    ("5.R.2.A.f", "MLS", "g", "f"),
    ("5.R.2.A", "MLS Description", "draw conclusions :", "draw conclusions to:"),
    ("4.R.4.A.d", "Sub expectation", "comprehend tex", "comprehend text"),
    ("3.W.2.C.c", "Sub expectation", "establish an organize", "establish and organize"),
]


def _corrected(code: str, values: tuple, header: list[str]) -> list:
    out = list(values)
    for key, column, wrong, right in CORRECTIONS:
        if code != key and not code.startswith(key + "."):
            continue
        col = header.index(column)
        cell = str(out[col] or "")
        if wrong not in cell:
            raise ValueError(f"correction for {code} {column}: {wrong!r} not found in {cell!r}")
        out[col] = cell.replace(wrong, right, 1)
    return out


class ReviewabilityRow(BaseModel):
    code: str
    reviewable: bool
    reason: str
    plant: bool = True  # may be planted in synthetic work
    types: frozenset[str] = frozenset()  # assignment types that can show it (SUBMISSION_TYPES)
    rules: frozenset[str] = frozenset()  # review rule tags (agentic.standards.visibility.RULE_TAGS)


def draft_reviewability(rows: list[StandardRow]) -> list[ReviewabilityRow]:
    out = []
    for r in rows:
        if r.strand_code not in KEPT_STRANDS:
            continue
        text = (r.sub_expectation or r.description).lower()
        sub = (r.sub_expectation or "").lower()
        reason = next((why for words, why, sub_only in _RULES
                       if any(w in (sub if sub_only else text) for w in words)), "")
        out.append(ReviewabilityRow(code=r.code, reviewable=not reason, reason=reason))
    return out


def write_reviewability(path: Path, rows: list[ReviewabilityRow]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["code", "reviewable", "reason", *VISIBILITY_COLUMNS])
        for r in rows:
            w.writerow([r.code, _flag(r.reviewable), r.reason, _flag(r.plant),
                        *(_flag(t in r.types) for t in SUBMISSION_TYPES), " ".join(sorted(r.rules))])


def _flag(value: bool) -> str:
    return "true" if value else "false"


def read_reviewability(path: Path) -> dict[str, ReviewabilityRow]:
    """The record as rows; flags, types and tags are parsed (and checked) by `load_visibility`."""
    record = load_visibility(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reasons = {d["code"].strip(): d["reason"] for d in csv.DictReader(f)}
    return {c: ReviewabilityRow(code=c, reviewable=v.reviewable, reason=reasons[c], plant=v.plant, types=v.types,
                                rules=v.rules) for c, v in record.items()}


DROPPED_REASON = "dropped in review 2026-11-27"

# Phrases in the worksheet's notes column and the rule tag each one sets.
NOTE_TAGS = [
    ("standard is assignment dependent", "assignment"),
    ("determins the expected depth", "depth"),
    ("demonstrates a mastery of the standard", "mastery"),
    ("final draft", "final_draft"),
    ("developed according to the specification", "final_draft"),
]

# Justin's decisions made after the worksheet (2026-11-27), applied on top of it.
WORKSHEET_FIXES: dict[str, dict] = {
    "4.L.1.A.i": {"plant": True, "types": frozenset(SUBMISSION_TYPES)},  # marked drop by mistake, then reset to x
    **{f"{g}.RL.3.D": {"drop": True} for g in ("6", "7", "8")},  # same wording at every grade: course grade only
    **{f"{g}.RL.3.D": {"add_rules": {"course_grade"}} for g in ("9-10", "11-12")},
}


def _dropped(r: ReviewabilityRow) -> ReviewabilityRow:
    return r.model_copy(update={"reviewable": False, "plant": False, "reason": DROPPED_REASON,
                                "types": frozenset()})


def apply_worksheet(record: dict[str, ReviewabilityRow],
                    worksheet: list[dict[str, str]]) -> tuple[list[ReviewabilityRow], list[str]]:
    """The record with Justin's reviewed worksheet applied (status, ok_<type>, notes), then `WORKSHEET_FIXES`.
    Returns the rows in the record's order and the codes left reviewable but visible in no type."""
    out = dict(record)
    for d in worksheet:
        code = (d.get("code") or "").strip()
        if code not in out:
            raise ValueError(f"worksheet code {code} is not in the reviewability record")
        r = out[code]
        status = (d.get("status") or "").strip().lower()
        if status == "drop":
            out[code] = _dropped(r)
            continue
        if r.reason == DROPPED_REASON:  # dropped by an earlier run, no longer dropped: reviewed again
            r = r.model_copy(update={"reviewable": True, "reason": ""})
        notes = d.get("notes") or ""
        out[code] = r.model_copy(update={
            "plant": r.reviewable and status != "change",
            "types": frozenset(t for t in SUBMISSION_TYPES if (d.get(f"ok_{t}") or "").strip().lower() == "y"),
            "rules": frozenset(tag for phrase, tag in NOTE_TAGS if phrase in notes)})
    for code, fix in WORKSHEET_FIXES.items():
        r = out[code]
        if fix.get("drop"):
            out[code] = _dropped(r)
        else:
            out[code] = r.model_copy(update={k: v for k, v in fix.items() if k != "add_rules"}
                                     | {"rules": r.rules | fix.get("add_rules", set())})
    for code, r in out.items():
        if not r.reviewable and r.plant:
            out[code] = r.model_copy(update={"plant": False})
    rows = [out[c] for c in record]
    return rows, [r.code for r in rows if r.reviewable and not r.types]


def reviewable_codes(path: Path) -> set[str]:
    return {c for c, r in read_reviewability(path).items() if r.reviewable}


def build_reviewable_xlsx(source: Path, csv_path: Path, out: Path) -> int:
    """Copy the source header and every row whose normalized code is reviewable; returns rows written."""
    catalog = read_reviewability(csv_path)
    keep = {c for c, r in catalog.items() if r.reviewable}
    for row in normalize_rows(read_xlsx(source)):
        if row.strand_code in KEPT_STRANDS and row.code not in catalog:
            raise ValueError(f"{csv_path.name} is missing code {row.code}")
    src = openpyxl.load_workbook(source, read_only=True, data_only=True)
    try:
        raw = list(src.worksheets[0].iter_rows(values_only=True))
    finally:
        src.close()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(raw[0])
    written = 0
    header = [str(h).strip() if h is not None else f"_col{i}" for i, h in enumerate(raw[0])]
    for values in raw[1:]:
        parsed = normalize_rows([dict(zip(header, values))])
        if parsed and parsed[0].code in keep:
            ws.append(_corrected(parsed[0].code, values, header))
            written += 1
    wb.save(out)
    return written
