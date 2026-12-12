"""The only module that runs Codex: argument building, child env, subprocess, events, version.

Flags come from spec §5.7 and docs/reference/codex-help.txt only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pilot.clock import utc_now
from pilot.config import Settings

VERSION_TIMEOUT_S = 30.0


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


def redact_prompt(args: list[str], prompt: str) -> list[str]:
    digest = "sha256:" + hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    return [digest if a == prompt else a for a in args]


def child_env(environ: Mapping[str, str]) -> dict[str, str]:
    """Copy of environ without PILOT_* keys, so the worker cannot locate the state dir."""
    return {k: v for k, v in environ.items() if not k.startswith("PILOT_")}


# --- running -------------------------------------------------------------------------


def _tripwire(args: list[str] | tuple[str, ...]) -> None:
    if "PYTEST_CURRENT_TEST" in os.environ and Path(args[0]).stem.lower() == "codex":
        raise CodexError("real codex called under pytest")


def _resolve(args: list[str] | tuple[str, ...]) -> list[str]:
    exe = shutil.which(args[0])
    if exe is None:
        raise CodexError(f"codex not found: {args[0]}")
    return [exe, *args[1:]]


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
        proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass  # group already gone
    proc.wait()


def run_codex(
    args: list[str],
    *,
    cwd: Path,
    stdout_path: Path,
    stderr_path: Path,
    timeout_s: float,
    env: Mapping[str, str],
) -> RunOutcome:
    _tripwire(args)
    argv = _resolve(args)
    if os.name == "nt":
        group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    else:
        group = {"start_new_session": True}
    started_at = utc_now()
    t0 = time.monotonic()
    timed_out = False
    with open(stdout_path, "wb") as out, open(stderr_path, "wb") as err:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            env=dict(env),
            **group,
        )
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc)
    duration_s = time.monotonic() - t0
    return RunOutcome(
        exit_code=None if timed_out else proc.returncode,
        timed_out=timed_out,
        started_at=started_at,
        finished_at=utc_now(),
        duration_s=duration_s,
    )


def codex_version(settings: Settings) -> str | None:
    """`codex --version` output, or None if it cannot be obtained."""
    _tripwire(settings.codex_cmd)
    try:
        argv = _resolve(settings.codex_cmd)
        proc = subprocess.run(
            [*argv, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT_S,
        )
    except (CodexError, OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


# --- events --------------------------------------------------------------------------


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def parse_events(path: Path) -> EventSummary:
    """Summarise a `codex exec --json` events file. Tolerant: unknown shapes are skipped."""
    try:
        text = path.read_bytes().decode("utf-8", errors="replace")
    except FileNotFoundError:
        return EventSummary(None, None, None, None, 0, 0)
    session_id: str | None = None
    seen_thread = False
    usage: dict | None = None
    events = bad = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(ev, dict):
            bad += 1
            continue
        events += 1
        kind = ev.get("type")
        if kind == "thread.started" and not seen_thread:
            seen_thread = True
            for key in ("thread_id", "session_id", "id"):
                if isinstance(ev.get(key), str) and ev[key]:
                    session_id = ev[key]
                    break
        elif kind == "turn.completed":
            usage = ev["usage"] if isinstance(ev.get("usage"), dict) else None
    return EventSummary(
        session_id=session_id,
        input_tokens=_int(usage.get("input_tokens")) if usage else None,
        output_tokens=_int(usage.get("output_tokens")) if usage else None,
        usage_raw=usage,
        events=events,
        bad_lines=bad,
    )
