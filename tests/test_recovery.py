import json
import os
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
        from pathlib import Path

        database = Path(conn.execute("PRAGMA database_list").fetchone()[2])
        queue.update_attempt(
            conn,
            t.task_id,
            1,
            codex_pid=codex_pid,
            supervisor_pid=codex_pid,
            control_port=12345,
            control_token="1" * 64,
            control_path=str(database.parent / "proof.json"),
        )
    return t


def test_recover_marks_dead_row_interrupted(settings, conn):
    claimed(conn, codex_pid=77)
    killed = []
    rows = recover(settings, conn, alive=lambda p: False, kill=killed.append, now=lambda: NOW)
    assert [c.supervisor_pid for c in killed] == [77] and len(rows) == 1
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
        if pid.supervisor_pid == 77:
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
        observed.append(pid.supervisor_pid)

    try:
        recover(settings, conn, alive=lambda p: False, kill=kill)
        assert observed == [77] and queue.get(conn, TID).status == "interrupted"
    finally:
        other.close()


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_recover_kills_real_orphan(settings, conn, tmp_path):
    import concurrent.futures
    import threading

    from pilot.codex_client import child_env, run_codex
    from pilot.supervision import request_stop
    from tests.test_codex_client import _alive

    d = settings.state_dir / "runs" / TID
    d.mkdir(parents=True)
    childfile = tmp_path / "child.pid"
    controls, pids = [], []
    started = threading.Event()

    def on_start(pid):
        pids.append(pid)
        started.set()

    with concurrent.futures.ThreadPoolExecutor() as pool:
        future = pool.submit(
            run_codex,
            [
                sys.executable,
                str(FAKE_CODEX),
                "exec",
                "--json",
                "-o",
                f"runs/{TID}/result.json",
                "Go",
            ],
            cwd=tmp_path,
            stdout_path=d / "events.jsonl",
            stderr_path=d / "stderr.log",
            timeout_s=10,
            env=dict(
                child_env(os.environ),
                FAKE_CODEX_MODE="hang",
                FAKE_CODEX_CHILD_PID_FILE=str(childfile),
            ),
            on_owned=controls.append,
            on_start=on_start,
        )
        try:
            assert started.wait(5)
            deadline = time.monotonic() + 5
            while not childfile.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            child = int(childfile.read_text())
            claimed(conn)
            control = controls[0]
            queue.update_attempt(
                conn,
                TID,
                1,
                codex_pid=pids[0],
                control_port=control.port,
                control_token=control.token,
                control_path=str(control.completion_path),
                supervisor_pid=control.supervisor_pid,
            )
            rows = recover(settings, conn, alive=lambda pid: False)
            assert rows[0].new_status == "interrupted"
            assert future.result(timeout=5).exit_code != 0
            assert not _alive(child) and not _alive(pids[0])
        finally:
            if controls:
                request_stop(controls[0])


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
    assert [c.supervisor_pid for c in killed] == [77] and retried[0].new_status == "interrupted"
    assert queue.claim(conn, pid=9001, ceiling=2, now=NOW).task_id == TID


def test_final_attempt_cleanup_failure_keeps_ownership(settings, conn):
    claimed(conn)
    queue.interrupt(conn, TID, "died", NOW)
    queue.claim(conn, pid=4242, ceiling=2, now=NOW)
    queue.update_attempt(
        conn,
        TID,
        2,
        codex_pid=77,
        supervisor_pid=77,
        control_port=12345,
        control_token="1" * 64,
        control_path=str(settings.state_dir / "proof.json"),
    )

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


def test_legacy_attempt_without_identity_cannot_signal_pid(settings, conn):
    claimed(conn, codex_pid=22222)
    conn.execute(
        "UPDATE runs SET launch_protocol=0, control_port=NULL, "
        "control_token=NULL, control_path=NULL"
    )
    signaled = []
    rows = recover(settings, conn, alive=lambda p: False, kill=signaled.append)
    assert signaled == []
    assert rows[0].new_status == "running"
    assert queue.get(conn, TID).slot == 1
    assert "ownership" in queue.get(conn, TID).reason


def test_legacy_prestart_ambiguity_retains_slot(settings, conn):
    claimed(conn)
    conn.execute("UPDATE runs SET launch_protocol=0")
    rows = recover(settings, conn, alive=lambda p: False)
    assert rows[0].new_status == "running"
    assert queue.get(conn, TID).slot == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX controlled worker crash")
def test_worker_death_before_codex_pid_persistence_is_recoverable(temp_repo, conn, tmp_path):
    import signal
    import subprocess
    from pathlib import Path

    from pilot.supervision import Control, request_stop
    from tests.test_codex_client import _alive

    settings = load_settings()
    marker = tmp_path / "actual-child.pid"
    script = tmp_path / "crash-worker.py"
    script.write_text("""import os, signal
from pathlib import Path
from pilot import queue, runner
from pilot.config import load_settings
s = load_settings()
c = queue.connect(s.db_path)
original = runner.update_attempt
def die_before_pid(conn, task_id, attempt, **fields):
    if 'codex_pid' in fields:
        Path(os.environ['FAKE_REVIEW_PID']).write_text(str(fields['codex_pid']))
        os.kill(os.getpid(), signal.SIGKILL)
    return original(conn, task_id, attempt, **fields)
runner.update_attempt = die_before_pid
runner.run_once(s, c)
""")
    queue.submit(
        conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0), Decision(True, ()), NOW
    )
    worker = subprocess.Popen(
        [sys.executable, str(script)],
        env=dict(os.environ, FAKE_CODEX_MODE="hang", FAKE_REVIEW_PID=str(marker)),
        stdin=subprocess.DEVNULL,
    )
    try:
        assert worker.wait(timeout=10) == -signal.SIGKILL
        actual_pid = int(marker.read_text())
        a = queue.latest_attempt(conn, TID)
        assert a.codex_pid is None and a.control_port is not None
        assert _alive(actual_pid)
        recovered = recover(settings, conn)
        assert recovered[0].new_status == "interrupted"
        assert recovered[0].codex_pid == actual_pid
        assert not _alive(actual_pid)
        assert queue.latest_attempt(conn, TID).control_stopped == 1
        assert queue.get(conn, TID).status != "accepted"
    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait()
        a = queue.latest_attempt(conn, TID)
        if a.control_port:
            request_stop(
                Control(a.control_port, a.control_token, Path(a.control_path), a.supervisor_pid)
            )
