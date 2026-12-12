"""SQLite task queue: submit, claim, finish, verdict. Standard library only."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pilot.admit import Decision, TaskRequest
from pilot.config import MAX_ATTEMPTS
from pilot.naming import attempt_names, validate_task_id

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


@dataclass(frozen=True)
class Attempt:
    task_id: str
    attempt: int
    mode: str
    branch: str
    worktree: str
    slot: int
    worker_pid: int
    codex_pid: int | None
    claimed_at: str
    finished_at: str | None
    outcome: str | None
    supervisor_pid: int | None = None
    control_port: int | None = None
    control_token: str | None = None
    control_path: str | None = None
    control_stopped: int = 0
    launch_protocol: int = 0
    capture_dir: str | None = None


_RUN_COLUMNS = (
    "task_id, attempt, mode, branch, worktree, slot, worker_pid, "
    "codex_pid, claimed_at, finished_at, outcome, supervisor_pid, control_port, control_token, "
    "control_path, control_stopped, launch_protocol, capture_dir"
)
_RUN_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    task_id TEXT NOT NULL, attempt INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('fresh','resume')),
    branch TEXT NOT NULL, worktree TEXT NOT NULL, slot INTEGER NOT NULL,
    worker_pid INTEGER NOT NULL, codex_pid INTEGER,
    claimed_at TEXT NOT NULL, finished_at TEXT, outcome TEXT,
    supervisor_pid INTEGER, control_port INTEGER, control_token TEXT, control_path TEXT,
    control_stopped INTEGER NOT NULL DEFAULT 0, launch_protocol INTEGER NOT NULL DEFAULT 0,
    capture_dir TEXT,
    PRIMARY KEY(task_id, attempt)
)
"""


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """One writer lock for a whole state change, also usable inside recovery's lock."""
    owner = not conn.in_transaction
    if owner:
        conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        if owner:
            conn.execute("COMMIT")
    except BaseException:
        if owner and conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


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
    conn.execute(_RUN_SCHEMA)
    with transaction(conn):
        columns = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
        for name, definition in (
            ("supervisor_pid", "INTEGER"),
            ("control_port", "INTEGER"),
            ("control_token", "TEXT"),
            ("control_path", "TEXT"),
            ("control_stopped", "INTEGER NOT NULL DEFAULT 0"),
            ("launch_protocol", "INTEGER NOT NULL DEFAULT 0"),
            ("capture_dir", "TEXT"),
        ):
            if name not in columns:
                conn.execute(f"ALTER TABLE runs ADD COLUMN {name} {definition}")
        # Preserve legacy captures when migration predates the injective .aN naming scheme.
        conn.execute(
            "UPDATE runs SET capture_dir = CASE WHEN attempt = 1 THEN task_id "
            "ELSE task_id || '-a' || attempt END WHERE capture_dir IS NULL"
        )
        if conn.execute("PRAGMA user_version").fetchone()[0] < 3:
            conn.execute("PRAGMA user_version = 3")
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
    try:
        validate_task_id(task_id)
    except ValueError as exc:
        raise QueueError(str(exc)) from exc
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
    goal_limits: Mapping[str, int] | None = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> Task | None:
    with transaction(conn):
        running = running_rows(conn)
        if len(running) >= ceiling:
            return None
        held = {t.slot for t in running}
        slot = next(s for s in range(1, ceiling + 1) if s not in held)
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM tasks WHERE status = 'admitted' "
            "OR (status = 'interrupted' AND attempts < ?) ORDER BY created_at, task_id",
            (max_attempts,),
        ).fetchall()
        for row in rows:
            task = _row_to_task(row)
            limit = (goal_limits or {}).get(task.goal_id)
            if limit is None or sum(t.goal_id == task.goal_id for t in running) < limit:
                break
        else:
            return None
        conn.execute(
            "UPDATE tasks SET status = 'running', slot = ?, pid = ?, claimed_at = ?, "
            "attempts = attempts + 1, reason = NULL, finished_at = NULL WHERE task_id = ?",
            (slot, pid, now, task.task_id),
        )
        branch, dirname = attempt_names(task.task_id, task.attempts + 1)
        conn.execute(
            "INSERT INTO runs (task_id, attempt, mode, branch, worktree, slot, worker_pid, "
            "claimed_at, launch_protocol, capture_dir) VALUES (?, ?, 'fresh', ?, ?, ?, ?, ?, 1, ?)",
            (task.task_id, task.attempts + 1, branch, dirname, slot, pid, now, dirname),
        )
        return get(conn, task.task_id)


