from __future__ import annotations

import pytest

from pilot.admit import Decision, TaskRequest, admit
from pilot.goals import Goal


def goals(**over) -> dict[str, Goal]:
    base = dict(
        id="G1",
        title="t",
        status="active",
        allowed_task_types=("logistic_fit",),
        max_concurrent=2,
    )
    base.update(over)
    return {"G1": Goal(**base)}


def req(**over) -> TaskRequest:
    base = dict(goal_id="G1", task_type="logistic_fit", params={}, incremental_cost_usd=0)
    base.update(over)
    return TaskRequest(**base)


def test_admits_valid():
    assert admit(req(), goals(), 2) == Decision(True, ())


def test_admits_float_zero():
    assert admit(req(incremental_cost_usd=0.0), goals(), 2).admitted


def test_unknown_goal():
    assert admit(req(goal_id="G9"), goals(), 2).reasons == ("unknown goal G9",)


def test_unknown_goal_plus_cost():
    d = admit(req(goal_id="G9", incremental_cost_usd=1.5), goals(), 2)
    assert d.reasons == (
        "unknown goal G9",
        "incremental_cost_usd must be 0, got 1.5",
    )


def test_paused_goal():
    d = admit(req(), goals(status="paused"), 2)
    assert d.reasons == ("goal G1 is paused",)


def test_closed_goal_uses_status_word():
    d = admit(req(), goals(status="closed"), 2)
    assert d.reasons == ("goal G1 is closed",)


def test_type_not_allowed():
    d = admit(req(task_type="foo"), goals(), 2)
    assert d.reasons == ("task type foo not allowed by goal G1",)


def test_max_concurrent_over_ceiling():
    d = admit(req(), goals(max_concurrent=3), 2)
    assert d.reasons == ("goal G1 max_concurrent 3 exceeds ceiling 2",)


@pytest.mark.parametrize(
    "cost,text",
    [(1.5, "1.5"), (-1, "-1"), (float("nan"), "nan"), (True, "True"), ("0", "'0'")],
)
def test_nonzero_cost_rejected(cost, text):
    d = admit(req(incremental_cost_usd=cost), goals(), 2)
    assert not d.admitted
    assert d.reasons == (f"incremental_cost_usd must be 0, got {text}",)


def test_reports_all_failures_in_order():
    d = admit(
        req(task_type="foo", incremental_cost_usd=2),
        goals(status="paused", max_concurrent=3),
        2,
    )
    assert d.reasons == (
        "goal G1 is paused",
        "task type foo not allowed by goal G1",
        "goal G1 max_concurrent 3 exceeds ceiling 2",
        "incremental_cost_usd must be 0, got 2",
    )
