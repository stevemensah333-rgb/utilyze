from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FAKE_CODEX = Path(__file__).parent / "fakes" / "fake_codex.py"


@pytest.fixture(autouse=True)
def pilot_env(tmp_path, monkeypatch):
    env = {
        "PILOT_STATE_DIR": str(tmp_path / "state"),
        "PILOT_WORKTREE_ROOT": str(tmp_path / "worktrees"),
        "PILOT_WORKER_VENV": str(tmp_path / "venv"),
        "PILOT_WORKER_PYTHON": sys.executable,
        "PILOT_CODEX_CMD": json.dumps([sys.executable, str(FAKE_CODEX)]),
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return env


_REPO_COPY = ("AGENTS.md", "goals.yaml", ".gitignore", "schemas", "tasks")
_GIT_ID = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]


def _git(args: list[str], cwd: Path) -> None:
    subprocess.run(
        ["git", *_GIT_ID, *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    )


@pytest.fixture
def temp_repo(tmp_path, pilot_env, monkeypatch) -> Path:
    """A throwaway git repo holding the files a run needs, set as PILOT_REPO_ROOT."""
    from pilot.config import CODE_ROOT

    repo = tmp_path / "repo"
    repo.mkdir()
    _git(["-c", "init.defaultBranch=main", "init", "-q"], repo)
    for name in _REPO_COPY:
        src = CODE_ROOT / name
        if src.is_dir():
            shutil.copytree(src, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, repo / name)
    _git(["add", "-A"], repo)
    _git(["commit", "-q", "-m", "init"], repo)
    monkeypatch.setenv("PILOT_REPO_ROOT", str(repo))
    return repo
