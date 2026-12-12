"""Compare a worker's estimates with the true parameters.

Standalone (no pilot imports): the verifier loads this file by path.
"""

from __future__ import annotations

import math

PARAMS = ("K", "r", "t0")


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if math.isnan(value):
        return None
    return float(value)


def check(estimates: dict, truth: dict, tolerance: float) -> list[str]:
    """Return failure reasons; an empty list means pass."""
    reasons: list[str] = []
    for name in PARAMS:
        entry = estimates.get(name) if isinstance(estimates, dict) else None
        est = _number(entry.get("value")) if isinstance(entry, dict) else None
        if est is None:
            reasons.append(f"{name} missing or not a number")
            continue
        true = float(truth[name])
        rel = abs(est - true) / abs(true)
        if not rel <= tolerance:
            reasons.append(f"{name} off by {rel * 100:.1f}% (tolerance {tolerance * 100:.1f}%)")
    return reasons
