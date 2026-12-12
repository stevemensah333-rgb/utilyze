"""Worker drain loops; concurrency is enforced by SQLite, never by parent count."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable

from pilot import queue
from pilot.config import CEILING, Settings
from pilot.recovery import recover
from pilot.runner import run_once


def recover_and_report(settings: Settings, conn: sqlite3.Connection) -> bool:
    okay = True
    for row in recover(settings, conn):
        pending = row.new_status == "running"
        okay = okay and not pending
        prefix = "recovery pending" if pending else "recovered"
        reason = queue.get(conn, row.task_id).reason
        print(
            f"{prefix} {row.task_id} {row.new_status} "
            f"(worker {row.worker_pid}, codex {row.codex_pid})" + (f": {reason}" if reason else ""),
            flush=True,
        )
    return okay


def worker_loop(settings: Settings) -> int:
    conn = queue.connect(settings.db_path)
    status = 0
    prefix = f"[worker {os.getpid()}]"
    try:
        while (result := run_once(settings, conn)) is not None:
            print(
                f"{prefix} {result.task_id} {result.status}"
                + (f" {result.reason}" if result.reason else ""),
                flush=True,
            )
            if result.status != "completed":
                status = 1
        running = len(queue.running_rows(conn))
        if running >= CEILING:
            reason = f"ceiling reached: {running} running; exiting"
        else:
            reason = "no claimable tasks; exiting"
        print(f"{prefix} {reason}", flush=True)
        return status
    finally:
        conn.close()


def _spawn(argv: list[str]) -> subprocess.Popen:
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL)


def run_workers(
    settings: Settings, n: int, *, spawn: Callable[[list[str]], subprocess.Popen] = _spawn
) -> int:
    if not 1 <= n <= CEILING:
        raise ValueError("--workers must be between 1 and 2")
    conn = queue.connect(settings.db_path)
    try:
        recovery_ok = recover_and_report(settings, conn)
    finally:
        conn.close()
    children = []
    try:
        for _ in range(n):
            children.append(spawn([sys.executable, "-m", "pilot.cli", "run", "--worker"]))
    except BaseException as exc:
        # Do not abandon work already started when a later spawn fails.
        for child in children:
            try:
                child.wait()
            except BaseException as wait_error:
                exc.add_note(f"while waiting for a started worker: {wait_error}")
        raise
    statuses = [child.wait() for child in children]
    return 0 if recovery_ok and all(code == 0 for code in statuses) else 1
