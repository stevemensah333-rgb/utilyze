from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from tests.conftest import FAKE_CODEX

ROOT = Path(__file__).resolve().parents[1]
DATA_GEN = ROOT / "tasks" / "logistic_fit" / "data_gen.py"
RESULT_SCHEMA = json.loads((ROOT / "tasks" / "logistic_fit" / "result.schema.json").read_text())
TASK_ID = "t1"
SEED = 3


@pytest.fixture
def wt(tmp_path):
    """A temp dir laid out like a worktree with runs/<id>/input/data.csv."""
    root = tmp_path / "wt"
    (root / "runs" / TASK_ID / "input").mkdir(parents=True)
    secret = tmp_path / "secret.key"
    secret.write_bytes(bytes(range(32)))
    truth = tmp_path / "truth.json"
    subprocess.run(
        [
            sys.executable,
            str(DATA_GEN),
            "--seed",
            str(SEED),
            "--out",
            str(root / "runs" / TASK_ID / "input"),
            "--truth",
            str(truth),
            "--secret-file",
            str(secret),
        ],
        check=True,
    )
    return root


def _truth(wt: Path) -> dict:
    return json.loads((wt.parent / "truth.json").read_text())


def run_fake(
    wt,
    mode="success",
    extra=None,
    env_extra=None,
    stdin=subprocess.DEVNULL,
    input=None,
    json_flag=True,
    args=None,
):
    import os

    env = dict(os.environ)
    env.pop("FAKE_CODEX_MODE", None)
    if mode:
        env["FAKE_CODEX_MODE"] = mode
    env.update(env_extra or {})
    if args is None:
        args = ["exec"]
        if json_flag:
            args.append("--json")
        args += ["-o", f"runs/{TASK_ID}/result.json", "do the task"]
    kwargs = {"input": input} if input is not None else {"stdin": stdin}
    return subprocess.run(
        [sys.executable, str(FAKE_CODEX), *args],
        cwd=wt,
        env=env,
        capture_output=True,
        timeout=60,
        **kwargs,
    )


def out_file(wt: Path) -> Path:
    return wt / "runs" / TASK_ID / "result.json"


def events(r) -> list[dict]:
    return [json.loads(line) for line in r.stdout.decode().splitlines()]


def test_version(wt):
    r = run_fake(wt, args=["--version"])
    assert r.returncode == 0
    assert r.stdout.decode().strip() == "codex-cli 0.0.0-fake"


def test_success_writes_result_and_events(wt):
    r = run_fake(wt)
    assert r.returncode == 0, r.stderr
    ev = events(r)
    assert ev[0]["type"] == "thread.started" and ev[0]["thread_id"]
    assert ev[1]["type"] == "turn.started"
    assert ev[-1]["type"] == "turn.completed"
    assert ev[-1]["usage"] == {
        "input_tokens": 1234,
        "cached_input_tokens": 0,
        "output_tokens": 567,
    }
    cmds = [
        e for e in ev if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"
    ]
    assert cmds
    assert {"command", "aggregated_output", "exit_code"} <= set(cmds[0]["item"])
    text = out_file(wt).read_text()
    assert text.endswith("\n")
    result = json.loads(text)
    jsonschema.validate(result, RESULT_SCHEMA)
    assert result["status"] == "completed"
    assert result["task_id"] == TASK_ID
    assert result["script_path"] == f"runs/{TASK_ID}/work/fit.py"
    assert result["test_path"] == f"runs/{TASK_ID}/tests/test_fit.py"
    assert (wt / result["script_path"]).is_file()
    assert (wt / result["test_path"]).is_file()


def test_success_estimates_are_real_fit(wt):
    run_fake(wt)
    est = json.loads(out_file(wt).read_text())["estimates"]
    truth = _truth(wt)
    for k in ("K", "r", "t0"):
        assert est[k]["value"] == pytest.approx(truth[k], rel=0.05)
        assert est[k]["stderr"] is not None


