"""reading module titles and focus standards from a lab curriculum folder."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from load_assignment_info import rows_from_curriculum  # noqa: E402


def test_rows_from_curriculum(tmp_path):
    (tmp_path / "assignments").mkdir()
    (tmp_path / "curriculum.json").write_text(json.dumps({
        "modules": [{"id": "rl", "title": "Choices and Consequences"}], "assignments": ["a01", "a02"]}))
    (tmp_path / "assignments" / "a01.json").write_text(json.dumps(
        {"id": "a01", "module": "rl", "targets": ["9-10.RL.1.A"]}))
    (tmp_path / "assignments" / "a02.json").write_text(json.dumps({"id": "a02", "module": "zz"}))
    assert rows_from_curriculum(tmp_path) == {
        "a01": ("Choices and Consequences", ["9-10.RL.1.A"]),
        "a02": ("zz", []),
    }
