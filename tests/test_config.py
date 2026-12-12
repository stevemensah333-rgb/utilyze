from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

from pilot.clock import utc_now
from pilot.config import CODE_ROOT, ConfigError, ensure_secret, load_settings

REPO = CODE_ROOT


def test_defaults():
    s = load_settings({}, cwd=REPO)
    assert s.model == "gpt-5.6-luna" and s.reasoning_effort == "medium"
    assert s.sandbox == "workspace-write" and s.timeout_s == 1200 and s.tolerance == 0.05
    assert s.verify_timeout_s == 300
    assert s.codex_cmd == ("codex",)
    assert s.state_dir == Path("~/" + ".utilyze-pilot0").expanduser().resolve()
    assert s.worktree_root.name == ".utilyze-pilot0-worktrees"
    assert s.worker_venv.name == ".utilyze-pilot0-worker-venv"
    assert s.worker_python.parent.parent == s.worker_venv
    assert s.db_path == s.state_dir / "pilot.sqlite3"
    assert s.truth_dir == s.state_dir / "truth"
    assert s.secret_path == s.state_dir / "secret.key"


@pytest.mark.parametrize(
    "var,value,attr,expected",
    [
        ("PILOT_MODEL", "m-x", "model", "m-x"),
        ("PILOT_MODEL", "", "model", None),
        ("PILOT_REASONING_EFFORT", "high", "reasoning_effort", "high"),
        ("PILOT_REASONING_EFFORT", "", "reasoning_effort", None),
        ("PILOT_SANDBOX", "read-only", "sandbox", "read-only"),
        ("PILOT_TIMEOUT_S", "3", "timeout_s", 3.0),
        ("PILOT_VERIFY_TIMEOUT_S", "7", "verify_timeout_s", 7.0),
        ("PILOT_TOLERANCE", "0.1", "tolerance", 0.1),
        ("PILOT_CODEX_CMD", '["py", "fake.py"]', "codex_cmd", ("py", "fake.py")),
    ],
)
def test_env_overrides(var, value, attr, expected):
    assert getattr(load_settings({var: value}, cwd=REPO), attr) == expected


def test_worker_python_override(tmp_path):
    s = load_settings({"PILOT_WORKER_PYTHON": str(tmp_path / "py")}, cwd=REPO)
    assert s.worker_python == (tmp_path / "py").resolve()


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_worker_python_override_keeps_venv_symlink(tmp_path):
    # A venv's bin/python is a symlink to the base interpreter; following it would lose the
    # venv's site-packages (numpy, scipy, pytest).
    venv_python = tmp_path / "venv" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.symlink_to(sys.executable)
    s = load_settings({"PILOT_WORKER_PYTHON": str(venv_python)}, cwd=REPO)
    assert s.worker_python == venv_python
    assert s.worker_python.is_absolute()


def test_repo_root_from_env_and_git(tmp_path):
    assert (
        load_settings({"PILOT_REPO_ROOT": str(tmp_path)}, cwd=REPO).repo_root == tmp_path.resolve()
    )
    assert load_settings({}, cwd=REPO).repo_root == Path(REPO).resolve()


def test_repo_root_failure(tmp_path):
    with pytest.raises(ConfigError):
        load_settings({}, cwd=tmp_path)


def test_state_dir_inside_repo_rejected():
    bad = REPO / "state"
    with pytest.raises(ConfigError, match="state"):
        load_settings({"PILOT_STATE_DIR": str(bad)}, cwd=REPO)


@pytest.mark.parametrize("var", ["PILOT_WORKTREE_ROOT", "PILOT_WORKER_VENV"])
def test_other_dirs_inside_repo_rejected(var):
    with pytest.raises(ConfigError):
        load_settings({var: str(REPO / "x")}, cwd=REPO)


def test_bad_sandbox_rejected():
    with pytest.raises(ConfigError, match="danger-full-access"):
        load_settings({"PILOT_SANDBOX": "danger-full-access"}, cwd=REPO)


@pytest.mark.parametrize("value", ['"codex"', "not json", "[]", "[1]"])
def test_bad_codex_cmd_rejected(value):
    with pytest.raises(ConfigError):
        load_settings({"PILOT_CODEX_CMD": value}, cwd=REPO)


def test_bad_number_rejected():
    with pytest.raises(ConfigError):
        load_settings({"PILOT_TIMEOUT_S": "soon"}, cwd=REPO)


def test_utc_now_format():
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", utc_now())


def test_ensure_secret_creates_once(tmp_path):
    a = ensure_secret(tmp_path / "s/secret.key")
    b = ensure_secret(tmp_path / "s/secret.key")
    assert a == b and len(a) == 32
    if os.name != "nt":
        assert (tmp_path / "s/secret.key").stat().st_mode & 0o777 == 0o600


