"""M2 qualification scenarios through CLI subprocesses. Always fake Codex."""

from __future__ import annotations

import json
import os
import time
from contextlib import closing
from pathlib import Path

import pytest

from pilot import queue
from tests.test_e2e import _cli, _msg

pytestmark = pytest.mark.slow


def environment(**extra: str) -> dict[str, str]:
    base = {
        k: v
        for k, v in os.environ.items()
        if k not in ("CODEX_API_KEY", "OPENAI_API_KEY", "PILOT_TIMEOUT_S", "PILOT_RESUME_ENABLED")
        and not k.startswith("FAKE_CODEX_")
    }
    return {**base, "FAKE_CODEX_MODE": "success", **extra}


def submit_tasks(env: dict[str, str], seeds: list[int]) -> list[str]:
    ids = []
    for seed in seeds:
        p = _cli(env, "submit", "--goal", "G1", "--type", "logistic_fit", "--seed", str(seed))
        assert p.returncode == 0, _msg("submit", p)
        ids.append(p.stdout.split()[0])
    return ids


def tasks(env: dict[str, str]) -> dict:
    p = _cli(env, "status", "--json")
    assert p.returncode == 0, _msg("status", p)
    return {t["task_id"]: t for t in json.loads(p.stdout)}


def attempts(env: dict[str, str]) -> list[queue.Attempt]:
    with closing(queue.connect(Path(env["PILOT_STATE_DIR"]) / "pilot.sqlite3")) as c:
        return queue.list_attempts(c)


def timeline_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def verify_all(env: dict[str, str], ids: list[str]) -> None:
    for tid in ids:
        p = _cli(env, "verify", tid)
        assert p.returncode == 0, _msg("verify", p)
    assert {t["status"] for t in tasks(env).values()} == {"accepted"}


def peak_concurrency(rows: list[dict], killed: dict[int, float] | None = None) -> int:
    starts = {r["pid"]: r for r in rows if r["end"] is None}
    ends = {r["pid"]: r["end"] for r in rows if r["end"] is not None}
    edges = []
    for pid, row in starts.items():
        end = ends.get(pid, (killed or {}).get(pid))
        assert end is not None, f"invocation {pid} has neither an end nor a confirmed kill"
        edges.extend([(row["start"], 1), (end, -1)])
    active = peak = 0
    for _, change in sorted(edges):
        active += change
        peak = max(peak, active)
    assert active == 0
    return peak


