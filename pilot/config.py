from __future__ import annotations

import json
import math
import os
import re
import secrets
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

CEILING: int = 2
MAX_ATTEMPTS: int = 2
CODE_ROOT: Path = Path(__file__).resolve().parents[1]
ALLOWED_SANDBOXES = ("workspace-write", "read-only")


class ConfigError(Exception):
    """Invalid or unusable configuration. The message is the reason string."""


def schema_path(name: str) -> Path:
    return CODE_ROOT / "schemas" / name


def task_dir(task_type: str) -> Path:
    return CODE_ROOT / "tasks" / task_type


@dataclass(frozen=True)
class Settings:
    repo_root: Path
    state_dir: Path
    worktree_root: Path
    worker_venv: Path
    worker_python: Path
    codex_cmd: tuple[str, ...]
    model: str | None
    reasoning_effort: str | None
    sandbox: str
    timeout_s: float
    verify_timeout_s: float
    tolerance: float
    resume_enabled: bool = False
    max_attempts: int = MAX_ATTEMPTS

    @property
    def db_path(self) -> Path:
        return self.state_dir / "pilot.sqlite3"

    @property
    def truth_dir(self) -> Path:
        return self.state_dir / "truth"

    @property
    def secret_path(self) -> Path:
        return self.state_dir / "secret.key"


def _path(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def _interpreter_path(value: str) -> Path:
    """Absolute, with ~ expanded, but the final symlink is kept: a venv's bin/python links to
    the base interpreter, and following it would lose the venv's packages."""
    return Path(os.path.abspath(Path(value).expanduser()))


def _float(environ: Mapping[str, str], var: str, default: float) -> float:
    raw = environ.get(var)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError(f"{var} must be a number, got {raw!r}") from None
    if not math.isfinite(value):
        raise ConfigError(f"{var} must be finite, got {raw!r}")
    return value


def _optional_str(environ: Mapping[str, str], var: str, default: str) -> str | None:
    value = environ.get(var, default)
    return value or None


def _codex_cmd(environ: Mapping[str, str]) -> tuple[str, ...]:
    raw = environ.get("PILOT_CODEX_CMD")
    if raw is None:
        return ("codex",)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"PILOT_CODEX_CMD is not valid JSON: {exc}") from None
    if not (isinstance(parsed, list) and parsed and all(isinstance(p, str) and p for p in parsed)):
        raise ConfigError(f"PILOT_CODEX_CMD must be a non-empty JSON array of strings: {raw!r}")
    return tuple(parsed)


