import shutil
from pathlib import Path

import pytest

from agentic.analyst.config import load_analyst_config
from agentic.config import Settings

S = Settings(fake_llm=True)


@pytest.fixture
def tmp_config(tmp_path):
    """Copies of analyst.toml and the prompts, to edit."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    shutil.copy(Path(S.config_dir) / "analyst.toml", cfg / "analyst.toml")
    shutil.copytree(S.prompts_dir, tmp_path / "prompts")
    return cfg, tmp_path / "prompts"


def _edit(cfg, old, new):
    p = cfg / "analyst.toml"
    text = p.read_text(encoding="utf-8")
    assert old in text
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_defaults_load_in_order():
    cfg = load_analyst_config(S.config_dir, S.prompts_dir)
    assert [s.id for s in cfg.steps] == ["overview", "student_review", "student_feedback", "teacher_questions",
                                         "student_instructions", "close_out"]
    assert cfg.report_stale_days == 7 and cfg.flag_min_confidence == 0.8
    assert cfg.instructions_per_student == 1
    review = cfg.steps[1]
    assert (review.when, review.done_when, review.student_list) == ("has_flagged_students", "all_students_covered",
                                                                    "flagged")
    assert "analyst" in cfg.system_prompt.lower()


def test_disabled_step_is_dropped(tmp_config):
    cfg, prompts = tmp_config
    _edit(cfg, 'id = "student_feedback"\nenabled = true', 'id = "student_feedback"\nenabled = false')
    assert "student_feedback" not in [s.id for s in load_analyst_config(cfg, prompts).steps]


def test_close_out_cannot_be_disabled(tmp_config):
    cfg, prompts = tmp_config
    _edit(cfg, 'id = "close_out"\nenabled = true', 'id = "close_out"\nenabled = false')
    with pytest.raises(ValueError, match="close_out"):
        load_analyst_config(cfg, prompts)


def test_unknown_condition_raises(tmp_config):
    cfg, prompts = tmp_config
    _edit(cfg, 'when = "has_flagged_students"', 'when = "has_cake"')
    with pytest.raises(ValueError, match="has_cake"):
        load_analyst_config(cfg, prompts)


def test_unknown_rule_raises(tmp_config):
    cfg, prompts = tmp_config
    _edit(cfg, 'done_when = "teacher_responded"', 'done_when = "vibes"')
    with pytest.raises(ValueError, match="vibes"):
        load_analyst_config(cfg, prompts)


def test_all_students_covered_needs_student_list(tmp_config):
    cfg, prompts = tmp_config
    _edit(cfg, 'student_list = "flagged"\n', '')
    with pytest.raises(ValueError, match="student_list"):
        load_analyst_config(cfg, prompts)


def test_missing_prompt_file_raises(tmp_config):
    cfg, prompts = tmp_config
    (prompts / "analyst" / "overview.v1.md").unlink()
    with pytest.raises(FileNotFoundError):
        load_analyst_config(cfg, prompts)


def test_hash_changes_with_prompt_text(tmp_config):
    cfg, prompts = tmp_config
    before = load_analyst_config(cfg, prompts).config_hash
    (prompts / "analyst" / "overview.v1.md").write_text("changed", encoding="utf-8")
    assert load_analyst_config(cfg, prompts).config_hash != before


def test_a_new_step_needs_only_toml_and_a_prompt(tmp_config):
    cfg, prompts = tmp_config
    (prompts / "analyst" / "celebrate.v1.md").write_text("Celebrate a win.", encoding="utf-8")
    _edit(cfg, '[[step]]\nid = "close_out"', '[[step]]\nid = "celebrate"\nenabled = true\ntitle = "Wins"\n'
          'prompt = "analyst/celebrate.v1"\nwhen = "always"\ndone_when = "teacher_responded"\n\n'
          '[[step]]\nid = "close_out"')
    ids = [s.id for s in load_analyst_config(cfg, prompts).steps]
    assert ids[-2:] == ["celebrate", "close_out"]


def test_close_out_must_be_last(tmp_config):
    cfg, prompts = tmp_config
    (prompts / "analyst" / "celebrate.v1.md").write_text("x", encoding="utf-8")
    p = cfg / "analyst.toml"
    p.write_text(p.read_text(encoding="utf-8") + '\n[[step]]\nid = "celebrate"\nenabled = true\ntitle = "W"\n'
                 'prompt = "analyst/celebrate.v1"\nwhen = "always"\ndone_when = "teacher_responded"\n',
                 encoding="utf-8")
    with pytest.raises(ValueError, match="close_out"):
        load_analyst_config(cfg, prompts)
