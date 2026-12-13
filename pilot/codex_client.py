"""The only module that runs Codex: argument building, child env, subprocess, events, version.

Flags come from spec §5.7 and docs/reference/codex-help.txt only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from pilot.config import Settings
from pilot.supervision import (
    CleanupPendingError,
    Completion,
    Control,
    OwnershipError,
    launch,
    request_stop,
)

VERSION_TIMEOUT_S = 30.0
MAX_EVENTS_BYTES = 64 * 1024 * 1024
SESSION_ID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


class CodexError(Exception):
    """Codex could not be run. The message is the reason string."""


@dataclass
class RunOutcome:
    exit_code: int | None
    timed_out: bool
    started_at: str
    finished_at: str
    duration_s: float


@dataclass
class EventSummary:
    session_id: str | None
    input_tokens: int | None
    output_tokens: int | None
    usage_raw: dict | None
    events: int
    bad_lines: int
    tampered: bool = False
    error_message: str | None = None


# --- arguments -----------------------------------------------------------------------


def _common_options(settings: Settings) -> list[str]:
    """Options shared by `exec` and (M2) `exec resume`."""
    opts = ["--json", "--ignore-user-config"]
    if settings.model:
        opts += ["-m", settings.model]
    if settings.reasoning_effort:
        opts += ["-c", f'model_reasoning_effort="{settings.reasoning_effort}"']
    return opts


def build_exec_args(
    settings: Settings, *, schema_path: str, output_path: str, prompt: str
) -> list[str]:
    if not prompt:
        raise ValueError("prompt is empty")
    if prompt.startswith("-"):
        raise ValueError("prompt must not start with '-' (Codex would read it as a flag or stdin)")
    return [
        *settings.codex_cmd,
        "exec",
        *_common_options(settings),
        "--sandbox",
        settings.sandbox,
        "--output-schema",
        schema_path,
        "-o",
        output_path,
        prompt,
    ]


def build_resume_args(
    settings: Settings, *, session_id: str, schema_path: str, output_path: str, prompt: str
) -> list[str]:
    if not SESSION_ID_RE.fullmatch(session_id):
        raise ValueError("session id must be a UUID")
    if not prompt or prompt.startswith("-"):
        raise ValueError("prompt must be non-empty and must not start with a dash")
    return [
        *settings.codex_cmd,
        "exec",
        "resume",
        *_common_options(settings),
        "--output-schema",
        schema_path,
        "-o",
        output_path,
        session_id,
        prompt,
    ]


def redact_prompt(args: list[str], prompt: str) -> list[str]:
    digest = "sha256:" + hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    return [digest if a == prompt else a for a in args]


_DROPPED = frozenset({"VIRTUAL_ENV", "PYTHONHOME"})


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def child_env(
    environ: Mapping[str, str],
    *,
    prefix: str = sys.prefix,
    base_prefix: str = sys.base_prefix,
) -> dict[str, str]:
    """Copy of environ for Codex: no PILOT_* keys (so the worker cannot locate the state dir)
    and nothing of the orchestrator's virtualenv (VIRTUAL_ENV, PYTHONHOME, its bin dir on
    PATH), so the worker only uses the interpreter it is told to use."""
    env = {k: v for k, v in environ.items() if not k.startswith("PILOT_") and k not in _DROPPED}
    if prefix != base_prefix and "PATH" in env:
        vbin = _norm(str(Path(prefix) / ("Scripts" if os.name == "nt" else "bin")))
        kept = [p for p in env["PATH"].split(os.pathsep) if not p or _norm(p) != vbin]
        env["PATH"] = os.pathsep.join(kept)
    return env


# --- running -------------------------------------------------------------------------


def _is_codex_name(arg: str) -> bool:
    return Path(arg).stem.lower() == "codex"


def _tripwire(args: list[str] | tuple[str, ...], *, has_prompt: bool) -> None:
    """Refuse to start a real codex under pytest. Raises before any process starts.

    Checks the command name, every non-prompt argument (catches `env codex ...`) and the
    resolved executable name (catches symlinks/shims). The fake's stem is `fake_codex`.
    """
    if "PYTEST_CURRENT_TEST" not in os.environ:
        return
    checked = args[:-1] if has_prompt else args
    hit = _is_codex_name(args[0]) or any(_is_codex_name(a) for a in checked)
    if not hit:
        exe = shutil.which(args[0])
        hit = exe is not None and Path(exe).resolve().name.lower().startswith("codex")
    if hit:
        raise CodexError("real codex called under pytest")


def _resolve(args: list[str] | tuple[str, ...]) -> list[str]:
    exe = shutil.which(args[0])
    if exe is None:
        raise CodexError(f"codex not found: {args[0]}")
    return [exe, *args[1:]]


def kill_orphan(control: Control) -> Completion:
    """Stop only an authenticated process instance, never a stored numeric PID/PGID."""
    if not isinstance(control, Control):
        raise CodexError("ownership metadata required; numeric PID cleanup refused")
    return request_stop(control)


def run_codex(
    args: list[str],
    *,
    cwd: Path,
    stdout_path: Path,
    stderr_path: Path,
    timeout_s: float,
    env: Mapping[str, str],
    on_start: Callable[[int], None] | None = None,
    on_owned: Callable[[Control], None] | None = None,
    on_stopped: Callable[[], None] | None = None,
) -> RunOutcome:
    _tripwire(args, has_prompt=True)
    argv = _resolve(args)
    try:
        done = launch(
            argv,
            cwd=cwd,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
            timeout_s=timeout_s,
            env=env,
            on_start=on_start,
            on_owned=on_owned,
            on_stopped=on_stopped,
            has_prompt=True,
        )
    except CleanupPendingError:
        raise  # caller must retain the attempt's ownership and slot
    except (OSError, OwnershipError) as exc:
        raise CodexError(f"codex failed to start or supervise: {exc}") from exc
    return RunOutcome(
        done.exit_code, done.timed_out, done.started_at, done.finished_at, done.duration_s
    )


def codex_version(settings: Settings) -> str | None:
    """`codex --version` output, or None if it cannot be obtained."""
    _tripwire(settings.codex_cmd, has_prompt=False)
    try:
        argv = _resolve(settings.codex_cmd)
        proc = subprocess.run(
            [*argv, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT_S,
            env=child_env(os.environ),
        )
    except (CodexError, OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


# --- events --------------------------------------------------------------------------


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


_OPEN_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
    | getattr(os, "O_BINARY", 0)
)


def _read_capped(path: Path) -> tuple[bytes | None, bool]:
    """(data, tampered). The worker can write this path, so never follow a symlink, never
    block on a FIFO or device, and never read more than MAX_EVENTS_BYTES (+1 to detect excess).
    data is None when the file is missing or not a regular file."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None, False
    if not stat.S_ISREG(st.st_mode):  # symlink, FIFO, device, directory, socket
        return None, True
    try:
        fd = os.open(path, _OPEN_FLAGS)
    except FileNotFoundError:
        return None, False
    except OSError:  # ELOOP: swapped for a symlink after lstat
        return None, True
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, True
        chunks: list[bytes] = []
        remaining = MAX_EVENTS_BYTES + 1
        while remaining > 0:
            chunk = os.read(fd, min(remaining, 1024 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
    finally:
        os.close(fd)
    return b"".join(chunks), False


MAX_ERROR_CHARS = 500


def _error_text(raw: object) -> str | None:
    """A readable message from an error event's `message`. Codex often nests a JSON string
    like {"error": {"message": ..., "code": ...}}; use the inner message plus its code."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    try:
        inner = json.loads(text)
    except json.JSONDecodeError:
        inner = None
    err = inner.get("error") if isinstance(inner, dict) else None
    if isinstance(err, dict) and isinstance(err.get("message"), str) and err["message"].strip():
        text = err["message"].strip()
        if isinstance(err.get("code"), str) and err["code"]:
            text += f" (code {err['code']})"
    return text[:MAX_ERROR_CHARS]


def _event_text(data: bytes) -> tuple[str, bool]:
    over_cap = len(data) > MAX_EVENTS_BYTES
    if over_cap:
        data = data[:MAX_EVENTS_BYTES]
        cut = data.rfind(b"\n")
        data = data[: cut + 1] if cut >= 0 else b""  # drop the partial line at the cap
    return data.decode("utf-8", errors="replace"), over_cap


def _event_objects(text: str):
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            yield None
            continue
        yield event if isinstance(event, dict) else None


def _event_session_id(event: dict) -> str | None:
    for key in ("thread_id", "session_id", "id"):
        if isinstance(event.get(key), str) and event[key]:
            return event[key]
    return None


def _update_error_messages(event: dict, messages: dict) -> None:
    kind = event.get("type")
    if kind == "turn.failed":
        error = event.get("error")
        messages["failed"] = _error_text(error.get("message") if isinstance(error, dict) else None)
    elif kind == "error":
        messages["top"] = _error_text(event.get("message"))
    elif kind == "item.completed":
        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "error":
            messages["item"] = _error_text(item.get("message"))


def parse_events(path: Path) -> EventSummary:
    """Summarise a `codex exec --json` events file. Tolerant: unknown shapes are skipped.

    A non-regular file or symlink gives an empty summary with tampered=True. Bytes past
    MAX_EVENTS_BYTES count as one bad line and also set tampered=True.
    """
    data, tampered = _read_capped(path)
    if data is None:
        return EventSummary(None, None, None, None, 0, 0, tampered=tampered)
    text, over_cap = _event_text(data)
    if over_cap:
        tampered = True
    session_id: str | None = None
    seen_thread = False
    usage: dict | None = None
    messages = {"failed": None, "top": None, "item": None}
    events = bad = 0
    for ev in _event_objects(text):
        if ev is None:
            bad += 1
            continue
        events += 1
        kind = ev.get("type")
        if kind == "thread.started" and not seen_thread:
            seen_thread = True
            session_id = _event_session_id(ev)
        elif kind == "turn.completed":
            usage = ev["usage"] if isinstance(ev.get("usage"), dict) else None
        else:
            _update_error_messages(ev, messages)
    if over_cap:
        bad += 1
    return EventSummary(
        session_id=session_id,
        input_tokens=_int(usage.get("input_tokens")) if usage else None,
        output_tokens=_int(usage.get("output_tokens")) if usage else None,
        usage_raw=usage,
        events=events,
        bad_lines=bad,
        tampered=tampered,
        error_message=messages["failed"] or messages["top"] or messages["item"],
    )