def _repo_root(environ: Mapping[str, str], cwd: Path | None) -> Path:
    if environ.get("PILOT_REPO_ROOT"):
        return _path(environ["PILOT_REPO_ROOT"])
    where = cwd if cwd is not None else Path.cwd()
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=where,
            capture_output=True,
            text=True,
            check=True,
            stdin=subprocess.DEVNULL,
        ).stdout.strip()
    except (subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", None) or str(exc)
        raise ConfigError(
            f"cannot find repo root from {where} (set PILOT_REPO_ROOT): {detail.strip()}"
        ) from None
    return _path(out)


def _worker_python(venv: Path) -> Path:
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def _validate_directories(
    repo_root: Path, state_dir: Path, worktree_root: Path, worker_venv: Path
) -> None:
    for label, p in (
        ("state_dir", state_dir),
        ("worktree_root", worktree_root),
        ("worker_venv", worker_venv),
    ):
        if p == repo_root or repo_root in p.parents:
            raise ConfigError(f"{label} {p} must be outside repo_root {repo_root}")
    if (
        worker_venv == state_dir
        or worker_venv in state_dir.parents
        or state_dir in worker_venv.parents
    ):
        raise ConfigError(
            f"worker_venv {worker_venv} and state_dir {state_dir} must not contain each other"
        )


def _settings_limits(env: Mapping[str, str]) -> tuple[float, float, float, str, str]:
    timeout_s = _float(env, "PILOT_TIMEOUT_S", 1200.0)
    verify_timeout_s = _float(env, "PILOT_VERIFY_TIMEOUT_S", 300.0)
    tolerance = _float(env, "PILOT_TOLERANCE", 0.05)
    if timeout_s <= 0:
        raise ConfigError(f"PILOT_TIMEOUT_S must be > 0, got {timeout_s}")
    if verify_timeout_s <= 0:
        raise ConfigError(f"PILOT_VERIFY_TIMEOUT_S must be > 0, got {verify_timeout_s}")
    if not 0 < tolerance < 1:
        raise ConfigError(f"PILOT_TOLERANCE must be > 0 and < 1, got {tolerance}")
    attempts_raw = env.get("PILOT_MAX_ATTEMPTS", str(MAX_ATTEMPTS))
    if attempts_raw not in ("1", "2"):
        raise ConfigError("PILOT_MAX_ATTEMPTS must be 1 or 2")
    resume_raw = env.get("PILOT_RESUME_ENABLED", "0")
    if resume_raw not in ("0", "1", "true", "false"):
        raise ConfigError("PILOT_RESUME_ENABLED must be 1, true, 0 or false")
    return timeout_s, verify_timeout_s, tolerance, attempts_raw, resume_raw


def load_settings(environ: Mapping[str, str] | None = None, cwd: Path | None = None) -> Settings:
    env = os.environ if environ is None else environ
    repo_root = _repo_root(env, cwd)
    home = Path.home()
    state_dir = _path(env.get("PILOT_STATE_DIR") or home / ".utilyze-pilot0")
    worktree_root = _path(env.get("PILOT_WORKTREE_ROOT") or home / ".utilyze-pilot0-worktrees")
    worker_venv = _path(env.get("PILOT_WORKER_VENV") or home / ".utilyze-pilot0-worker-venv")
    _validate_directories(repo_root, state_dir, worktree_root, worker_venv)
    if env.get("PILOT_WORKER_PYTHON"):
        worker_python = _interpreter_path(env["PILOT_WORKER_PYTHON"])
    else:
        worker_python = _worker_python(worker_venv)
    reasoning_effort = _optional_str(env, "PILOT_REASONING_EFFORT", "medium")
    if reasoning_effort is not None and not re.fullmatch(r"[a-z]+", reasoning_effort):
        raise ConfigError(
            f"PILOT_REASONING_EFFORT must be lowercase letters only, got {reasoning_effort!r}"
        )
    sandbox = env.get("PILOT_SANDBOX", "workspace-write")
    if sandbox not in ALLOWED_SANDBOXES:
        raise ConfigError(f"PILOT_SANDBOX {sandbox!r} not allowed; use one of {ALLOWED_SANDBOXES}")
    timeout_s, verify_timeout_s, tolerance, attempts_raw, resume_raw = _settings_limits(env)
    return Settings(
        repo_root=repo_root,
        state_dir=state_dir,
        worktree_root=worktree_root,
        worker_venv=worker_venv,
        worker_python=worker_python,
        codex_cmd=_codex_cmd(env),
        # gpt-6.1-sol is not in this account's Codex catalog (probe 1); luna is the only one
        model=_optional_str(env, "PILOT_MODEL", "gpt-5.6-luna"),
        reasoning_effort=reasoning_effort,
        sandbox=sandbox,
        timeout_s=timeout_s,
        verify_timeout_s=verify_timeout_s,
        tolerance=tolerance,
        resume_enabled=resume_raw in ("1", "true"),
        max_attempts=int(attempts_raw),
    )


def _read_secret(path: Path) -> bytes:
    data = path.read_bytes()
    if len(data) != 32:
        raise ConfigError(f"secret file {path} must be 32 bytes, found {len(data)}")
    return data


def ensure_secret(path: Path) -> bytes:
    """Return the 32-byte HMAC secret at path, creating it (mode 0600) if missing.

    The bytes are written to a temp file first and hard-linked to the final name, so a
    reader never sees a partially written secret.
    """
    if path.exists():
        return _read_secret(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(secrets.token_bytes(32))
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass  # lost the race; the winner's file is complete
    finally:
        tmp.unlink(missing_ok=True)
    return _read_secret(path)
