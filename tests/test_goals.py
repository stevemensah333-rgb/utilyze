from __future__ import annotations

from pathlib import Path

import pytest

from pilot.config import CODE_ROOT
from pilot.goals import Goal, GoalsError, load_goals


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "goals.yaml"
    p.write_text(text, encoding="utf-8")
    return p


GOOD = """\
goals:
  - id: G1
    title: T
    status: active
    allowed_task_types: [logistic_fit]
    max_concurrent: 2
"""


def test_loads_repo_goals():
    g = load_goals(CODE_ROOT / "goals.yaml")["G1"]
    assert isinstance(g, Goal)
    assert g.status == "active"
    assert g.allowed_task_types == ("logistic_fit",)
    assert g.max_concurrent == 2


def test_bad_status_rejected(tmp_path):
    with pytest.raises(GoalsError, match="status"):
        load_goals(_write(tmp_path, GOOD.replace("status: active", "status: done")))


def test_duplicate_id_rejected(tmp_path):
    body = GOOD + GOOD.split("goals:\n")[1]
    with pytest.raises(GoalsError, match="duplicate"):
        load_goals(_write(tmp_path, body))


def test_missing_field_rejected(tmp_path):
    body = GOOD.replace("    allowed_task_types: [logistic_fit]\n", "")
    with pytest.raises(GoalsError, match="allowed_task_types"):
        load_goals(_write(tmp_path, body))


def test_not_a_mapping_rejected(tmp_path):
    with pytest.raises(GoalsError):
        load_goals(_write(tmp_path, "- a\n"))


@pytest.mark.parametrize("value", ["0", "-1", "true", "'2'", "1.5"])
def test_bad_max_concurrent_rejected(tmp_path, value):
    with pytest.raises(GoalsError, match="max_concurrent"):
        load_goals(_write(tmp_path, GOOD.replace("max_concurrent: 2", f"max_concurrent: {value}")))


def test_bad_task_types_rejected(tmp_path):
    for bad in ("logistic_fit", "[]", "[1]"):
        body = GOOD.replace("[logistic_fit]", bad)
        with pytest.raises(GoalsError, match="allowed_task_types"):
            load_goals(_write(tmp_path, body))


def test_empty_goals_rejected(tmp_path):
    with pytest.raises(GoalsError, match="goals"):
        load_goals(_write(tmp_path, "goals: []\n"))


def test_unreadable_and_bad_yaml_name_path(tmp_path):
    missing = tmp_path / "nope.yaml"
    with pytest.raises(GoalsError, match="nope.yaml"):
        load_goals(missing)
    bad = _write(tmp_path, "goals: [unclosed\n")
    with pytest.raises(GoalsError, match="goals.yaml"):
        load_goals(bad)
