"""Admission: authority, capacity, cost. Pure functions, no I/O."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pilot.goals import Goal


@dataclass(frozen=True)
class TaskRequest:
    goal_id: str
    task_type: str
    params: dict[str, Any]
    incremental_cost_usd: float


@dataclass(frozen=True)
class Decision:
    admitted: bool
    reasons: tuple[str, ...]


def _cost_is_zero(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    return value == 0


def admit(req: TaskRequest, goals: Mapping[str, Goal], ceiling: int) -> Decision:
    reasons: list[str] = []
    goal = goals.get(req.goal_id)
    if goal is None:
        reasons.append(f"unknown goal {req.goal_id}")
    else:
        if goal.status != "active":
            reasons.append(f"goal {goal.id} is {goal.status}")
        if req.task_type not in goal.allowed_task_types:
            reasons.append(f"task type {req.task_type} not allowed by goal {goal.id}")
        if goal.max_concurrent > ceiling:
            reasons.append(
                f"goal {goal.id} max_concurrent {goal.max_concurrent} exceeds ceiling {ceiling}"
            )
    cost = req.incremental_cost_usd
    if not _cost_is_zero(cost):
        shown = repr(cost) if isinstance(cost, str) else str(cost)
        reasons.append(f"incremental_cost_usd must be 0, got {shown}")
    return Decision(not reasons, tuple(reasons))
