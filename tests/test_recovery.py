import json
import os
import subprocess
import sys
import time

import pytest

from pilot import queue
from pilot.admit import Decision, TaskRequest
from pilot.config import load_settings
from pilot.recovery import recover
from tests.conftest import FAKE_CODEX

NOW = "2026-12-12T10:00:00.000Z"
TID = "logistic_fit-0001"
SID = "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def settings():
    return load_settings()


@pytest.fixture
def conn(settings):
    c = queue.connect(settings.db_path)
    yield c
    c.close()


def claimed(conn, tid=TID, codex_pid=None):
    queue.submit(
        conn, tid, TaskRequest("G1", "logistic_fit", {"seed": 1}, 0), Decision(True, ()), NOW
    )
    t = queue.claim(conn, pid=4242, ceiling=2, now=NOW)
    if codex_pid:
        queue.update_attempt(conn, t.task_id, 1, codex_pid=codex_pid)
    return t


def test_recover_marks_dead_row_interrupted(settings, conn):
    claimed(conn, codex_pid=77)
    killed = []
    rows = recover(settings, conn, alive=lambda p: False, kill=killed.append, now=lambda: NOW)
    assert killed == [77] and len(rows) == 1
    assert rows[0].task_id == TID and rows[0].worker_pid == 4242 and rows[0].codex_pid == 77
    t = queue.get(conn, TID)
    assert t.status == "interrupted" and t.reason == "runner died (pid 4242)"
    assert queue.latest_attempt(conn, TID).outcome == "interrupted"


def test_recover_leaves_live_rows(settings, conn):
    claimed(conn, codex_pid=77)
    killed = []
    assert recover(settings, conn, alive=lambda p: True, kill=killed.append) == []
    assert queue.get(conn, TID).status == "running" and killed == []


def test_recover_dead_worker_without_codex_pid(settings, conn):
    claimed(conn)
    killed = []
    rows = recover(settings, conn, alive=lambda p: False, kill=killed.append)
    assert rows[0].new_status == "interrupted" and killed == []


def test_recover_skips_row_finished_meanwhile(settings, conn):
    claimed(conn, codex_pid=77)
    killed = []

    def alive(pid):
        queue.complete(conn, TID, NOW)
        return False

    assert recover(settings, conn, alive=alive, kill=killed.append) == []
    assert queue.get(conn, TID).status == "completed" and killed == []


def test_recover_salvages_session_id(settings, conn):
    claimed(conn)
    d = settings.state_dir / "runs" / TID
    d.mkdir(parents=True)
    (d / "events.jsonl").write_text(
        json.dumps({"type": "thread.started", "thread_id": SID}) + "\n{"
    )
    rows = recover(settings, conn, alive=lambda p: False)
    assert rows[0].session_id == SID and queue.get(conn, TID).session_id == SID


def test_recover_final_attempt_fails(settings, conn):
    claimed(conn)
    queue.interrupt(conn, TID, "died", NOW)
    queue.claim(conn, pid=4242, ceiling=2, now=NOW)
    rows = recover(settings, conn, alive=lambda p: False)
    assert rows[0].new_status == "failed"
    assert queue.get(conn, TID).reason == "attempt 2 of 2 interrupted: runner died (pid 4242)"
    assert queue.claim(conn, pid=4242, ceiling=2, now=NOW) is None


def test_recover_bad_row_does_not_stop_other_rows(settings, conn):
    claimed(conn, codex_pid=77)
    claimed(conn, tid="logistic_fit-0002", codex_pid=78)

    def kill(pid):
        if pid == 77:
            raise RuntimeError("cannot kill \ud800")

    rows = recover(settings, conn, alive=lambda p: False, kill=kill)
    assert len(rows) == 2
    assert queue.get(conn, TID).status == "running"
    assert "slot retained" in queue.get(conn, TID).reason
    assert "cannot kill" in queue.get(conn, TID).reason
    queue.get(conn, TID).reason.encode("utf-8")
    assert queue.get(conn, "logistic_fit-0002").status == "interrupted"


