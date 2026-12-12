"""Thin git wrappers for the runner. Argument lists only, stdin closed, errors carry stderr."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_IDENTITY = [
    "-c",
    "user.name=pilot-runner",
    "-c",
    "user.email=pilot-runner@localhost",
    "-c",
    "commit.gpgsign=false",
]


class GitError(Exception):
    """A git command failed. The message is the reason string."""


def _run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *_IDENTITY, *args],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise GitError(f"git {args[0] if args else ''} could not start: {exc}") from exc


def _run_bytes(args: list[str], cwd: Path) -> bytes:
    """Run git and return raw stdout, for -z output whose paths may not be UTF-8."""
    try:
        proc = subprocess.run(
            ["git", *_IDENTITY, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True
        )
    except OSError as exc:
        raise GitError(f"git {args[0] if args else ''} could not start: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip() or f"exit {proc.returncode}"
        raise GitError(f"git {' '.join(args[:2])} failed: {detail}")
    return proc.stdout


def git(args: list[str], cwd: Path) -> str:
    proc = _run(args, cwd)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
        raise GitError(f"git {' '.join(args[:2])} failed: {detail}")
    return proc.stdout


def head(cwd: Path) -> str:
    return git(["rev-parse", "HEAD"], cwd).strip()


def branch_exists(repo: Path, branch: str) -> bool:
    proc = _run(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], repo)
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    raise GitError(f"git show-ref failed: {proc.stderr.strip() or proc.returncode}")


def add_worktree(repo: Path, path: Path, branch: str, base: str) -> None:
    git(["worktree", "add", "-q", "-b", branch, str(path), base], repo)


def commit_all(cwd: Path, message: str) -> str:
    """Stage everything (honouring .gitignore), commit, return the new commit sha."""
    git(["add", "-A"], cwd)
    # --no-verify: repo hooks must not block or rewrite the runner's record of a run.
    git(["commit", "-q", "--no-verify", "-m", message], cwd)
    return head(cwd)


def _split_z(out: bytes) -> list[str]:
    # os.fsdecode keeps non-UTF-8 names round-trippable (surrogateescape on POSIX).
    return [os.fsdecode(p) for p in out.split(b"\0") if p]


def changed_since(cwd: Path, base: str) -> list[str]:
    """Paths whose index content differs from `base`. Call after `git add -A`."""
    out = _run_bytes(["diff", "--cached", "--name-only", "--no-renames", "-z", base], cwd)
    return sorted(_split_z(out))


def tracked_under(cwd: Path, prefix: str) -> list[str]:
    return sorted(_split_z(_run_bytes(["ls-files", "-z", "--", prefix], cwd)))


def find_commit(cwd: Path, subject: str) -> str | None:
    """Newest commit reachable from HEAD with exactly this subject."""
    for line in git(["log", "--format=%H%x00%s"], cwd).splitlines():
        sha, _, title = line.partition("\0")
        if title == subject:
            return sha
    return None
