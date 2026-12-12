from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from pilot.clock import utc_now
from pilot.config import CODE_ROOT, ConfigError, ensure_secret, load_settings

REPO = CODE_ROOT


def test_defaults():
    s = load_settings({}, cwd=REPO)
    assert s.model == "gpt-6.1-sol" and s.reasoning_effort == "medium"
    assert s.sandbox == "workspace-write" and s.timeout_s == 1200 and s.tolerance == 0.05
    assert s.verify_timeout_s == 300
    assert s.codex_cmd == ("codex",)
    assert s.state_dir == Path("~/.utilyze-pilot0").expanduser().resolve()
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
