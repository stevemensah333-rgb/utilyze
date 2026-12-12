from __future__ import annotations

import subprocess
import tomllib
import types

import pytest

from pilot.config import CODE_ROOT, load_settings
from pilot.worker_env import _run, build_setup_commands, setup_worker_env, smoke_command

UV = "/fake/uv"
# Only this test may reach subprocess.run, and it runs a path that does not exist.
ALLOW_SPAWN = {"test_run_helper_maps_missing_binary_to_127"}


@pytest.fixture(autouse=True)
def no_spawn(request, monkeypatch):
    """No test here may run uv, pip or a real interpreter (setup-worker-env uses the network)."""
    if request.node.name in ALLOW_SPAWN:
        return

    def refuse(*args, **kwargs):
        raise AssertionError("would spawn")

    # Swap the module's reference, not subprocess.run itself: fixtures such as temp_repo
    # still need the real subprocess for git.
    stub = types.SimpleNamespace(run=refuse, DEVNULL=subprocess.DEVNULL)
    monkeypatch.setattr("pilot.worker_env.subprocess", stub)


def test_guard_blocks_spawn():
    with pytest.raises(AssertionError, match="would spawn"):
        _run(["uv", "--version"])


def fake_which(name):
    return UV if name == "uv" else None


def recorder(codes):
    calls = []

    def run(cmd):
        calls.append(cmd)
        return codes.pop(0) if codes else 0

    return calls, run


def test_commands_built(temp_repo):
    s = load_settings()
    cmds = build_setup_commands(s, UV)
    assert cmds[0] == [UV, "venv", "--python", "3.12", str(s.worker_venv)]
    assert cmds[1][:5] == [UV, "pip", "install", "--python", str(s.worker_python)]
    assert cmds[1][5:] == ["-r", str(CODE_ROOT / "worker-requirements.txt")]
    assert smoke_command(s) == [str(s.worker_python), "-c", "import numpy, scipy, pytest"]


def test_runs_in_order_and_smoke_checks(temp_repo, capsys):
    s = load_settings()
    calls, run = recorder([1, 0, 0, 0])
    assert setup_worker_env(s, run=run, which=fake_which) == 0
    cmds = build_setup_commands(s, UV)
    assert calls == [smoke_command(s), cmds[0], cmds[1], smoke_command(s)]
    assert capsys.readouterr().out.strip() == f"worker env ready: {s.worker_python}"


def test_stops_on_first_failure(temp_repo, capsys):
    s = load_settings()
    calls, run = recorder([1, 3])
    assert setup_worker_env(s, run=run, which=fake_which) == 1
    assert len(calls) == 2
    assert "setup-worker-env: venv --python failed (exit 3)" in capsys.readouterr().err


def test_pip_failure_reported(temp_repo, capsys):
    s = load_settings()
    calls, run = recorder([1, 0, 2])
    assert setup_worker_env(s, run=run, which=fake_which) == 1
    assert len(calls) == 3
    assert "pip install failed (exit 2)" in capsys.readouterr().err


def test_smoke_failure_after_setup(temp_repo, capsys):
    s = load_settings()
    calls, run = recorder([1, 0, 0, 1])
    assert setup_worker_env(s, run=run, which=fake_which) == 1
    assert "smoke check failed" in capsys.readouterr().err


def test_idempotent_when_ready(temp_repo, capsys):
    s = load_settings()
    calls, run = recorder([0])
    assert setup_worker_env(s, run=run, which=fake_which) == 0
    assert calls == [smoke_command(s)]
    assert f"worker env ready: {s.worker_python}" in capsys.readouterr().out


def test_uv_missing(temp_repo, capsys):
    s = load_settings()
    calls, run = recorder([1])
    assert setup_worker_env(s, run=run, which=lambda _n: None) == 1
    assert calls == [smoke_command(s)]
    assert capsys.readouterr().err.strip() == (
        "setup-worker-env: uv not found; install it: "
        "https://docs.astral.sh/uv/getting-started/installation/"
    )


def test_run_helper_maps_missing_binary_to_127(tmp_path):
    assert _run([str(tmp_path / "does-not-exist")]) == 127


def test_requirements_pinned_to_lock():
    lock = tomllib.loads((CODE_ROOT / "uv.lock").read_text(encoding="utf-8"))
    versions = {p["name"]: p["version"] for p in lock["package"]}
    lines = (CODE_ROOT / "worker-requirements.txt").read_text(encoding="utf-8").splitlines()
    assert lines == sorted(lines)
    assert {line.split("==")[0] for line in lines} == {"numpy", "scipy", "pytest"}
    for line in lines:
        name, version = line.split("==")
        assert versions[name] == version