def test_recover_holds_slot_until_orphan_killed(settings, conn):
    import sqlite3

    claimed(conn, codex_pid=77)
    observed = []
    other = queue.connect(settings.db_path)
    other.execute("PRAGMA busy_timeout=1")

    def kill(pid):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            queue.claim(other, pid=9, ceiling=2, now=NOW)
        observed.append(pid)

    try:
        recover(settings, conn, alive=lambda p: False, kill=kill)
        assert observed == [77] and queue.get(conn, TID).status == "interrupted"
    finally:
        other.close()


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_recover_kills_real_orphan(settings, conn, tmp_path):
    from pilot.codex_client import kill_orphan
    from tests.test_codex_client import _alive

    d = settings.state_dir / "runs" / TID
    d.mkdir(parents=True)
    childfile = tmp_path / "child.pid"
    with (d / "events.jsonl").open("wb") as out:
        p = subprocess.Popen(
            [
                sys.executable,
                str(FAKE_CODEX),
                "exec",
                "--json",
                "-o",
                f"runs/{TID}/result.json",
                "Go",
            ],
            env=dict(os.environ, FAKE_CODEX_MODE="hang", FAKE_CODEX_CHILD_PID_FILE=str(childfile)),
            stdin=subprocess.DEVNULL,
            stdout=out,
            start_new_session=True,
        )
    try:
        deadline = time.monotonic() + 5
        while not childfile.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        child = int(childfile.read_text())
        claimed(conn, codex_pid=p.pid)
        rows = recover(settings, conn, alive=lambda pid: False)
        assert rows[0].new_status == "interrupted"
        assert p.wait(timeout=5) != 0
        deadline = time.monotonic() + 5
        while _alive(child) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not _alive(child)
    finally:
        kill_orphan(p.pid)
        p.wait(timeout=5)


def test_cleanup_failure_retains_slot_until_retry_succeeds(settings, conn):
    claimed(conn, codex_pid=77)
    queue.submit(
        conn,
        "logistic_fit-0002",
        TaskRequest("G1", "logistic_fit", {"seed": 2}, 0),
        Decision(True, ()),
        NOW,
    )
    queue.submit(
        conn,
        "logistic_fit-0003",
        TaskRequest("G1", "logistic_fit", {"seed": 3}, 0),
        Decision(True, ()),
        NOW,
    )

    def cannot_kill(pid):
        raise RuntimeError("orphan termination failed")

    rows = recover(settings, conn, alive=lambda pid: False, kill=cannot_kill)
    assert rows[0].new_status == "running"
    task = queue.get(conn, TID)
    assert task.pid == 4242 and task.slot == 1 and task.attempts == 1
    assert "slot retained" in task.reason and "orphan termination failed" in task.reason
    assert queue.latest_attempt(conn, TID).outcome is None
    assert queue.claim(conn, pid=9000, ceiling=2, now=NOW).slot == 2
    assert queue.claim(conn, pid=9001, ceiling=2, now=NOW) is None
    killed = []
    retried = recover(settings, conn, alive=lambda pid: pid == 9000, kill=killed.append)
    assert killed == [77] and retried[0].new_status == "interrupted"
    assert queue.claim(conn, pid=9001, ceiling=2, now=NOW).task_id == TID


def test_final_attempt_cleanup_failure_keeps_ownership(settings, conn):
    claimed(conn)
    queue.interrupt(conn, TID, "died", NOW)
    queue.claim(conn, pid=4242, ceiling=2, now=NOW)
    queue.update_attempt(conn, TID, 2, codex_pid=77)

    def cannot_kill(pid):
        raise OSError("taskkill failed")

    rows = recover(settings, conn, alive=lambda pid: False, kill=cannot_kill)
    assert rows[0].new_status == "running"
    assert queue.get(conn, TID).slot == 1
    assert queue.latest_attempt(conn, TID).finished_at is None
    rows = recover(settings, conn, alive=lambda pid: False, kill=lambda pid: None)
    assert rows[0].new_status == "failed"
    assert queue.get(conn, TID).reason.startswith("attempt 2 of 2 interrupted:")


def test_unconfirmed_runner_liveness_retains_slot(settings, conn):
    claimed(conn, codex_pid=77)
    killed = []

    def unknown(pid):
        raise OSError("liveness probe failed")

    rows = recover(settings, conn, alive=unknown, kill=killed.append)
    assert rows[0].new_status == "running" and killed == []
    assert queue.get(conn, TID).slot == 1
    assert "liveness probe failed" in queue.get(conn, TID).reason
