from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> str:
    """Current UTC time, ISO 8601 with milliseconds and a trailing Z."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
