"""Run one claimed task end to end: worktree, inputs, Codex, receipt, commit, queue row.

The runner records what happened. It never decides whether a result is correct.
No module-level state: two runner processes may run side by side (M2).
"""

from __future__ import annotations

import os
import socket
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from pilot import gitops
from pilot.clock import utc_now
from pilot.codex_client import (
    build_exec_args,
    child_env,
    codex_version,
    parse_events,
    redact_prompt,
    run_codex,
)
from pilot.config import CEILING, Settings, ensure_secret
from pilot.queue import Task, claim, complete, fail, interrupt, set_session
from pilot.receipt import list_artifacts, write_receipt

DATA_GEN_TIMEOUT_S = 120.0


class RunnerError(Exception):
    """The runner could not set up or record a run. The message is the reason."""


@dataclass
class Invocation:
    args: list[str]
    prompt: str
    schema_rel: str
    output_rel: str
    events_rel: str
    stderr_rel: str


@dataclass
class RunResult:
    task_id: str
    status: str
    reason: str | None
    worktree: Path
    receipt_path: Path | None


def run_names(task_id: str, attempt: int) -> tuple[str, str]:
    """(branch, worktree dirname) for a run. M1 uses one branch per task."""
    return f"run/{task_id}", task_id


def render_prompt(template: str, *, task_id: str, python: str, input_path: str) -> str:
    # Plain replace, not str.format: task.md contains literal JSON braces.
    return (
        template.replace("{task_id}", task_id)
        .replace("{python}", python)
        .replace("{input_path}", input_path)
    )


def _run_dir(task_id: str) -> str:
    return f"runs/{task_id}"


def build_invocation(settings: Settings, task: Task, template: str) -> Invocation:
    run_dir = _run_dir(task.task_id)
    prompt = render_prompt(
        template,
        task_id=task.task_id,
        python=str(settings.worker_python),
        input_path=f"{run_dir}/input/data.csv",
    )
    schema_rel = f"tasks/{task.task_type}/result.schema.json"
    output_rel = f"{run_dir}/result.json"
    args = build_exec_args(settings, schema_path=schema_rel, output_path=output_rel, prompt=prompt)
    return Invocation(
        args=args,
        prompt=prompt,
        schema_rel=schema_rel,
        output_rel=output_rel,
        events_rel=f"{run_dir}/events.jsonl",
        stderr_rel=f"{run_dir}/stderr.log",
    )


def _prepare_worktree(settings: Settings, task: Task) -> tuple[Path, str, str]:
    """Create the run worktree on a fresh branch. Returns (worktree, branch, base_commit)."""
    repo = settings.repo_root
    base = gitops.head(repo)
    branch, dirname = run_names(task.task_id, task.attempts)
    wt = settings.worktree_root / dirname
    if wt.exists():
        raise RunnerError(f"worktree path already exists: {wt}")
    if gitops.branch_exists(repo, branch):
        raise RunnerError(f"branch already exists: {branch}")
    wt.parent.mkdir(parents=True, exist_ok=True)
    gitops.add_worktree(repo, wt, branch, base)
    return wt, branch, base