def test_q2_two_workers_in_parallel(temp_repo, tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    env = environment(FAKE_CODEX_SLEEP_S="3", FAKE_CODEX_TIMELINE=str(timeline))
    ids = submit_tasks(env, [21, 22])
    start = time.monotonic()
    p = _cli(env, "run", "--workers", "2")
    wall_s = time.monotonic() - start
    assert p.returncode == 0, _msg("run", p)
    verify_all(env, ids)
    rows = timeline_rows(timeline)
    intervals = [r for r in rows if r["end"] is not None]
    assert len(intervals) == 2 and len(rows) == 4
    overlap = min(r["end"] for r in intervals) - max(r["start"] for r in intervals)
    assert overlap >= 2.0 and wall_s < 6.0, (overlap, wall_s, p.stdout)
    assert len({r["cwd"] for r in intervals}) == 2
    assert all(r["sub"] == "exec" for r in intervals)
    root = Path(env["PILOT_WORKTREE_ROOT"])
    assert all(Path(r["cwd"]).is_relative_to(root) for r in intervals)
    a, b = attempts(env)
    assert a.worker_pid != b.worker_pid and {a.slot, b.slot} == {1, 2}
    assert a.claimed_at < b.finished_at and b.claimed_at < a.finished_at
    assert peak_concurrency(rows) == 2
    print(
        f"Q2: overlap_s={overlap:.3f}, run_wall_s={wall_s:.3f}, accepted={len(ids)}, peak_fakes=2"
    )


def background(env: dict[str, str], workers: int = 2):
    import subprocess
    import sys

    fake = json.loads(env["PILOT_CODEX_CMD"])
    assert fake[0] == sys.executable and Path(fake[1]).name == "fake_codex.py"
    return subprocess.Popen(
        [sys.executable, "-m", "pilot.cli", "run", "--workers", str(workers)],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def wait_for(read, predicate, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = read()
        if predicate(value):
            return value
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting; last observation: {value!r}")


def parent_result(parent, expected):
    stdout, stderr = parent.communicate(timeout=40)
    assert parent.returncode == expected, (parent.returncode, stdout, stderr)
    return stdout


def cleanup_background(env, *parents):
    import signal

    from pilot.codex_client import kill_orphan
    from pilot.supervision import Control

    # Only rows still running in this test's temporary queue need crash cleanup.
    with closing(queue.connect(Path(env["PILOT_STATE_DIR"]) / "pilot.sqlite3")) as c:
        for task in queue.running_rows(c):
            if task.pid:
                try:
                    os.kill(task.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            attempt = queue.latest_attempt(c, task.task_id)
            if attempt and attempt.control_port and not attempt.control_stopped:
                kill_orphan(
                    Control(
                        attempt.control_port,
                        attempt.control_token,
                        Path(attempt.control_path),
                        attempt.supervisor_pid,
                    )
                )
    for parent in parents:
        if parent.poll() is None:
            parent.kill()
        parent.communicate(timeout=5)


def assert_distinct_overlapping_attempts(rows):
    assert len({a.worktree for a in rows}) == len(rows)
    for a in rows:
        assert a.finished_at is not None
        for b in rows:
            if a is not b and a.claimed_at < b.finished_at and b.claimed_at < a.finished_at:
                assert a.slot != b.slot and a.worktree != b.worktree


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals for killed-worker recovery")
def test_q3_third_task_waits_and_killed_run_recovers(temp_repo, tmp_path):
    import signal

    from tests.test_codex_client import _alive

    timeline = tmp_path / "timeline.jsonl"
    env = environment(FAKE_CODEX_SLEEP_S="4", FAKE_CODEX_TIMELINE=str(timeline))
    a, b, c = ids = submit_tasks(env, [31, 32, 33])
    parent = background(env)
    try:
        waiting = wait_for(
            lambda: tasks(env),
            lambda rows: (
                rows[a]["status"] == "running"
                and rows[b]["status"] == "running"
                and rows[c]["status"] == "admitted"
            ),
        )
        worker_pid = waiting[a]["pid"]
        started = wait_for(
            lambda: timeline_rows(timeline),
            lambda rows: any(r["task_id"] == a and r["end"] is None for r in rows),
        )
        orphan = next(r for r in started if r["task_id"] == a and r["end"] is None)
        orphan_pid = orphan["pid"]
        # Without this stop, A's four-second fake finishes before serial B+C. Keep a
        # real orphan alive so the recovery assertion proves kill, not natural exit.
        os.killpg(orphan_pid, signal.SIGSTOP)
        os.kill(worker_pid, signal.SIGKILL)
        parent_result(parent, 1)
        after = tasks(env)
        assert after[a]["status"] == "running"
        assert after[b]["status"] == after[c]["status"] == "completed"
        assert _alive(orphan_pid)
        assert not any(
            r["pid"] == orphan_pid and r["end"] is not None for r in timeline_rows(timeline)
        )
        recovery_start = time.monotonic()
        second = _cli({**env, "FAKE_CODEX_SLEEP_S": "0"}, "run", "--workers", "2")
        recovery_s = time.monotonic() - recovery_start
        assert second.returncode == 0, _msg("recovery run", second)
        assert f"recovered {a} interrupted" in second.stdout
        assert not _alive(orphan_pid)
        killed_by = time.time()  # observed upper bound on the orphan's lifetime
        verify_all(env, ids)
        rows = attempts(env)
        aa, ab, ac = ([r for r in rows if r.task_id == tid] for tid in ids)
        assert len(aa) == 2 and len(ab) == len(ac) == 1
        assert aa[0].outcome == "interrupted" and aa[1].mode == "fresh"
        assert ac[0].claimed_at >= ab[0].finished_at
        assert_distinct_overlapping_attempts(rows)
        rec_path = Path(env["PILOT_WORKTREE_ROOT"]) / aa[1].worktree / "runs" / a / "receipt.json"
        rec = json.loads(rec_path.read_text())
        assert rec["attempt"] == 2 and rec["run_branch"] == f"run/{a}.a2"
        peak = peak_concurrency(timeline_rows(timeline), {orphan_pid: killed_by})
        assert peak <= 2
        print(
            f"Q3: third_waited={waiting[c]['status'] == 'admitted'}, accepted={len(ids)}, "
            f"recovered_attempt={rec['attempt']}, orphan_gone={not _alive(orphan_pid)}, "
            f"peak_fakes={peak}, recovery_run_s={recovery_s:.3f}"
        )
    finally:
        cleanup_background(env, parent)


def test_q3_max_attempts_then_failed(temp_repo):
    env = environment(FAKE_CODEX_MODE="hang", PILOT_TIMEOUT_S="2")
    (tid,) = submit_tasks(env, [34])
    first = _cli(env, "run", "--once")
    assert first.returncode == 1, _msg("attempt 1", first)
    assert tasks(env)[tid]["status"] == "interrupted"
    second = _cli(env, "run", "--once")
    assert second.returncode == 1, _msg("attempt 2", second)
    row = tasks(env)[tid]
    assert row["status"] == "failed" and row["attempts"] == 2
    assert row["reason"].startswith("attempt 2 of 2 interrupted:")
    third = _cli(env, "run", "--once")
    assert third.returncode == 0 and "no admitted tasks" in third.stdout
    assert len(attempts(env)) == 2 and tasks(env)[tid]["status"] == "failed"
    print(
        f"Q3 exhaustion: attempts={row['attempts']}, final_status={row['status']}, "
        "third_claimed=False"
    )


def read_session(path):
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "thread.started":
            return event.get("thread_id")
    return None


def resume_scenario(env, tmp_path, enabled):
    import signal

    from tests.test_codex_client import _alive

    timeline = tmp_path / "timeline.jsonl"
    env = {**env, "FAKE_CODEX_SLEEP_S": "4", "FAKE_CODEX_TIMELINE": str(timeline)}
    (tid,) = submit_tasks(env, [41])
    parent = background(env, workers=1)
    try:
        running = wait_for(lambda: tasks(env), lambda rows: rows[tid]["status"] == "running")
        path = Path(env["PILOT_STATE_DIR"]) / "runs" / tid / "events.jsonl"
        sid = wait_for(lambda: read_session(path), bool)
        first = attempts(env)[0]
        assert running[tid]["session_id"] is None  # must be salvaged from private events
        assert first.codex_pid is not None
        # Keep the first fake alive until recovery even on a slow host.
        os.killpg(first.codex_pid, signal.SIGSTOP)
        os.kill(running[tid]["pid"], signal.SIGKILL)
        parent_result(parent, 1)
        retry_env = {**env, "FAKE_CODEX_SLEEP_S": "0"}
        if enabled:
            retry_env["PILOT_RESUME_ENABLED"] = "1"
        retry = _cli(retry_env, "run", "--workers", "1")
        assert retry.returncode == 0, _msg("retry", retry)
        assert not _alive(first.codex_pid)
        latest = attempts(env)[-1]
        assert latest.attempt == 2 and latest.outcome == "completed"
        assert latest.mode == ("resume" if enabled else "fresh")
        rows = timeline_rows(timeline)
        starts = [r for r in rows if r["end"] is None]
        assert len(starts) == 2
        last = next(r for r in starts if r["pid"] != first.codex_pid)
        original = next(r for r in starts if r["pid"] == first.codex_pid)
        if enabled:
            assert last["sub"] == "resume" and last["session_arg"] == sid
            assert last["cwd"] == original["cwd"] and latest.worktree == first.worktree
        else:
            assert last["sub"] == "exec" and last["session_arg"] is None
            assert last["cwd"] != original["cwd"] and latest.worktree == f"{tid}.a2"
        verify_all(retry_env, [tid])
        rec_path = (
            Path(env["PILOT_WORKTREE_ROOT"]) / latest.worktree / "runs" / tid / "receipt.json"
        )
        rec = json.loads(rec_path.read_text())
        assert rec["attempt"] == 2
        assert rec["run_branch"] == (f"run/{tid}" if enabled else f"run/{tid}.a2")
        if enabled:
            assert rec["session_id"] == sid and tasks(retry_env)[tid]["session_id"] == sid
        print(
            f"resume: enabled={enabled}, mode={latest.mode}, attempt={rec['attempt']}, "
            f"accepted={tasks(retry_env)[tid]['status'] == 'accepted'}"
        )
    finally:
        cleanup_background(env, parent)


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals for crash/resume")
def test_resume_path_with_flag_on(temp_repo, tmp_path):
    resume_scenario(environment(), tmp_path, True)


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals for crash/resume")
def test_resume_flag_off_retries_fresh(temp_repo, tmp_path):
    resume_scenario(environment(), tmp_path, False)