def update_attempt(conn: sqlite3.Connection, task_id: str, attempt: int, **fields) -> None:
    if not fields or not set(fields) <= {
        "mode",
        "branch",
        "worktree",
        "codex_pid",
        "supervisor_pid",
        "control_port",
        "control_token",
        "control_path",
        "control_stopped",
        "capture_dir",
    }:
        raise QueueError("invalid attempt update columns")
    assignments = ", ".join(f"{key} = ?" for key in fields)
    cur = conn.execute(
        f"UPDATE runs SET {assignments} WHERE task_id = ? AND attempt = ?",
        (*fields.values(), task_id, attempt),
    )
    if cur.rowcount == 0:
        raise QueueError(f"unknown attempt {task_id}/{attempt}")


def finish_attempt(
    conn: sqlite3.Connection, task_id: str, attempt: int, outcome: str, now: str
) -> None:
    if outcome not in ("completed", "failed", "interrupted"):
        raise QueueError(f"invalid attempt outcome {outcome}")
    conn.execute(
        "UPDATE runs SET outcome = ?, finished_at = ? WHERE task_id = ? AND attempt = ?",
        (outcome, now, task_id, attempt),
    )


def list_attempts(conn: sqlite3.Connection, task_id: str | None = None) -> list[Attempt]:
    where = " WHERE task_id = ?" if task_id is not None else ""
    rows = conn.execute(
        f"SELECT {_RUN_COLUMNS} FROM runs{where} ORDER BY task_id, attempt",
        (task_id,) if task_id is not None else (),
    ).fetchall()
    return [Attempt(*r) for r in rows]


def latest_attempt(conn: sqlite3.Connection, task_id: str) -> Attempt | None:
    row = conn.execute(
        f"SELECT {_RUN_COLUMNS} FROM runs WHERE task_id = ? ORDER BY attempt DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return Attempt(*row) if row else None


def running_rows(conn: sqlite3.Connection) -> list[Task]:
    return [
        _row_to_task(r)
        for r in conn.execute(
            f"SELECT {_COLUMNS} FROM tasks WHERE status = 'running' ORDER BY created_at, task_id"
        ).fetchall()
    ]


def interrupt_if(
    conn: sqlite3.Connection, task_id: str, *, pid: int, reason: str, now: str
) -> Task | None:
    with transaction(conn):
        current = get(conn, task_id)
        if current.status != "running" or current.pid != pid:
            return None
        return interrupt(conn, task_id, reason, now)


def note_running_if(
    conn: sqlite3.Connection, task_id: str, *, pid: int | None, reason: str
) -> Task | None:
    """Record a recovery error without releasing uncertain process ownership or its slot."""
    with transaction(conn):
        cur = conn.execute(
            "UPDATE tasks SET reason = ? WHERE task_id = ? AND status = 'running' AND pid IS ?",
            (safe_reason(reason), task_id, pid),
        )
        return get(conn, task_id) if cur.rowcount else None


def fail_if_interrupted_final(
    conn: sqlite3.Connection, task_id: str, max_attempts: int, now: str
) -> Task | None:
    with transaction(conn):
        current = get(conn, task_id)
        if current.status != "interrupted" or current.attempts < max_attempts:
            return None
        reason = f"attempt {current.attempts} of {max_attempts} interrupted: {current.reason}"
        result = _transition(
            conn,
            task_id,
            ("interrupted",),
            "status = ?, reason = ?, finished_at = ?",
            ("failed", safe_reason(reason), now),
        )
        finish_attempt(conn, task_id, current.attempts, "failed", now)
        return result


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
    with transaction(conn):
        task = _transition(
            conn,
            task_id,
            ("running",),
            "status = ?, reason = ?, finished_at = ?, pid = NULL, slot = NULL",
            (status, safe_reason(reason), now),
        )
        finish_attempt(conn, task_id, task.attempts, status, now)
        return task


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
