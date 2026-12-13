"""Keep the repository instructions available in every checkout."""

import subprocess

import pytest

from pilot.config import CODE_ROOT


@pytest.mark.parametrize("name", ["CLAUDE.md", "AGENTS.md"])
def test_repo_instructions_are_tracked_and_not_ignored(name):
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", name],
        cwd=CODE_ROOT,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    assert tracked.returncode == 0, tracked.stderr
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "--", name],
        cwd=CODE_ROOT,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    assert ignored.returncode == 1, ignored.stdout + ignored.stderr
