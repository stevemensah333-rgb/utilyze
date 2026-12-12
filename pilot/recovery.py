"""Recover dead runners once at startup, before any new worker claims."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from pilot import queue
from pilot.clock import utc_now
from pilot.codex_client import kill_orphan, parse_events
from pilot.config import MAX_ATTEMPTS, Settings
from pilot.naming import attempt_names, private_dirname
from pilot.procs import pid_alive


@dataclass
class Recovered:
    task_id: str
    worker_pid: int
    codex_pid: int | None
    new_status: str
    session_id: str | None


def recover(
    settings: Settings,
    conn: sqlite3.Connection,
    *,
    alive: Callable[[int], bool] = pid_alive,
    kill: Callable[[int], None] = kill_orphan,
    now: Callable[[], str] = utc_now,
) -> list[Recovered]:
    recovered = []
    for row in queue.running_rows(conn):
        codex_pid = None
        safe_to_release = False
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
                if attempt:
                    codex_pid = attempt.codex_pid
                    if codex_pid is not None:
                        kill(codex_pid)
                    safe_to_release = True
                    path = (
                        settings.state_dir
                        / "runs"
                        / private_dirname(attempt_names(row.task_id, attempt.attempt)[1])
                        / "events.jsonl"
                    )
                    summary = parse_events(path)
                    if summary.session_id and not current.session_id:
                        queue.set_session(conn, row.task_id, summary.session_id)
                else:
                    safe_to_release = True  # legacy/pre-start attempt with no recorded Codex
                current = queue.interrupt_if(
                    conn, row.task_id, pid=row.pid, reason=f"runner died (pid {row.pid})", now=now()
                )
                if current is None:
                    continue
                final = queue.fail_if_interrupted_final(conn, row.task_id, MAX_ATTEMPTS, now())
                current = final or current
        except Exception as exc:  # one broken attempt must not prevent the rest recovering
            with queue.transaction(conn):
                current = queue.get(conn, row.task_id)
                if current.status != "running" or current.pid != row.pid:
                    continue
                reason = f"recovery error: {type(exc).__name__}: {exc}"
                if safe_to_release:
                    current = queue.fail(conn, row.task_id, reason, now())
                else:
                    current = queue.note_running_if(
                        conn,
                        row.task_id,
                        pid=row.pid,
                        reason=f"{reason}; process cleanup unconfirmed; slot retained",
                    )
                    if current is None:
                        continue
        recovered.append(
            Recovered(row.task_id, row.pid or 0, codex_pid, current.status, current.session_id)
        )
    return recovered