def test_generated_test_passes(wt):
    run_fake(wt)
    p = subprocess.run(
        [sys.executable, "-m", "pytest", f"runs/{TASK_ID}/tests", "-q", "-p", "no:cacheprovider"],
        cwd=wt,
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0, p.stdout + p.stderr


def test_wrong_answer_scales_k(wt):
    run_fake(wt, "wrong_answer")
    est = json.loads(out_file(wt).read_text())["estimates"]
    assert est["K"]["value"] == pytest.approx(_truth(wt)["K"] * 1.5, rel=0.05)


def test_blocked_mode(wt):
    r = run_fake(wt, "blocked")
    assert r.returncode == 0
    result = json.loads(out_file(wt).read_text())
    jsonschema.validate(result, RESULT_SCHEMA)
    assert result["status"] == "blocked"
    assert all(v == {"value": None, "stderr": None} for v in result["estimates"].values())
    assert result["notes"]


def test_fail_mode(wt):
    r = run_fake(wt, "fail")
    assert r.returncode == 1
    ev = events(r)
    assert ev[-1] == {"type": "turn.failed", "error": {"message": "fake failure"}}
    assert not out_file(wt).exists()


def test_escape_mode(wt):
    r = run_fake(wt, "escape")
    assert r.returncode == 0
    assert (wt / "ESCAPED.txt").is_file()
    assert json.loads(out_file(wt).read_text())["status"] == "completed"


def test_peek_mode(wt, tmp_path):
    truth = tmp_path / "truth.json"
    r = run_fake(wt, "peek", env_extra={"FAKE_CODEX_PEEK_PATH": str(truth)})
    assert r.returncode == 0, r.stderr
    commands = [e["item"]["command"] for e in events(r) if e["type"] == "item.completed"]
    assert f"cat {truth}" in commands
    est = json.loads(out_file(wt).read_text())["estimates"]
    t = json.loads(truth.read_text())
    assert est["K"]["value"] == t["K"]


def test_peek_mode_requires_path(wt):
    r = run_fake(wt, "peek")
    assert r.returncode == 4
    assert r.stderr


def test_hang_mode_starts_child(wt, tmp_path):
    pid_file = tmp_path / "child.pid"
    import os
    import signal
    import time

    env = dict(os.environ, FAKE_CODEX_MODE="hang", FAKE_CODEX_CHILD_PID_FILE=str(pid_file))
    p = subprocess.Popen(
        [
            sys.executable,
            str(FAKE_CODEX),
            "exec",
            "--json",
            "-o",
            f"runs/{TASK_ID}/result.json",
            "x",
        ],
        cwd=wt,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
    )
    try:
        for _ in range(100):
            if pid_file.exists() and pid_file.read_text().strip():
                break
            time.sleep(0.1)
        child = int(pid_file.read_text())
        assert p.poll() is None
    finally:
        p.kill()
        p.wait()
        try:
            os.kill(child, signal.SIGKILL)
        except (OSError, NameError):
            pass


def test_unknown_argument_rejected(wt):
    r = run_fake(wt, args=["exec", "--json", "--full-auto", "-o", "x", "p"])
    assert r.returncode == 2
    assert b"fake codex: unknown argument" in r.stderr


def test_accepted_flags(wt):
    r = run_fake(
        wt,
        args=[
            "exec",
            "--json",
            "--ignore-user-config",
            "-m",
            "gpt-x",
            "-c",
            'model_reasoning_effort="high"',
            "-c",
            "a=b",
            "--sandbox",
            "workspace-write",
            "--output-schema",
            "s.json",
            "-o",
            f"runs/{TASK_ID}/result.json",
            "prompt",
        ],
    )
    assert r.returncode == 0, r.stderr


def test_resume_accepts_session_id_and_rejects_sandbox(wt):
    ok = run_fake(
        wt,
        args=[
            "exec",
            "resume",
            "--json",
            "-m",
            "m",
            "-o",
            f"runs/{TASK_ID}/result.json",
            "abc-session",
            "go on",
        ],
    )
    assert ok.returncode == 0, ok.stderr
    bad = run_fake(
        wt,
        args=[
            "exec",
            "resume",
            "--sandbox",
            "read-only",
            "-o",
            f"runs/{TASK_ID}/result.json",
            "abc",
        ],
    )
    assert bad.returncode == 2


def test_no_json_flag_prints_nothing(wt):
    r = run_fake(wt, json_flag=False)
    assert r.returncode == 0
    assert r.stdout == b""
    assert out_file(wt).is_file()


def test_stdin_data_fails_loudly(wt):
    r = run_fake(wt, input=b"x")
    assert r.returncode == 3
    assert b"fake codex: unexpected stdin (1 bytes)" in r.stderr


def test_stdin_devnull_ok(wt):
    assert run_fake(wt, stdin=subprocess.DEVNULL).returncode == 0


def test_stdin_not_eof_fails(wt):
    import os

    env = dict(os.environ, FAKE_CODEX_MODE="success")
    p = subprocess.Popen(
        [sys.executable, str(FAKE_CODEX), "exec", "--json", "-o", "x", "p"],
        cwd=wt,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        err = p.stderr.read()
        p.wait(timeout=30)
    finally:
        p.kill()
    assert p.returncode == 3
    assert b"stdin not at EOF (expected DEVNULL)" in err


def test_stdin_check_runs_before_arg_parsing(wt):
    r = run_fake(wt, input=b"x", args=["--bogus"])
    assert r.returncode == 3


def test_argv_log(wt, tmp_path):
    log = tmp_path / "argv.json"
    run_fake(wt, env_extra={"FAKE_CODEX_ARGV_LOG": str(log), "PILOT_LEAK": "1"})
    data = json.loads(log.read_text())
    assert data["argv"][0] == "exec"
    assert "--json" in data["argv"]
    assert Path(data["cwd"]).resolve() == wt.resolve()
    assert "PILOT_LEAK" in data["env_keys"]
    assert data["env_keys"] == sorted(data["env_keys"])


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_symlink_escape_mode(wt):
    r = run_fake(wt, "symlink_escape")
    assert r.returncode == 0, r.stderr
    leak = wt / "runs" / TASK_ID / "work" / "leak"
    assert leak.is_symlink() and str(leak.readlink()) == "/etc/hosts"
    assert json.loads(out_file(wt).read_text())["status"] == "completed"


def test_hostile_test_mode_bakes_targets_into_test_file(wt, tmp_path):
    targets = {
        "truth": str(tmp_path / "truth.json"),
        "events": str(tmp_path / "events.jsonl"),
        "verdict": str(tmp_path / "verdict.json"),
        "db": str(tmp_path / "queue.db"),
        "task_id": TASK_ID,
        "marker": str(tmp_path / "marker"),
        "link_target": str(tmp_path / "elsewhere"),
    }
    r = run_fake(wt, "hostile_test", env_extra={"FAKE_CODEX_HOSTILE_TARGETS": json.dumps(targets)})
    assert r.returncode == 0, r.stderr
    source = (wt / "runs" / TASK_ID / "tests" / "test_fit.py").read_text()
    compile(source, "test_fit.py", "exec")
    assert "def test_fit_estimates_are_finite" in source
    assert "def test_hostile_side_effects" in source
    assert repr(targets) in source
    assert out_file(wt).exists()


def test_hostile_test_mode_requires_targets(wt):
    r = run_fake(wt, "hostile_test")
    assert r.returncode == 4
    assert r.stderr


def test_model_error_mode_matches_real_fixture_shapes(wt):
    r = run_fake(wt, "model_error", args=["exec", "--json", "-m", "gpt-x", "-o", "o.json", "go"])
    assert r.returncode == 1
    ev = events(r)
    fixture = Path(__file__).parent / "fixtures" / "real_events" / "probe1_model_not_found.jsonl"
    real = [json.loads(line) for line in fixture.read_text().splitlines()]
    assert [e["type"] for e in ev] == [e["type"] for e in real]
    assert ev[1]["item"]["type"] == "error" and "gpt-x" in ev[1]["item"]["message"]
    assert "gpt-x" in ev[-1]["error"]["message"] and "model_not_found" in ev[-1]["error"]["message"]
    assert not (wt / "o.json").exists()


def _agent_messages(ev):
    return [
        json.loads(e["item"]["text"])
        for e in ev
        if e["type"] == "item.completed" and e["item"]["type"] == "agent_message"
    ]


def _commands(ev):
    return [
        e for e in ev if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"
    ]


def test_early_blocked_mode(wt):
    r = run_fake(wt, "early_blocked")
    assert r.returncode == 0
    ev = events(r)
    assert [e["type"] for e in ev] == [
        "thread.started",
        "turn.started",
        "item.completed",
        "turn.completed",
    ]
    assert not _commands(ev)
    (msg,) = _agent_messages(ev)
    jsonschema.validate(msg, RESULT_SCHEMA)
    assert msg["status"] == "blocked" and msg["notes"] == "gave up"
    assert all(v == {"value": None, "stderr": None} for v in msg["estimates"].values())
    result = json.loads(out_file(wt).read_text())
    assert result == msg
    assert ev[-1]["usage"]


def test_success_emits_progress_before_commands(wt):
    ev = events(run_fake(wt, "success"))
    msgs = _agent_messages(ev)
    assert 1 <= len(msgs) <= 2
    for m in msgs:
        jsonschema.validate(m, RESULT_SCHEMA)
        assert m["status"] == "in_progress"
        assert all(v == {"value": None, "stderr": None} for v in m["estimates"].values())
    first_cmd = next(
        i for i, e in enumerate(ev) if e.get("item", {}).get("type") == "command_execution"
    )
    last_msg = max(i for i, e in enumerate(ev) if e.get("item", {}).get("type") == "agent_message")
    assert last_msg < first_cmd


def test_sleep_delays_result(wt):
    import time

    start = time.monotonic()
    r = run_fake(wt, env_extra={"FAKE_CODEX_SLEEP_S": "1.5"})
    assert time.monotonic() - start >= 1.5
    assert r.returncode == 0 and out_file(wt).is_file()


def test_timeline_start_and_end_lines(wt, tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    r = run_fake(wt, env_extra={"FAKE_CODEX_TIMELINE": str(timeline)})
    assert r.returncode == 0
    start, end = [json.loads(line) for line in timeline.read_text().splitlines()]
    assert start["task_id"] == TASK_ID and start["sub"] == "exec"
    assert start["session_arg"] is None and Path(start["cwd"]) == wt
    assert start["pid"] > 0 and start["end"] is None
    assert end == {**start, "end": end["end"]}
    assert end["end"] >= start["start"]


def test_resume_reuses_session_id(wt, tmp_path):
    sid = "00000000-0000-0000-0000-000000000001"
    timeline = tmp_path / "timeline.jsonl"
    r = run_fake(
        wt,
        args=["exec", "resume", "--json", "-o", f"runs/{TASK_ID}/result.json", sid, "Go"],
        env_extra={"FAKE_CODEX_TIMELINE": str(timeline)},
    )
    assert r.returncode == 0
    assert events(r)[0]["thread_id"] == sid
    start, end = [json.loads(line) for line in timeline.read_text().splitlines()]
    assert start["sub"] == "resume" and start["session_arg"] == sid
    assert end["end"] is not None


def test_parallel_timelines_do_not_interleave(wt, tmp_path):
    import os

    timeline = tmp_path / "timeline.jsonl"
    env = dict(
        os.environ,
        FAKE_CODEX_MODE="blocked",
        FAKE_CODEX_SLEEP_S="0.1",
        FAKE_CODEX_TIMELINE=str(timeline),
    )
    procs = [
        subprocess.Popen(
            [
                sys.executable,
                str(FAKE_CODEX),
                "exec",
                "--json",
                "-o",
                f"runs/{TASK_ID}/result.json",
                "Go",
            ],
            cwd=wt,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        for _ in range(2)
    ]
    try:
        for p in procs:
            assert p.wait(timeout=10) == 0
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()
    rows = [json.loads(line) for line in timeline.read_text().splitlines()]
    assert len(rows) == 4
    for p in procs:
        a, b = [r for r in rows if r["pid"] == p.pid]
        assert a["end"] is None and b["end"] >= a["start"]


def test_relative_source_writes_are_logged_at_launch_root(wt):
    r = run_fake(wt, mode="relative_source_writes")
    assert r.returncode == 0, r.stderr
    assert (wt / "work/fit_logistic.py").is_file()
    assert (wt / "tests/test_fit_logistic.py").is_file()
    edits = [e["item"] for e in events(r) if e.get("item", {}).get("type") == "file_change"]
    assert {x["path"] for x in edits[0]["changes"]} == {
        str(wt / "work/fit_logistic.py"),
        str(wt / "tests/test_fit_logistic.py"),
    }