def test_ensure_secret_rejects_wrong_length(tmp_path):
    p = tmp_path / "secret.key"
    p.write_bytes(b"12345")
    with pytest.raises(ConfigError):
        ensure_secret(p)


def test_worker_venv_inside_state_dir_rejected(tmp_path):
    env = {"PILOT_STATE_DIR": str(tmp_path / "s"), "PILOT_WORKER_VENV": str(tmp_path / "s/venv")}
    with pytest.raises(ConfigError, match="worker_venv"):
        load_settings(env, cwd=REPO)


def test_state_dir_inside_worker_venv_rejected(tmp_path):
    env = {"PILOT_STATE_DIR": str(tmp_path / "v/s"), "PILOT_WORKER_VENV": str(tmp_path / "v")}
    with pytest.raises(ConfigError, match="worker_venv"):
        load_settings(env, cwd=REPO)


def test_state_dir_equal_worker_venv_rejected(tmp_path):
    env = {"PILOT_STATE_DIR": str(tmp_path / "v"), "PILOT_WORKER_VENV": str(tmp_path / "v")}
    with pytest.raises(ConfigError, match="worker_venv"):
        load_settings(env, cwd=REPO)


@pytest.mark.parametrize(
    "var,value",
    [
        ("PILOT_TIMEOUT_S", "nan"),
        ("PILOT_TIMEOUT_S", "inf"),
        ("PILOT_TIMEOUT_S", "0"),
        ("PILOT_TIMEOUT_S", "-1"),
        ("PILOT_VERIFY_TIMEOUT_S", "nan"),
        ("PILOT_VERIFY_TIMEOUT_S", "0"),
        ("PILOT_VERIFY_TIMEOUT_S", "-5"),
        ("PILOT_TOLERANCE", "nan"),
        ("PILOT_TOLERANCE", "inf"),
        ("PILOT_TOLERANCE", "0"),
        ("PILOT_TOLERANCE", "1"),
        ("PILOT_TOLERANCE", "-0.1"),
    ],
)
def test_bad_numeric_values_rejected(var, value):
    with pytest.raises(ConfigError, match=var):
        load_settings({var: value}, cwd=REPO)


def test_ensure_secret_loser_never_sees_partial_file(tmp_path, monkeypatch):
    path = tmp_path / "s/secret.key"
    real_link = os.link
    seen = []

    def racing_link(src, dst, *a, **kw):
        # Simulate a winner linking its complete file just before ours.
        real_link(src, dst, *a, **kw)
        seen.append(Path(dst).read_bytes())
        return real_link(src, dst, *a, **kw)  # raises FileExistsError for the loser

    monkeypatch.setattr(os, "link", racing_link)
    got = ensure_secret(path)
    assert len(got) == 32 and seen == [got]
    assert [p.name for p in path.parent.iterdir()] == ["secret.key"]  # temp file removed


def test_ensure_secret_never_exposes_short_file(tmp_path, monkeypatch):
    path = tmp_path / "secret.key"
    real_link = os.link
    sizes = []

    def spy(src, dst, *a, **kw):
        sizes.append(Path(src).stat().st_size)
        return real_link(src, dst, *a, **kw)

    monkeypatch.setattr(os, "link", spy)
    ensure_secret(path)
    assert sizes == [32]  # fully written before it gets its final name


@pytest.mark.parametrize("value", ['high"', 'x" -c sandbox_mode="danger', "High", "lo w", "x1"])
def test_bad_reasoning_effort_rejected(value):
    with pytest.raises(ConfigError, match="PILOT_REASONING_EFFORT"):
        load_settings({"PILOT_REASONING_EFFORT": value}, cwd=REPO)


def test_resume_flag_default_off():
    assert load_settings({}, cwd=REPO).resume_enabled is False


@pytest.mark.parametrize("v,exp", [("1", True), ("true", True), ("0", False), ("false", False)])
def test_resume_flag_values(v, exp):
    assert load_settings({"PILOT_RESUME_ENABLED": v}, cwd=REPO).resume_enabled is exp


def test_resume_flag_bad_value():
    with pytest.raises(ConfigError, match="PILOT_RESUME_ENABLED"):
        load_settings({"PILOT_RESUME_ENABLED": "yes"}, cwd=REPO)


def test_qualification_can_disable_retries():
    assert load_settings({}, cwd=REPO).max_attempts == 2
    assert load_settings({"PILOT_MAX_ATTEMPTS": "1"}, cwd=REPO).max_attempts == 1


@pytest.mark.parametrize("value", ["0", "3", "yes", "-1"])
def test_max_attempts_cannot_exceed_budget_ceiling(value):
    with pytest.raises(ConfigError, match="PILOT_MAX_ATTEMPTS"):
        load_settings({"PILOT_MAX_ATTEMPTS": value}, cwd=REPO)
