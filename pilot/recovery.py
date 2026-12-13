"""Recover dead runners once at startup, before any new worker claims."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pilot import queue
from pilot.clock import utc_now
from pilot.codex_client import kill_orphan, parse_events
from pilot.config import Settings
from pilot.naming import attempt_names, private_dirname
from pilot.procs import pid_alive
from pilot.supervision import Completion, Control, OwnershipError


@dataclass
class Recovered:
    task_id: str
    worker_pid: int
    codex_pid: int | None
    new_status: str
    session_id: str | None


@dataclass
class _CleanupProgress:
    codex_pid: int | None = None
    safe_to_release: bool = False


def _stop_owned_attempt(conn, row, attempt, kill, progress: _CleanupProgress) -> None:
    if attempt.control_stopped:
        progress.safe_to_release = True
    elif attempt.control_port is not None:
        if not attempt.control_token or not attempt.control_path:
            raise OwnershipError("incomplete supervisor ownership metadata")
        control = Control(
            attempt.control_port,
            attempt.control_token,
            Path(attempt.control_path),
            attempt.supervisor_pid,
        )
        completion = kill(control)
        if isinstance(completion, Completion) and completion.codex_pid is not None:
            progress.codex_pid = completion.codex_pid
            queue.update_attempt(conn, row.task_id, attempt.attempt, codex_pid=progress.codex_pid)
        queue.update_attempt(conn, row.task_id, attempt.attempt, control_stopped=1)
        progress.safe_to_release = True
    elif attempt.launch_protocol == 1 and progress.codex_pid is None:
        # The new protocol cannot execute before control metadata commits.
        progress.safe_to_release = True
    else:
        raise OwnershipError("process ownership unconfirmed; numeric PID cleanup refused")


def _record_recovery_failure(conn, row, exc, progress: _CleanupProgress, now):
    with queue.transaction(conn):
        current = queue.get(conn, row.task_id)
        if current.status != "running" or current.pid != row.pid:
            return None
        reason = f"recovery error: {type(exc).__name__}: {exc}"
        if progress.safe_to_release:
            current = queue.fail(conn, row.task_id, reason, now())
        else:
            current = queue.note_running_if(
                conn,
                row.task_id,
                pid=row.pid,
                reason=f"{reason}; process cleanup unconfirmed; slot retained",
            )
            if current is None:
                return None
    return current


def recover(
    settings: Settings,
    conn: sqlite3.Connection,
    *,
    alive: Callable[[int], bool] = pid_alive,
    kill: Callable[[Control], object] = kill_orphan,
    now: Callable[[], str] = utc_now,
) -> list[Recovered]:
    recovered = []
    for row in queue.running_rows(conn):
        progress = _CleanupProgress()
        try:
            if row.pid is None:
                raise ValueError("running row has no runner pid")
            if alive(row.pid):
                continue
            # Recheck ownership under the same writer lock as the transition. A finishing
            # worker or another recovery pass may have changed the snapshot above. Holding
            # the lock through kill prevents a fresh claim racing the orphan cleanup.
            with queue.transaction(conn):
                current = queue.get(conn, row.task_id)
                if current.status != "running" or current.pid != row.pid:
                    continue
                attempt = queue.latest_attempt(conn, row.task_id)
                if attempt is None:
                    raise OwnershipError("legacy task has no authenticated launch ownership")
                progress.codex_pid = attempt.codex_pid
                _stop_owned_attempt(conn, row, attempt, kill, progress)
                dirname = attempt.capture_dir or private_dirname(
                    attempt_names(row.task_id, attempt.attempt)[1]
                )
                summary = parse_events(settings.state_dir / "runs" / dirname / "events.jsonl")
                if summary.session_id and not current.session_id:
                    queue.set_session(conn, row.task_id, summary.session_id)
                current = queue.interrupt_if(
                    conn, row.task_id, pid=row.pid, reason=f"runner died (pid {row.pid})", now=now()
                )
                if current is None:
                    continue
                final = queue.fail_if_interrupted_final(
                    conn, row.task_id, settings.max_attempts, now()
                )
                current = final or current
        except Exception as exc:  # one broken attempt must not prevent the rest recovering
            current = _record_recovery_failure(conn, row, exc, progress, now)
            if current is None:
                continue
        recovered.append(
            Recovered(
                row.task_id, row.pid or 0, progress.codex_pid, current.status, current.session_id
            )
        )
    return recovered
