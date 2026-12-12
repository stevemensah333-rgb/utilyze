from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pilot.codex_client import (
    CodexError,
    EventSummary,
    RunOutcome,
    _common_options,
    build_exec_args,
    child_env,
    codex_version,
    parse_events,
    redact_prompt,
    run_codex,
)
from pilot.config import CODE_ROOT, load_settings
from tests.conftest import FAKE_CODEX

REPO = CODE_ROOT
DATA_GEN = CODE_ROOT / "tasks" / "logistic_fit" / "data_gen.py"
TASK_ID = "t1"


def _settings(**overrides: str):
    env = dict(os.environ)
    env["PILOT_REPO_ROOT"] = str(REPO)  # no git subprocess, so no_spawn tests can build settings
    env.update(overrides)
    return load_settings(env, cwd=REPO)


@pytest.fixture
def no_spawn(monkeypatch):
    """Make spawning impossible, so a tripwire regression fails loudly instead of running codex."""

    def refuse(*args, **kwargs):
        raise AssertionError(f"would spawn: {args[0] if args else kwargs.get('args')}")

    monkeypatch.setattr("pilot.codex_client.subprocess.Popen", refuse)
    monkeypatch.setattr("pilot.codex_client.subprocess.run", refuse)


@pytest.fixture
def tmp_worktree(tmp_path):
    root = tmp_path / "wt"
    (root / "runs" / TASK_ID / "input").mkdir(parents=True)
    secret = tmp_path / "secret.key"
    secret.write_bytes(bytes(range(32)))
    subprocess.run(
        [
            sys.executable,
            str(DATA_GEN),
            "--seed",
            "3",
            "--out",
            str(root / "runs" / TASK_ID / "input"),
            "--truth",
            str(tmp_path / "truth.json"),
            "--secret-file",
            str(secret),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    return root


def _fake_args(s) -> list[str]:
    return build_exec_args(
        s,
        schema_path=str(CODE_ROOT / "tasks/logistic_fit/result.schema.json"),
        output_path=f"runs/{TASK_ID}/result.json",
        prompt="Do it",
    )


def _run(wt: Path, mode: str, timeout_s: float, extra_env: dict[str, str] | None = None):
    env = child_env(os.environ)
    env["FAKE_CODEX_MODE"] = mode
    env.update(extra_env or {})
    run_dir = wt / "runs" / TASK_ID
    return run_codex(
        _fake_args(_settings()),
        cwd=wt,
        stdout_path=run_dir / "events.jsonl",
        stderr_path=run_dir / "stderr.log",
        timeout_s=timeout_s,
        env=env,
    )


# --- argument building ---------------------------------------------------------------


def test_exec_args_contain_each_setting_exactly_once():
    s = _settings(PILOT_CODEX_CMD='["codex"]')
    a = build_exec_args(
        s,
        schema_path="tasks/logistic_fit/result.schema.json",
        output_path="runs/x/result.json",
        prompt="Do it",
    )
    assert a[:2] == ["codex", "exec"] and a[-1] == "Do it"
    for flag, value in [
        ("-m", "gpt-5.6-luna"),
        ("-c", 'model_reasoning_effort="medium"'),
        ("--sandbox", "workspace-write"),
        ("--output-schema", "tasks/logistic_fit/result.schema.json"),
        ("-o", "runs/x/result.json"),
    ]:
        assert a.count(flag) == 1 and a[a.index(flag) + 1] == value
    assert a.count("--json") == 1 and a.count("--ignore-user-config") == 1
    for banned in [
        "--ignore-rules",
        "--ephemeral",
        "--full-auto",
        "-C",
        "--cd",
        "--skip-git-repo-check",
    ]:
        assert banned not in a
    assert not any(x.startswith("--dangerously") for x in a)
    assert str(s.state_dir) not in " ".join(a)


def test_exec_args_exact_order():
    s = _settings(PILOT_CODEX_CMD='["codex"]')
    a = build_exec_args(s, schema_path="S", output_path="O", prompt="P")
    assert a == [
        "codex",
        "exec",
        "--json",
        "--ignore-user-config",
        "-m",
        "gpt-5.6-luna",
        "-c",
        'model_reasoning_effort="medium"',
        "--sandbox",
        "workspace-write",
        "--output-schema",
        "S",
        "-o",
        "O",
        "P",
    ]


def test_model_unset_omits_m():
    s = _settings(PILOT_CODEX_CMD='["codex"]', PILOT_MODEL="")
    a = build_exec_args(s, schema_path="S", output_path="O", prompt="P")
    assert "-m" not in a and "--model" not in a
    assert "-c" in a


def test_effort_unset_omits_c():
    s = _settings(PILOT_REASONING_EFFORT="")
    assert _common_options(s) == ["--json", "--ignore-user-config", "-m", "gpt-5.6-luna"]


def test_flags_exist_in_captured_help():
    help_text = (CODE_ROOT / "docs/reference/codex-help.txt").read_text()
    for flag in [
        "--json",
        "--ignore-user-config",
        "--sandbox",
        "--output-schema",
        "--output-last-message",
        "--model",
        "--config",
    ]:
        assert flag in help_text


@pytest.mark.parametrize("prompt", ["", "-", "--do-it", "-x"])
def test_prompt_starting_with_dash_rejected(prompt):
    with pytest.raises(ValueError):
        build_exec_args(_settings(), schema_path="S", output_path="O", prompt=prompt)


def test_redact_prompt():
    args = ["codex", "exec", "-o", "O", "secret prompt"]
    red = redact_prompt(args, "secret prompt")
    digest = hashlib.sha256(b"secret prompt").hexdigest()
    assert red == ["codex", "exec", "-o", "O", f"sha256:{digest}"]
    assert args[-1] == "secret prompt"  # input not mutated


def test_child_env_drops_pilot_vars():
    assert child_env({"PILOT_STATE_DIR": "x", "HOME": "h"}) == {"HOME": "h"}


def test_child_env_drops_orchestrator_venv():
    """M8: the worker must not inherit the orchestrator's virtualenv."""
    venv = Path(os.sep, "o", "venv")
    vbin = str(venv / ("Scripts" if os.name == "nt" else "bin"))
    other = str(Path(os.sep, "usr", "bin"))
    env = {
        "VIRTUAL_ENV": str(venv),
        "PYTHONHOME": "x",
        "PATH": os.pathsep.join([vbin, other, vbin + os.sep]),
        "HOME": "h",
    }
    out = child_env(env, prefix=str(venv), base_prefix=str(Path(os.sep, "base")))
    assert out == {"PATH": other, "HOME": "h"}
    # Not in a venv: PATH is kept as is; VIRTUAL_ENV and PYTHONHOME still go.
    same = child_env(env, prefix=str(venv), base_prefix=str(venv))
    assert same == {"PATH": env["PATH"], "HOME": "h"}


# --- running -------------------------------------------------------------------------


def test_run_codex_success_with_fake(tmp_worktree, tmp_path):
    log = tmp_path / "argv.json"
    out = _run(tmp_worktree, "success", 60, {"FAKE_CODEX_ARGV_LOG": str(log)})
    assert isinstance(out, RunOutcome)
    assert out.exit_code == 0 and out.timed_out is False
    assert out.duration_s >= 0 and out.started_at.endswith("Z") and out.finished_at.endswith("Z")
    run_dir = tmp_worktree / "runs" / TASK_ID
    assert (run_dir / "events.jsonl").stat().st_size > 0
    assert (run_dir / "result.json").exists()
    logged = json.loads(log.read_text())
    assert Path(logged["cwd"]).resolve() == tmp_worktree.resolve()
    assert not any(k.startswith("PILOT_") for k in logged["env_keys"])
    summary = parse_events(run_dir / "events.jsonl")
    assert (summary.input_tokens, summary.output_tokens) == (1234, 567)


def test_run_codex_failure_exit_code(tmp_worktree):
    out = _run(tmp_worktree, "fail", 60)
    assert out.exit_code == 1 and out.timed_out is False


def test_run_codex_timeout(tmp_worktree):
    out = _run(tmp_worktree, "hang", 2)
    assert out.timed_out is True and out.exit_code is None
    assert 2 <= out.duration_s < 30


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still answers kill(0); ask ps for its state.
    st = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    ).stdout.strip()
    return bool(st) and not st.startswith("Z")


@pytest.mark.skipif(os.name == "nt", reason="pid probe is POSIX")
def test_timeout_kills_process_tree(tmp_worktree, tmp_path):
    pid_file = tmp_path / "child.pid"
    out = _run(tmp_worktree, "hang", 2, {"FAKE_CODEX_CHILD_PID_FILE": str(pid_file)})
    assert out.timed_out
    child = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    while _alive(child) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _alive(child)


@pytest.mark.skipif(os.name == "nt", reason="process groups are POSIX")
def test_normal_exit_kills_leftover_children(tmp_worktree, tmp_path):
    """M1: nothing Codex forked may keep writing into the worktree after it exits."""
    marker = tmp_path / "late.txt"
    out = _run(tmp_worktree, "success", 60, {"FAKE_CODEX_LINGER_MARKER": str(marker)})
    assert out.exit_code == 0 and not out.timed_out
    time.sleep(3)
    assert not marker.exists()


def test_run_codex_missing_binary(tmp_path):
    with pytest.raises(CodexError, match="codex not found"):
        run_codex(
            ["definitely-not-a-real-binary-xyz", "exec"],
            cwd=tmp_path,
            stdout_path=tmp_path / "o",
            stderr_path=tmp_path / "e",
            timeout_s=5,
            env={},
        )


# --- events --------------------------------------------------------------------------


def test_parse_events_fake_output(tmp_path):
    p = tmp_path / "events.jsonl"
    sid = "0199a213-81c0-7800-8aa1-bbab2a035a53"
    lines = [
        {"type": "thread.started", "thread_id": sid},
        {"type": "turn.started"},
        {
            "type": "item.completed",
            "item": {"type": "command_execution", "command": ["bash", "-lc", "ls"]},
        },
        {"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 2}},
        {
            "type": "turn.completed",
            "usage": {"input_tokens": 1234, "cached_input_tokens": 0, "output_tokens": 567},
        },
    ]
    p.write_text("".join(json.dumps(x) + "\n" for x in lines))
    s = parse_events(p)
    assert s.session_id == sid
    assert (s.input_tokens, s.output_tokens) == (1234, 567)
    assert s.usage_raw == {"input_tokens": 1234, "cached_input_tokens": 0, "output_tokens": 567}
    assert (s.events, s.bad_lines) == (5, 0)


def test_parse_events_session_id_fallbacks(tmp_path):
    p = tmp_path / "e.jsonl"
    p.write_text(json.dumps({"type": "thread.started", "session_id": "s1"}) + "\n")
    assert parse_events(p).session_id == "s1"
    p.write_text(json.dumps({"type": "thread.started", "id": "i1"}) + "\n")
    assert parse_events(p).session_id == "i1"


def test_parse_events_tolerates_garbage(tmp_path):
    p = tmp_path / "e.jsonl"
    p.write_text(
        'not json\n{"type": "thread.started", "thread_id": "abc"}\n'
        '{"type": "turn.completed"}\n{"type": "turn.comp'
    )
    s = parse_events(p)
    assert (s.session_id, s.input_tokens, s.bad_lines) == ("abc", None, 2)


def test_parse_events_non_object_and_bad_usage(tmp_path):
    p = tmp_path / "e.jsonl"
    p.write_text(
        '[1, 2]\n"str"\n\n'
        '{"type": "turn.completed", "usage": {"input_tokens": "x", "output_tokens": true}}\n'
    )
    s = parse_events(p)
    assert s.bad_lines == 2 and s.events == 1
    assert (s.input_tokens, s.output_tokens) == (None, None)
    assert s.usage_raw == {"input_tokens": "x", "output_tokens": True}


def test_parse_events_missing_file(tmp_path):
    assert parse_events(tmp_path / "nope.jsonl") == EventSummary(None, None, None, None, 0, 0)


# --- tripwire and version ------------------------------------------------------------


@pytest.mark.usefixtures("no_spawn")
def test_tripwire_blocks_real_codex(tmp_path):
    marker = tmp_path / "spawned"
    with pytest.raises(CodexError, match="real codex called under pytest"):
        run_codex(
            ["codex", "exec", "x"],
            cwd=tmp_path,
            stdout_path=marker,
            stderr_path=tmp_path / "err",
            timeout_s=5,
            env={},
        )
    assert not marker.exists()  # raised before opening files or spawning


@pytest.mark.usefixtures("no_spawn")
def test_tripwire_blocks_real_codex_version():
    for cmd in ('["codex"]', '["/usr/local/bin/codex"]', '["C:/x/Codex.cmd"]'):
        with pytest.raises(CodexError, match="real codex called under pytest"):
            codex_version(_settings(PILOT_CODEX_CMD=cmd))


def test_codex_version_fake():
    assert codex_version(_settings()) == "codex-cli 0.0.0-fake"


def test_codex_version_failure_returns_none():
    assert codex_version(_settings(PILOT_CODEX_CMD='["no-such-binary-xyz"]')) is None
    bad = json.dumps([sys.executable, "-c", "import sys; sys.exit(4)"])
    assert codex_version(_settings(PILOT_CODEX_CMD=bad)) is None


# --- fix round 1 ---------------------------------------------------------------------


@pytest.mark.skipif(os.name == "nt", reason="pid probe is POSIX")
def test_keyboard_interrupt_kills_process_tree(tmp_worktree, tmp_path, monkeypatch):
    pid_file = tmp_path / "child.pid"

    def interrupt(pid):
        deadline = time.monotonic() + 5
        while not pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        raise KeyboardInterrupt

    d = tmp_worktree / "runs" / TASK_ID
    with pytest.raises(KeyboardInterrupt):
        run_codex(
            _fake_args(_settings()),
            cwd=tmp_worktree,
            stdout_path=d / "events.jsonl",
            stderr_path=d / "stderr.log",
            timeout_s=10,
            env=dict(
                child_env(os.environ),
                FAKE_CODEX_MODE="hang",
                FAKE_CODEX_CHILD_PID_FILE=str(pid_file),
            ),
            on_start=interrupt,
        )
    assert not _alive(int(pid_file.read_text()))


def test_popen_oserror_becomes_codex_error(tmp_path):
    with pytest.raises(CodexError, match="codex failed to start"):
        run_codex(
            [sys.executable, "-c", "pass"],
            cwd=tmp_path / "missing-dir",
            stdout_path=tmp_path / "o",
            stderr_path=tmp_path / "e",
            timeout_s=5,
            env={},
        )


@pytest.mark.usefixtures("no_spawn")
@pytest.mark.parametrize(
    "args",
    [
        ["/usr/bin/env", "codex", "exec", "prompt"],
        ["/usr/bin/env", "codex.cmd", "exec", "prompt"],
    ],
)
def test_tripwire_catches_wrapped_codex(tmp_path, args):
    with pytest.raises(CodexError, match="real codex called under pytest"):
        run_codex(
            args,
            cwd=tmp_path,
            stdout_path=tmp_path / "o",
            stderr_path=tmp_path / "e",
            timeout_s=5,
            env={},
        )
    assert not (tmp_path / "o").exists()


def test_tripwire_ignores_prompt_and_fake(tmp_path):
    # The prompt (last element) may mention codex; the fake's stem is fake_codex.
    out = run_codex(
        [sys.executable, str(FAKE_CODEX), "--version", "codex"],
        cwd=tmp_path,
        stdout_path=tmp_path / "o",
        stderr_path=tmp_path / "e",
        timeout_s=30,
        env=child_env(os.environ),
    )
    assert out.timed_out is False


def test_tripwire_resolved_name(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("symlink creation needs privileges on Windows")
    link_dir = tmp_path / "bin"
    link_dir.mkdir()
    target = tmp_path / "codex-real"
    target.write_text("#!/bin/sh\nexit 0\n")
    target.chmod(0o755)
    (link_dir / "innocent").symlink_to(target)
    monkeypatch.setenv("PATH", str(link_dir) + os.pathsep + os.environ["PATH"])
    with pytest.raises(CodexError, match="real codex called under pytest"):
        codex_version(_settings(PILOT_CODEX_CMD='["innocent"]'))


def test_codex_version_uses_child_env(tmp_path):
    log = tmp_path / "env.json"
    script = (
        "import json, os, sys; "
        f"open({str(log)!r}, 'w').write(json.dumps(sorted(os.environ))); "
        "print('v1')"
    )
    s = _settings(PILOT_CODEX_CMD=json.dumps([sys.executable, "-c", script]))
    assert codex_version(s) == "v1"
    assert not any(k.startswith("PILOT_") for k in json.loads(log.read_text()))


def test_interrupt_keeps_original_cause_when_cleanup_unconfirmed(tmp_path, monkeypatch):
    import pilot.supervision as supervision

    real_stop = supervision.request_stop

    def failing_stop(control):
        real_stop(control)  # no child is leaked by the simulated lost confirmation
        raise supervision.OwnershipError("access denied confirming cleanup")

    def interrupt(pid):
        raise KeyboardInterrupt

    monkeypatch.setattr(supervision, "request_stop", failing_stop)
    with pytest.raises(supervision.CleanupPendingError, match="access denied") as info:
        run_codex(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            cwd=tmp_path,
            stdout_path=tmp_path / "o",
            stderr_path=tmp_path / "e",
            timeout_s=10,
            env=child_env(os.environ),
            on_start=interrupt,
        )
    assert isinstance(info.value.__cause__, KeyboardInterrupt)


posix_only = pytest.mark.skipif(os.name == "nt", reason="POSIX-only file types")


@posix_only
def test_parse_events_fifo_returns_fast_and_tampered(tmp_path):
    p = tmp_path / "events.jsonl"
    os.mkfifo(p)
    t0 = time.monotonic()
    s = parse_events(p)
    assert time.monotonic() - t0 < 2.0
    assert s == EventSummary(None, None, None, None, 0, 0, tampered=True)


@posix_only
def test_parse_events_symlink_is_tampered(tmp_path):
    real = tmp_path / "real.jsonl"
    real.write_text(json.dumps({"type": "thread.started", "thread_id": "abc"}) + "\n")
    link = tmp_path / "events.jsonl"
    link.symlink_to(real)
    s = parse_events(link)
    assert s == EventSummary(None, None, None, None, 0, 0, tampered=True)


def test_parse_events_directory_is_tampered(tmp_path):
    p = tmp_path / "events.jsonl"
    p.mkdir()
    assert parse_events(p).tampered is True


def test_parse_events_normal_file_not_tampered(tmp_path):
    p = tmp_path / "events.jsonl"
    p.write_text(json.dumps({"type": "thread.started", "thread_id": "abc"}) + "\n")
    s = parse_events(p)
    assert (s.session_id, s.events, s.bad_lines, s.tampered) == ("abc", 1, 0, False)


def test_parse_events_over_cap_is_tampered(tmp_path, monkeypatch):
    import pilot.codex_client as cc

    line = json.dumps({"type": "turn.started"}) + "\n"
    p = tmp_path / "events.jsonl"
    p.write_text(json.dumps({"type": "thread.started", "thread_id": "abc"}) + "\n" + line * 100)
    monkeypatch.setattr(cc, "MAX_EVENTS_BYTES", len(line) * 10)
    s = parse_events(p)
    assert s.tampered is True and s.session_id == "abc"
    assert s.events <= 10 and s.bad_lines == 1


# --- error message -------------------------------------------------------------------

PROBE1 = Path(__file__).parent / "fixtures" / "real_events" / "probe1_model_not_found.jsonl"
PROBE1_MESSAGE = (
    "The 'gpt-6.1-sol' model is not supported when using Codex with a ChatGPT account."
    " (code model_not_found)"
)


def test_parse_events_real_probe1_fixture():
    s = parse_events(PROBE1)
    assert s.session_id == "00000000-0000-7000-8000-000000000001"
    assert (s.input_tokens, s.output_tokens, s.usage_raw) == (None, None, None)
    assert s.error_message == PROBE1_MESSAGE
    assert (s.events, s.bad_lines) == (5, 0)


def test_parse_events_error_fallbacks(tmp_path):
    p = tmp_path / "e.jsonl"

    def write(*events: dict) -> None:
        p.write_text("".join(json.dumps(e) + "\n" for e in events))

    write({"type": "turn.started"})
    assert parse_events(p).error_message is None
    # only a top-level error; a JSON message without a code gets no suffix
    inner = json.dumps({"error": {"message": "bad thing"}})
    write({"type": "error", "message": inner})
    assert parse_events(p).error_message == "bad thing"
    # only an item error
    write({"type": "item.completed", "item": {"type": "error", "message": "item boom"}})
    assert parse_events(p).error_message == "item boom"
    # non-JSON message passes through
    write({"type": "error", "message": "plain text, not json"})
    assert parse_events(p).error_message == "plain text, not json"
    # turn.failed wins over error, which wins over item errors
    write(
        {"type": "item.completed", "item": {"type": "error", "message": "item"}},
        {"type": "error", "message": "top"},
        {"type": "turn.failed", "error": {"message": "failed"}},
    )
    assert parse_events(p).error_message == "failed"
    # odd shapes never raise; long messages are capped
    write({"type": "turn.failed", "error": "str"}, {"type": "error", "message": 5})
    assert parse_events(p).error_message is None
    write({"type": "error", "message": "x" * 900})
    assert len(parse_events(p).error_message) == 500


UUID = "00000000-0000-0000-0000-000000000001"


def test_resume_args_exact():
    from pilot.codex_client import build_resume_args

    s = _settings(PILOT_CODEX_CMD='["codex"]')
    a = build_resume_args(
        s, session_id=UUID, schema_path="s.json", output_path="o.json", prompt="Continue"
    )
    assert a == [
        "codex",
        "exec",
        "resume",
        "--json",
        "--ignore-user-config",
        "-m",
        "gpt-5.6-luna",
        "-c",
        'model_reasoning_effort="medium"',
        "--output-schema",
        "s.json",
        "-o",
        "o.json",
        UUID,
        "Continue",
    ]
    assert "--sandbox" not in a and "--last" not in a


def test_resume_flags_in_captured_help():
    from pilot.codex_client import build_resume_args

    a = build_resume_args(
        _settings(), session_id=UUID, schema_path="s", output_path="o", prompt="Go"
    )
    help_text = (CODE_ROOT / "docs/reference/codex-help.txt").read_text()
    section = help_text.split("$ codex exec resume --help")[1].split("$ codex login --help")[0]
    for flag in a[len(_settings().codex_cmd) + 2 :]:
        if flag.startswith("-"):
            assert flag in section


@pytest.mark.parametrize("sid", ["--last", "abc", "", UUID + " x"])
def test_resume_rejects_bad_session_id(sid):
    from pilot.codex_client import build_resume_args

    with pytest.raises(ValueError, match="session"):
        build_resume_args(
            _settings(), session_id=sid, schema_path="s", output_path="o", prompt="Go"
        )


@pytest.mark.parametrize("prompt", ["", "-bad"])
def test_resume_rejects_bad_prompt(prompt):
    from pilot.codex_client import build_resume_args

    with pytest.raises(ValueError, match="prompt"):
        build_resume_args(
            _settings(), session_id=UUID, schema_path="s", output_path="o", prompt=prompt
        )


def test_run_codex_on_start_receives_pid(tmp_worktree):
    from pilot.procs import pid_alive

    seen = []

    def started(pid):
        seen.append(pid)
        assert pid_alive(pid)

    d = tmp_worktree / "runs" / TASK_ID
    out = run_codex(
        _fake_args(_settings()),
        cwd=tmp_worktree,
        stdout_path=d / "events.jsonl",
        stderr_path=d / "stderr.log",
        timeout_s=10,
        env=child_env(os.environ),
        on_start=started,
    )
    assert out.exit_code == 0 and len(seen) == 1


def test_run_codex_callback_failure_kills_process(tmp_worktree):
    from pilot.procs import pid_alive

    seen = []

    def started(pid):
        seen.append(pid)
        raise RuntimeError("cannot record pid")

    d = tmp_worktree / "runs" / TASK_ID
    with pytest.raises(RuntimeError, match="cannot record pid"):
        run_codex(
            _fake_args(_settings()),
            cwd=tmp_worktree,
            stdout_path=d / "events.jsonl",
            stderr_path=d / "stderr.log",
            timeout_s=10,
            env=child_env(os.environ),
            on_start=started,
        )
    assert len(seen) == 1 and not pid_alive(seen[0])


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_kill_orphan_kills_group(tmp_worktree, tmp_path):
    import concurrent.futures
    import threading

    from pilot.codex_client import kill_orphan

    started = threading.Event()
    seen, controls = [], []
    pid_file = tmp_path / "child.pid"
    d = tmp_worktree / "runs" / TASK_ID

    def on_start(pid):
        seen.append(pid)
        started.set()

    env = dict(
        child_env(os.environ), FAKE_CODEX_MODE="hang", FAKE_CODEX_CHILD_PID_FILE=str(pid_file)
    )
    with concurrent.futures.ThreadPoolExecutor() as pool:
        f = pool.submit(
            run_codex,
            _fake_args(_settings()),
            cwd=tmp_worktree,
            stdout_path=d / "events.jsonl",
            stderr_path=d / "stderr.log",
            timeout_s=10,
            env=env,
            on_start=on_start,
            on_owned=controls.append,
        )
        assert started.wait(5)
        deadline = time.monotonic() + 5
        try:
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            child = int(pid_file.read_text())
        finally:
            kill_orphan(controls[0])
        assert f.result(timeout=5).exit_code != 0
    deadline = time.monotonic() + 5
    while _alive(child) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not _alive(child)


def test_numeric_orphan_pid_is_refused(tmp_path, monkeypatch):
    import pilot.codex_client as cc

    signals = []
    monkeypatch.setattr(cc.os, "killpg", lambda *args: signals.append(args))
    with pytest.raises(cc.CodexError, match="ownership"):
        cc.kill_orphan(22222)
    assert signals == []


def test_run_codex_persists_control_before_execution(tmp_worktree):
    from pilot.supervision import read_completion

    owned, starts, stopped = [], [], []
    d = tmp_worktree / "runs" / TASK_ID

    def bind(control):
        assert not (d / "events.jsonl").exists()
        owned.append(control)

    result = run_codex(
        _fake_args(_settings()),
        cwd=tmp_worktree,
        stdout_path=d / "events.jsonl",
        stderr_path=d / "stderr.log",
        timeout_s=10,
        env=child_env(os.environ),
        on_owned=bind,
        on_start=starts.append,
        on_stopped=lambda: stopped.append(True),
    )
    assert result.exit_code == 0
    assert len(owned) == len(starts) == len(stopped) == 1
    assert read_completion(owned[0]).stopped
