"""B3 study steps 2 and 3: score SASS's evidence rules and reteach groups against the answer key.

Usage (with the agentic and agentic_lab packages installed, as in the README's setup):
    python agentic_lab/docs/evaluations/scripts/rules_study.py <label>=<postgres dsn> [<label>=<dsn> ...]
(In the team repo the folder is AgenticLab/, so the script is AgenticLab/docs/evaluations/scripts/rules_study.py.)

For each database it reads the saved verdicts (production `PostgresResultsReader`), builds the evidence timeline
and applies, at the end of the term:
  - the production rule (`concept_status`, TOML defaults: needs attention = level 2+ on 2 of the last 3 points;
    secure = met on 2 of the last 3), and
  - the proposal's rule (needs attention = below 60% of the concept's points met; secure = above 80% met).
Teacher responses are ignored (an overruled verdict is counted as the model gave it), so only the review and the
rule are measured.

Truth comes from the answer key's trajectory: a student truly needs attention on a concept when, in the last week
they have work, some planted standard in that concept is at level 2+ (developing or beginning); truly secure when no
standard in the concept is planted above 0.

Reteach groups (production `reteach_groups`) are checked against the planted skill families: a group is "pure" in
the share of its students who have the family that contains the group's grade concept or root concept planted.

Prints markdown. Reads codes, levels and ids only; never student text.
"""
from __future__ import annotations

import dataclasses
import json
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import psycopg

from agentic.analytics.postgres import PostgresResultsReader
from agentic.config import PACKAGE_ROOT
from agentic.analytics.status import concept_status, from_effective
from agentic.analytics.summary import reteach_groups
from agentic.analytics.timeline import build_timeline
from agentic.settings.base import effective, load_defs
from agentic.standards.codes import concept_of
from agentic_lab.config import SYNTHETIC_DIR

DATA = SYNTHETIC_DIR  # resolved from the installed packages, so it works in the lab and in the team repo
CONFIG = PACKAGE_ROOT / "config"
CLASSES = {"classroom_2.00-control": "2.00-control", "classroom_2.00-intervention": "2.00-intervention"}
END = datetime(2100, 1, 1, tzinfo=timezone.utc)


