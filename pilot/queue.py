"""SQLite task queue: submit, claim, finish, verdict. Standard library only."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pilot.admit import Decision, TaskRequest

STATUSES = (
    "rejected",
    "admitted",
    "running",
    "completed",
    "failed",
    "interrupted",
    "accepted",
    "verify_rejected",
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    goal_id TEXT NOT NULL,
    task_type TEXT NOT NULL,
    params_json TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    slot INTEGER,
    pid INTEGER,
    session_id TEXT,
    created_at TEXT NOT NULL,
    claimed_at TEXT,
    finished_at TEXT
)
"""

_COLUMNS = (
    "task_id, goal_id, task_type, params_json, status, reason, attempts, "
    "slot, pid, session_id, created_at, claimed_at, finished_at"
)


def safe_reason(reason: str | None) -> str | None:
    """Make a reason storable: lone surrogates (from os.fsdecode of non-UTF-8 names) become
    backslash escapes, so sqlite3 never raises UnicodeEncodeError on a worker-chosen name."""
    if reason is None:
        return None
    # Surrogates outside the surrogateescape range (U+DC80..U+DCFF) cannot round-trip to
    # bytes; spell them as \uXXXX first. The rest become \xNN via backslashreplace.
    text = "".join(
        f"\\u{ord(c):04x}" if "\ud800" <= c <= "\udfff" and not "\udc80" <= c <= "\udcff" else c
        for c in reason
    )
    return text.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")


class QueueError(Exception):
    """Illegal queue operation; the message is the reason."""


@dataclass(frozen=True)
class Task:
    task_id: str
    goal_id: str
    task_type: str
    params: dict[str, Any]
    status: str
    reason: str | None
    attempts: int
    slot: int | None
    pid: int | None
    session_id: str | None
    created_at: str
    claimed_at: str | None
    finished_at: str | None


def _row_to_task(row: tuple) -> Task:
    (task_id, goal_id, task_type, params_json, status, reason, attempts) = row[:7]
    slot, pid, session_id, created_at, claimed_at, finished_at = row[7:]
    return Task(
        task_id,
        goal_id,
        task_type,
        json.loads(params_json),
        status,
        reason,
        attempts,
        slot,
        pid,
        session_id,
        created_at,
        claimed_at,
        finished_at,
    )


def connect(db_path: Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, isolation_level=None, timeout=5.0)
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(_SCHEMA)
    conn.execute("PRAGMA user_version = 1")
    return conn


def get(conn: sqlite3.Connection, task_id: str) -> Task:
    row = conn.execute(f"SELECT {_COLUMNS} FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    if row is None:
        raise QueueError(f"unknown task {task_id}")
    return _row_to_task(row)


def list_tasks(conn: sqlite3.Connection) -> list[Task]:
    rows = conn.execute(f"SELECT {_COLUMNS} FROM tasks ORDER BY created_at, task_id").fetchall()
    return [_row_to_task(r) for r in rows]


def next_task_id(conn: sqlite3.Connection, task_type: str) -> str:
    prefix = f"{task_type}-"
    best = 0
    for (tid,) in conn.execute("SELECT task_id FROM tasks").fetchall():
        if tid.startswith(prefix) and tid[len(prefix) :].isdigit():
            best = max(best, int(tid[len(prefix) :]))
    return f"{prefix}{best + 1:04d}"


def submit(
    conn: sqlite3.Connection, task_id: str, req: TaskRequest, decision: Decision, now: str
) -> Task:
    params = {**req.params, "incremental_cost_usd": req.incremental_cost_usd}
    status = "admitted" if decision.admitted else "rejected"
    reason = None if decision.admitted else "; ".join(decision.reasons)
    try:
        conn.execute(
            "INSERT INTO tasks (task_id, goal_id, task_type, params_json, status, reason, "
            "attempts, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
            (task_id, req.goal_id, req.task_type, json.dumps(params), status, reason, now),
        )
    except sqlite3.IntegrityError as exc:
        raise QueueError(f"task {task_id} already exists") from exc
    return get(conn, task_id)


def claim(
    conn: sqlite3.Connection,
    *,
    pid: int,
    ceiling: int,
    now: str,
    claimable: tuple[str, ...] = ("admitted",),
) -> Task | None:
    conn.execute("BEGIN IMMEDIATE")
    try:
        running = conn.execute("SELECT slot FROM tasks WHERE status = 'running'").fetchall()
        if len(running) >= ceiling:
            conn.execute("COMMIT")
            return None
        held = {s for (s,) in running}
        slot = next(s for s in range(1, ceiling + 1) if s not in held)
        marks = ",".join("?" for _ in claimable)
        row = conn.execute(
            f"SELECT task_id FROM tasks WHERE status IN ({marks}) "
            "ORDER BY created_at, task_id LIMIT 1",
            claimable,
        ).fetchone()
        if row is None:
            conn.execute("COMMIT")
            return None
        conn.execute(
            "UPDATE tasks SET status = 'running', slot = ?, pid = ?, claimed_at = ?, "
            "attempts = attempts + 1, reason = NULL, finished_at = NULL WHERE task_id = ?",
            (slot, pid, now, row[0]),
        )
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return get(conn, row[0])


def set_session(conn: sqlite3.Connection, task_id: str, session_id: str | None) -> None:
    cur = conn.execute("UPDATE tasks SET session_id = ? WHERE task_id = ?", (session_id, task_id))
    if cur.rowcount == 0:
        raise QueueError(f"unknown task {task_id}")


def _transition(
    conn: sqlite3.Connection,
    task_id: str,
    allowed: tuple[str, ...],
    sql_set: str,
    params: tuple,
) -> Task:
    marks = ",".join("?" for _ in allowed)
    cur = conn.execute(
        f"UPDATE tasks SET {sql_set} WHERE task_id = ? AND status IN ({marks})",
        (*params, task_id, *allowed),
    )
    if cur.rowcount == 0:
        current = get(conn, task_id)
        raise QueueError(
            f"task {task_id} is {current.status}, expected one of {', '.join(allowed)}"
        )
    return get(conn, task_id)


def _finish(conn: sqlite3.Connection, task_id: str, status: str, reason: str | None, now: str):
    return _transition(
        conn,
        task_id,
        ("running",),
        "status = ?, reason = ?, finished_at = ?, pid = NULL, slot = NULL",
        (status, safe_reason(reason), now),
    )


def complete(conn: sqlite3.Connection, task_id: str, now: str, reason: str | None = None) -> Task:
    """Mark completed. reason is an optional note (e.g. unhashable artifacts), not a judgement."""
    return _finish(conn, task_id, "completed", reason, now)


def fail(conn: sqlite3.Connection, task_id: str, reason: str, now: str) -> Task:
    return _finish(conn, task_id, "failed", reason, now)


def interrupt(conn: sqlite3.Connection, task_id: str, reason: str, now: str) -> Task:
    return _finish(conn, task_id, "interrupted", reason, now)


def record_verdict(
    conn: sqlite3.Connection, task_id: str, accepted: bool, reason: str | None
) -> Task:
    status = "accepted" if accepted else "verify_rejected"
    return _transition(
        conn,
        task_id,
        ("completed", "accepted", "verify_rejected"),
        "status = ?, reason = ?",
        (status, safe_reason(reason)),
    )
