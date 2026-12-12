"""M2 qualification scenarios through CLI subprocesses. Always fake Codex."""

from __future__ import annotations

import json
import os
import time
from contextlib import closing
from pathlib import Path

from pilot import queue
from tests.test_e2e import _cli, _msg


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
