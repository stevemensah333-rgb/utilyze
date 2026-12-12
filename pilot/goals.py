from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ALLOWED_STATUSES = ("active", "paused", "closed")


class GoalsError(Exception):
    """Invalid or unreadable goals file. The message is the reason string."""


@dataclass(frozen=True)
class Goal:
    id: str
    title: str
    status: str
    allowed_task_types: tuple[str, ...]
    max_concurrent: int


def _nonempty_str(entry: dict[str, Any], field: str, where: str) -> str:
    value = entry[field]
    if not isinstance(value, str) or not value.strip():
        raise GoalsError(f"{where}: {field} must be a non-empty string, got {value!r}")
    return value


def _parse_goal(entry: object, index: int, path: Path) -> Goal:
    where = f"{path}: goals[{index}]"
    if not isinstance(entry, dict):
        raise GoalsError(f"{where} must be a mapping, got {type(entry).__name__}")
    for field in ("id", "title", "status", "allowed_task_types", "max_concurrent"):
        if field not in entry:
            raise GoalsError(f"{where}: missing field {field}")
    goal_id = _nonempty_str(entry, "id", where)
    where = f"{path}: goal {goal_id}"
    title = _nonempty_str(entry, "title", where)
    status = entry["status"]
    if status not in ALLOWED_STATUSES:
        raise GoalsError(f"{where}: status {status!r} must be one of {ALLOWED_STATUSES}")
    types = entry["allowed_task_types"]
    if not isinstance(types, list) or not types or not all(isinstance(t, str) and t for t in types):
        raise GoalsError(f"{where}: allowed_task_types must be a non-empty list of strings")
    maxc = entry["max_concurrent"]
    if isinstance(maxc, bool) or not isinstance(maxc, int) or maxc < 1:
        raise GoalsError(f"{where}: max_concurrent must be an integer >= 1, got {maxc!r}")
    return Goal(
        id=goal_id,
        title=title,
        status=status,
        allowed_task_types=tuple(types),
        max_concurrent=maxc,
    )


def load_goals(path: Path) -> dict[str, Goal]:
    """Load and validate goals.yaml. The global ceiling is checked in admission, not here."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise GoalsError(f"cannot read goals file {path}: {exc}") from None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise GoalsError(f"invalid YAML in {path}: {exc}") from None
    if not isinstance(data, dict) or "goals" not in data:
        raise GoalsError(f"{path}: top level must be a mapping with a 'goals' key")
    entries = data["goals"]
    if not isinstance(entries, list) or not entries:
        raise GoalsError(f"{path}: 'goals' must be a non-empty list")
    goals: dict[str, Goal] = {}
    for i, entry in enumerate(entries):
        goal = _parse_goal(entry, i, path)
        if goal.id in goals:
            raise GoalsError(f"{path}: duplicate goal id {goal.id}")
        goals[goal.id] = goal
    return goals
