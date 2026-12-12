import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pilot import queue, workers
from pilot.admit import Decision, TaskRequest
from pilot.clock import utc_now
from pilot.config import load_settings


def add(conn, n):
    queue.submit(
        conn,
        f"logistic_fit-{n:04d}",
        TaskRequest("G1", "logistic_fit", {"seed": n}, 0),
        Decision(True, ()),
        utc_now(),
    )


def test_workers_bounds(temp_repo):
    for n in (0, 3):
        with pytest.raises(ValueError, match="--workers must be between 1 and 2"):
            workers.run_workers(load_settings(), n)


def test_run_workers_spawns_n_children(temp_repo, monkeypatch):
    calls = []

    def recovered(settings, conn):
        calls.append("recovery")
        return []

    class Child:
        def wait(self):
            calls.append("wait")
            return 0

    def spawn(argv):
        calls.append(argv)
        return Child()

    monkeypatch.setattr(workers, "recover", recovered)
    assert workers.run_workers(load_settings(), 2, spawn=spawn) == 0
    argv = [sys.executable, "-m", "pilot.cli", "run", "--worker"]
    assert calls == ["recovery", argv, argv, "wait", "wait"]


def test_parent_waits_for_all_children_after_failure(temp_repo):
    waited = []

    class Child:
        def __init__(self, n):
            self.n = n

        def wait(self):
            waited.append(self.n)
            return self.n

    children = iter([Child(1), Child(0)])
    assert workers.run_workers(load_settings(), 2, spawn=lambda argv: next(children)) == 1
    assert waited == [1, 0]


def test_worker_loop_drains_queue(temp_repo, capsys):
    settings = load_settings()
    c = queue.connect(settings.db_path)
    for n in (1, 2, 3):
        add(c, n)
    assert workers.worker_loop(settings) == 0
    assert {t.status for t in queue.list_tasks(c)} == {"completed"}
    assert "no claimable tasks; exiting" in capsys.readouterr().out
    c.close()


def test_worker_loop_reports_ceiling(temp_repo, capsys):
    settings = load_settings()
    c = queue.connect(settings.db_path)
    for n in (1, 2, 3):
        add(c, n)
    for _ in range(2):
        queue.claim(c, pid=os.getpid(), ceiling=2, now=utc_now())
    assert workers.worker_loop(settings) == 0
    assert f"[worker {os.getpid()}] ceiling reached: 2 running; exiting" in capsys.readouterr().out
    assert queue.get(c, "logistic_fit-0003").status == "admitted"
    c.close()


def test_worker_loop_failure_exit_1(temp_repo, monkeypatch):
    settings = load_settings()
    c = queue.connect(settings.db_path)
    add(c, 1)
    c.close()
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    assert workers.worker_loop(settings) == 1


def test_two_parents_never_exceed_ceiling(temp_repo, tmp_path):
    settings = load_settings()
    c = queue.connect(settings.db_path)
    for n in range(1, 5):
        add(c, n)
    timeline = tmp_path / "timeline.jsonl"
    env = dict(os.environ, FAKE_CODEX_SLEEP_S="1", FAKE_CODEX_TIMELINE=str(timeline))
    fake = json.loads(env["PILOT_CODEX_CMD"])
    assert fake[0] == sys.executable and Path(fake[1]).name == "fake_codex.py"
    parents = [
        subprocess.Popen(
            [sys.executable, "-m", "pilot.cli", "run", "--workers", "2"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        for _ in range(2)
    ]
    try:
        for p in parents:
            stdout, stderr = p.communicate(timeout=30)
            assert p.returncode == 0, stdout + stderr
            assert "exiting" in stdout
    finally:
        for p in parents:
            if p.poll() is None:
                p.kill()
                p.communicate(timeout=5)
    rows = [json.loads(line) for line in timeline.read_text().splitlines()]
    assert len(rows) == 8
    edges = [(r["start"], 1) if r["end"] is None else (r["end"], -1) for r in rows]
    active = peak = 0
    for _, change in sorted(edges):
        active += change
        peak = max(peak, active)
    assert active == 0 and peak <= 2
    assert len(queue.list_tasks(c)) == 4
    assert all(t.status == "completed" for t in queue.list_tasks(c))
    c.close()


def test_parent_reports_retained_orphan_cleanup_failure(temp_repo, monkeypatch, capsys):
    from pilot.recovery import recover

    settings = load_settings()
    c = queue.connect(settings.db_path)
    add(c, 1)
    queue.claim(c, pid=4242, ceiling=2, now=utc_now())
    queue.update_attempt(
        c,
        "logistic_fit-0001",
        1,
        codex_pid=77,
        supervisor_pid=77,
        control_port=12345,
        control_token="1" * 64,
        control_path=str(settings.state_dir / "proof.json"),
    )

    def cannot_kill(pid):
        raise OSError("cannot kill orphan")

    def recover_with_failure(s, conn):
        return recover(s, conn, alive=lambda pid: False, kill=cannot_kill)

    class Child:
        def wait(self):
            return 0

    monkeypatch.setattr(workers, "recover", recover_with_failure)
    assert workers.run_workers(settings, 1, spawn=lambda argv: Child()) == 1
    out = capsys.readouterr().out
    assert "cannot kill orphan" in out and "slot retained" in out
    assert queue.get(c, "logistic_fit-0001").status == "running"
    c.close()


def test_partial_startup_waits_for_existing_child(temp_repo):
    waited = []
    calls = []

    class Child:
        def wait(self):
            waited.append("first")
            return 0

    def spawn(argv):
        calls.append(argv)
        if len(calls) == 2:
            raise OSError("second spawn failed")
        return Child()

    with pytest.raises(OSError, match="second spawn failed"):
        workers.run_workers(load_settings(), 2, spawn=spawn)
    assert waited == ["first"]


def test_qualification_one_attempt_never_launches_retry(temp_repo, monkeypatch, tmp_path):

    timeline = tmp_path / "timeline.jsonl"
    monkeypatch.setenv("PILOT_MAX_ATTEMPTS", "1")
    monkeypatch.setenv("PILOT_TIMEOUT_S", "2")
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    monkeypatch.setenv("FAKE_CODEX_TIMELINE", str(timeline))
    settings = load_settings()
    c = queue.connect(settings.db_path)
    add(c, 1)
    assert workers.run_workers(settings, 2) == 1
    rows = queue.list_tasks(c)
    assert rows[0].status == "failed" and rows[0].attempts == 1
    assert rows[0].reason.startswith("attempt 1 of 1 interrupted:")
    starts = [json.loads(line) for line in timeline.read_text().splitlines()]
    assert len([r for r in starts if r["end"] is None]) == 1
    c.close()
