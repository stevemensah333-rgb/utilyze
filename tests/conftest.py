from __future__ import annotations

import json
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
