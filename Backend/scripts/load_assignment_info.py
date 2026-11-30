"""Fill `assignment_info` (module title and
focus standards per assignment) from a lab curriculum folder, e.g.

    python scripts/load_assignment_info.py ../../CSCI5030/agentic_lab/data/synthetic/curricula/ela9-v2

A database assignment matches a curriculum assignment when its id starts with "<curriculum id>@"
(ela9v2-a01@2.00-control). Running it again replaces what it wrote.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def rows_from_curriculum(folder: Path) -> dict[str, tuple[str, list[str]]]:
    """curriculum assignment id -> (module title, focus concept codes). An unknown module keeps its id."""
    folder = Path(folder)
    cur = json.loads((folder / "curriculum.json").read_text(encoding="utf-8"))
    titles = {m["id"]: m["title"] for m in cur.get("modules", [])}
    out = {}
    for aid in cur.get("assignments", []):
        a = json.loads((folder / "assignments" / f"{aid}.json").read_text(encoding="utf-8"))
        module = a.get("module")
        out[aid] = (titles.get(module, module), list(a.get("targets") or []))
    return out


def main() -> int:
    from app import db

    p = argparse.ArgumentParser(description="Load assignment modules and focus standards.")
    p.add_argument("curriculum", type=Path, help="a curriculum folder with curriculum.json and assignments/")
    args = p.parse_args()
    rows = rows_from_curriculum(args.curriculum)
    n = 0
    for a in db.query("SELECT id FROM assignment"):
        key = a["id"].split("@", 1)[0]
        if key in rows:
            module, targets = rows[key]
            db.execute("""
                INSERT INTO assignment_info (assignment_id, module, targets) VALUES (%s, %s, %s)
                ON CONFLICT (assignment_id) DO UPDATE SET module = EXCLUDED.module, targets = EXCLUDED.targets
            """, (a["id"], module, targets))
            n += 1
    print(f"assignment_info: {n} assignments")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