def truth(version: str):
    """(student, concept) -> level in the student's last week, from the trajectory; plus planted families."""
    last: dict[str, int] = {}
    levels: dict[tuple[str, int], dict[str, int]] = defaultdict(dict)
    key = DATA / "courses" / version / "answer_key"
    for line in (key / "trajectory.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        levels[(r["student_hash"], r["week"])][r["standard"]] = r["level"]
        last[r["student_hash"]] = max(last.get(r["student_hash"], 0), r["week"])
    concept_level: dict[tuple[str, str], int] = defaultdict(int)
    for (student, week), stds in levels.items():
        if week != last[student]:
            continue
        for code, lvl in stds.items():
            k = (student, concept_of(code))
            concept_level[k] = max(concept_level[k], lvl)
    families = {}
    for line in (key / "students.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        families[r["student_hash"]] = {f["family"] for f in r["families"]}
    return concept_level, families


def pct_rule(points) -> str:
    met = sum(1 for p in points if p.level == 0) / len(points)
    if met < 0.6:
        return "needs_attention"
    if met > 0.8:
        return "secure"
    return "emerging"


def first_flag(points, rule) -> int | None:
    """How many of the student's points on the concept it took before the rule first said needs attention."""
    for i in range(1, len(points) + 1):
        if rule(points[:i]) == "needs_attention":
            return i
    return None


def pr(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    return p, r


def main(argv: list[str]) -> None:
    s = from_effective(effective(load_defs(CONFIG), []))
    fam_codes = json.loads((DATA / "skill_families.json").read_text(encoding="utf-8"))
    fam_of_concept: dict[str, set[str]] = defaultdict(set)
    for fam, codes in fam_codes.items():
        for c in codes:
            fam_of_concept[concept_of(c)].add(fam)
    print(f"Settings: needs attention = level 2+ on {s.attention_hits} of the last {s.attention_window}; "
          f"secure = met on {s.secure_hits} of the last {s.secure_window}; reteach group min size {s.group_min_size}\n")
    for arg in argv:
        label, dsn = arg.split("=", 1)
        reader = PostgresResultsReader(psycopg.connect(dsn))
        print(f"## {label}\n")
        rows_out = []
        group_rows = []
        for classroom, version in CLASSES.items():
            t_level, t_fam = truth(version)
            vrows = [dataclasses.replace(r, overruled=False) for r in reader.verdict_rows(classroom, END)]
            timeline = build_timeline(vrows)
            prod = {k: concept_status(v, s) for k, v in timeline.items()}
            stats = {"evidence": defaultdict(int), "60/80": defaultdict(int)}
            delays = {"evidence": [], "60/80": []}
            for (student, concept), pts in timeline.items():
                true_lvl = t_level.get((student, concept), 0)
                truly_na, truly_sec = true_lvl >= 2, true_lvl == 0
                for name, status in (("evidence", prod[(student, concept)].status), ("60/80", pct_rule(pts))):
                    st = stats[name]
                    na = status == "needs_attention"
                    st["tp"] += na and truly_na
                    st["fp"] += na and not truly_na
                    st["fn"] += (not na) and truly_na
                    st["sec"] += status == "secure"
                    st["sec_ok"] += status == "secure" and truly_sec
                    st["sec_wrong_na"] += status == "secure" and truly_na
                    if truly_na:
                        rule = (lambda p: concept_status(p, s).status) if name == "evidence" else pct_rule
                        d = first_flag(pts, rule)
                        delays[name].append(d)
            for name in ("evidence", "60/80"):
                st = stats[name]
                p, r = pr(st["tp"], st["fp"], st["fn"])
                found = [d for d in delays[name] if d is not None]
                rows_out.append([version, name, st["tp"] + st["fp"], f"{p:.2f}", f"{r:.2f}",
                                 f"{st['sec']}", f"{(st['sec_ok'] / st['sec'] if st['sec'] else float('nan')):.2f}",
                                 str(st["sec_wrong_na"]),
                                 f"{statistics.median(found):.0f}" if found else "-",
                                 f"{len(delays[name]) - len(found)}"])
            # reteach groups, from the production statuses and saved root-cause links
            groups = reteach_groups([v for v in prod.values()], reader.link_rows(classroom, END), s, timeline)
            for g in groups:
                fams = fam_of_concept.get(g.grade_concept, set()) | fam_of_concept.get(g.root_concept, set())
                if fams:
                    share = max(sum(1 for st in g.students if f in t_fam.get(st, set())) for f in fams) / len(g.students)
                else:
                    share = sum(1 for st in g.students if t_level.get((st, g.grade_concept), 0) >= 2) / len(g.students)
                group_rows.append((version, g, share, bool(fams), g.root_concept != g.grade_concept))
        print("| Class | Rule | Flagged | Precision | Recall | Secure | Secure correct | Secure but truly needs help "
              "| Median points to first flag | True gaps never flagged |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for r in rows_out:
            print("| " + " | ".join(str(x) for x in r) + " |")
        print()
        n = len(group_rows)
        if n:
            linked = [x for x in group_rows if x[4]]
            print(f"Reteach groups: {n} (with a lower-grade root: {len(linked)}). "
                  f"Mean share of members who truly share the gap: {statistics.mean(x[2] for x in group_rows):.2f}; "
                  f"groups where every member does: {sum(x[2] == 1 for x in group_rows)}; "
                  f"in a planted skill family: {sum(x[3] for x in group_rows)}.")
            if linked:
                print(f"Groups with a lower-grade root: mean share {statistics.mean(x[2] for x in linked):.2f}.")
            print()
            print("| Class | Root | Grade concept | Students | Truly share it |")
            print("|---|---|---|---|---|")
            for version, g, share, _, _ in sorted(group_rows, key=lambda x: (-len(x[1].students), x[0]))[:12]:
                print(f"| {version} | {g.root_concept} | {g.grade_concept} | {len(g.students)} | {share:.0%} |")
            print()
        reader.close()


if __name__ == "__main__":
    main(sys.argv[1:])