def _generate_inputs(settings: Settings, task: Task, wt: Path) -> None:
    ensure_secret(settings.secret_path)
    tid = task.task_id
    args = [
        sys.executable,
        str(wt / "tasks" / task.task_type / "data_gen.py"),
        "--seed",
        str(task.params.get("seed")),
        "--out",
        str(wt / "runs" / tid / "input"),
        "--truth",
        str(settings.truth_dir / f"{tid}.json"),
        "--secret-file",
        str(settings.secret_path),
    ]
    try:
        proc = subprocess.run(
            args,
            cwd=wt,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DATA_GEN_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise RunnerError(f"data_gen timed out after {DATA_GEN_TIMEOUT_S:g}s") from exc
    if proc.returncode != 0:
        raise RunnerError(f"data_gen exited with code {proc.returncode}: {proc.stderr.strip()}")


def _exit_status(
    settings: Settings, timed_out: bool, exit_code: int | None
) -> tuple[str, str | None]:
    if timed_out:
        return "interrupted", f"timeout after {settings.timeout_s:g}s"
    if exit_code == 0:
        return "completed", None
    return "failed", f"codex exited with code {exit_code}"


def _execute(settings: Settings, conn: sqlite3.Connection, task: Task) -> RunResult:
    tid = task.task_id
    wt, branch, base = _prepare_worktree(settings, task)
    _generate_inputs(settings, task, wt)
    inputs_commit = gitops.commit_all(wt, f"inputs: {tid}")

    template = (wt / "tasks" / task.task_type / "task.md").read_text(encoding="utf-8")
    inv = build_invocation(settings, task, template)
    version = codex_version(settings) or "unknown"
    outcome = run_codex(
        inv.args,
        cwd=wt,
        stdout_path=wt / inv.events_rel,
        stderr_path=wt / inv.stderr_rel,
        timeout_s=settings.timeout_s,
        env=child_env(os.environ),
    )
    summary = parse_events(wt / inv.events_rel)
    set_session(conn, tid, summary.session_id)
    status, reason = _exit_status(settings, outcome.timed_out, outcome.exit_code)

    gitops.git(["add", "-A"], wt)
    changed = gitops.changed_since(wt, inputs_commit)
    receipt_rel = f"{_run_dir(tid)}/receipt.json"
    tracked = [p for p in gitops.tracked_under(wt, f"{_run_dir(tid)}/") if p != receipt_rel]
    receipt = {
        "task_id": tid,
        "goal_id": task.goal_id,
        "task_type": task.task_type,
        "attempt": task.attempts,
        "host": socket.gethostname(),
        "codex_version": version,
        "model": settings.model,
        "reasoning_effort": settings.reasoning_effort,
        "codex_command": redact_prompt(inv.args, inv.prompt),
        "session_id": summary.session_id,
        "started_at": outcome.started_at,
        "finished_at": outcome.finished_at,
        "duration_s": outcome.duration_s,
        "exit_code": outcome.exit_code,
        "exit_status": status,
        "usage": {
            "input_tokens": summary.input_tokens,
            "output_tokens": summary.output_tokens,
            "raw": summary.usage_raw,
        },
        "changed_files": changed,
        "artifacts": list_artifacts(wt, tracked),
        "result_path": inv.output_rel if (wt / inv.output_rel).is_file() else None,
        "base_commit": base,
        "run_branch": branch,
    }
    receipt_path = wt / receipt_rel
    write_receipt(receipt_path, receipt)
    gitops.commit_all(wt, f"run: {tid} {status}")
    return RunResult(tid, status, reason, wt, receipt_path)


def run_task(settings: Settings, conn: sqlite3.Connection, task: Task) -> RunResult:
    """Run a claimed (running) task and move its queue row to its final status."""
    _, dirname = run_names(task.task_id, task.attempts)
    try:
        result = _execute(settings, conn, task)
    except Exception as e:  # noqa: BLE001 - every failure becomes the row's reason
        reason = f"runner error: {type(e).__name__}: {e}"
        fail(conn, task.task_id, reason, utc_now())
        return RunResult(task.task_id, "failed", reason, settings.worktree_root / dirname, None)
    now = utc_now()
    if result.status == "completed":
        complete(conn, task.task_id, now)
    elif result.status == "interrupted":
        interrupt(conn, task.task_id, result.reason or "interrupted", now)
    else:
        fail(conn, task.task_id, result.reason or "failed", now)
    return result


def run_once(settings: Settings, conn: sqlite3.Connection) -> RunResult | None:
    """Claim the oldest admitted task and run it. None if nothing is claimable."""
    task = claim(conn, pid=os.getpid(), ceiling=CEILING, now=utc_now())
    if task is None:
        return None
    return run_task(settings, conn, task)
