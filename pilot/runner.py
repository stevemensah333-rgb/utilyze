"""Run one claimed task end to end: worktree, inputs, Codex, receipt, commit, queue row.

The runner records what happened. It never decides whether a result is correct.
No module-level state: two runner processes may run side by side (M2).
"""

from __future__ import annotations

import os
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pilot import gitops
from pilot.clock import utc_now
from pilot.codex_client import (
    SESSION_ID_RE,
    build_exec_args,
    build_resume_args,
    child_env,
    codex_version,
    parse_events,
    redact_prompt,
    run_codex,
)
from pilot.config import CEILING, Settings, ensure_secret
from pilot.goals import load_goals
from pilot.naming import attempt_names, private_dirname
from pilot.queue import (
    Attempt,
    Task,
    claim,
    complete,
    fail,
    interrupt,
    latest_attempt,
    list_attempts,
    note_running_if,
    safe_reason,
    set_session,
    update_attempt,
)
from pilot.receipt import sha256_file, write_receipt
from pilot.supervision import CleanupPendingError, Control

DATA_GEN_TIMEOUT_S = 120.0
MAX_REASON_NAMES = 10
RESUME_PROMPT = (
    "Continue the task you started in this repository and finish it. Follow AGENTS.md. "
    "Your final message must be only the JSON object required by the output schema."
)


def resume_prompt(cwd: Path, task_id: str) -> str:
    return (
        f"Absolute run directory (cwd): {cwd.as_posix()}\n"
        f"Task scope relative to the repository root: runs/{task_id}/\n"
        "Use work/ for code and tests/ for tests, relative to this cwd.\n" + RESUME_PROMPT
    )


class RunnerError(Exception):
    """The runner could not set up or record a run. The message is the reason."""


@dataclass
class Invocation:
    cwd: Path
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


run_names = attempt_names


def render_prompt(template: str, *, task_id: str, python: str, input_path: str) -> str:
    # Plain replace, not str.format: task.md contains literal JSON braces.
    return (
        template.replace("{task_id}", task_id)
        .replace("{python}", python)
        .replace("{input_path}", input_path)
    )


def _run_dir(task_id: str) -> str:
    return f"runs/{task_id}"


def build_invocation(
    settings: Settings, task: Task, template: str, *, worktree: Path | None = None
) -> Invocation:
    run_dir = _run_dir(task.task_id)
    wt = worktree or settings.worktree_root / run_names(task.task_id, max(1, task.attempts))[1]
    cwd = wt / run_dir
    prompt = render_prompt(
        template,
        task_id=task.task_id,
        python=str(settings.worker_python),
        input_path="input/data.csv",
    )
    prompt = (
        f"Absolute run directory (cwd): {cwd.as_posix()}\n"
        f"Task scope relative to the repository root: {run_dir}/\n"
        "Working paths in the task instructions are relative to this cwd.\n\n" + prompt
    )
    schema_rel = f"tasks/{task.task_type}/result.schema.json"
    output_rel = f"{run_dir}/result.json"
    args = build_exec_args(
        settings, schema_path=str(wt / schema_rel), output_path=str(wt / output_rel), prompt=prompt
    )
    return Invocation(
        cwd=cwd,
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
    settings: Settings,
    timed_out: bool,
    exit_code: int | None,
    error_message: str | None = None,
) -> tuple[str, str | None]:
    detail = f": {safe_reason(error_message)}" if error_message else ""
    if timed_out:
        return "interrupted", f"timeout after {settings.timeout_s:g}s{detail}"
    if exit_code == 0:
        return "completed", None
    return "failed", f"codex exited with code {exit_code}{detail}"


def collect_artifacts(root: Path, rel_paths: list[str]) -> tuple[list[dict], list[str]]:
    """Hash tracked paths that are regular files inside root; list the rest as unhashable.

    The worker controls these paths, so never follow a symlink and never raise on odd entries
    (symlinks, directories/gitlinks, missing or unreadable files). Paths are used as git gives
    them; a backslash is a legal file name character on POSIX, not a separator.
    """
    real_root = root.resolve()
    artifacts: list[dict] = []
    unhashable: list[str] = []
    for rel in sorted(set(rel_paths)):
        full = root / rel
        try:
            st = os.lstat(full)
            ok = stat.S_ISREG(st.st_mode) and full.resolve().is_relative_to(real_root)
            if ok:
                artifacts.append({"path": rel, "sha256": sha256_file(full)})
        except OSError:
            ok = False
        if not ok:
            unhashable.append(rel)
    return artifacts, unhashable


def final_reason(base: str | None, unhashable: list[str], tampered: bool) -> str | None:
    """The queue reason: the exit reason plus notes about worker-tampered outputs."""
    parts = [base] if base else []
    if unhashable:
        names = ", ".join(safe_reason(n) for n in unhashable[:MAX_REASON_NAMES])
        extra = len(unhashable) - MAX_REASON_NAMES
        more = f" (+{extra} more)" if extra > 0 else ""
        parts.append(f"unhashable artifacts: {names}{more}")
    if tampered:
        parts.append("events.jsonl tampered")
    return "; ".join(parts) or None


def prepare_receipt_slot(path: Path) -> None:
    """Clear a non-file the worker left at a runner-written path (receipt.json, the events
    and stderr copies), or raise RunnerError."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISREG(st.st_mode):
        return  # overwritten atomically by write_receipt
    try:
        if stat.S_ISDIR(st.st_mode):
            path.rmdir()
        else:  # symlink, FIFO, socket, device
            path.unlink()
    except OSError as exc:
        raise RunnerError(f"output path {path} is occupied and cannot be cleared: {exc}") from exc


def private_run_dir(settings: Settings, task_id: str) -> Path:
    """Runner-private capture dir for Codex stdout/stderr, outside the worktree (mode 0700)."""
    path = settings.state_dir / "runs" / task_id
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        os.chmod(path, 0o700)
    return path


def _checked_run_dir(wt: Path, task_id: str) -> Path:
    """runs/<task_id> in the worktree, created if the worker removed it; never a symlink."""
    run_dir = wt / _run_dir(task_id)
    if run_dir.is_symlink() or not run_dir.resolve().is_relative_to(wt.resolve()):
        raise RunnerError(f"{_run_dir(task_id)} is not a directory inside the worktree")
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def install_copy(src: Path, dest: Path) -> None:
    """Replace dest (whatever the worker left there) with a fresh copy of src.

    Written to a new temp file and renamed into place, so a symlink or hard link the worker
    planted at dest is replaced, never written through."""
    prepare_receipt_slot(dest)
    fd, tmp = tempfile.mkstemp(prefix=".copy.", suffix=".tmp", dir=dest.parent)
    os.close(fd)
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _prior_session_evidence(settings: Settings, task_id: str, previous: Attempt) -> Path:
    dirname = previous.capture_dir or private_dirname(attempt_names(task_id, previous.attempt)[1])
    name = "session.events.jsonl" if previous.mode == "resume" else "events.jsonl"
    return settings.state_dir / "runs" / dirname / name


def combine_session_events(prior: Path, current: Path, destination: Path) -> None:
    """Bind all resumed-session evidence into the events artifact without truncating captures.

    A crash can leave a partial last JSON line. Separate streams with a newline so that it
    cannot swallow the first event of the next invocation. Parsing still tolerates that line.
    """
    with destination.open("wb") as out:
        for source in (prior, current):
            with source.open("rb") as src:
                shutil.copyfileobj(src, out)
            out.write(b"\n")


def choose_mode(
    settings: Settings, task: Task, previous: Attempt | None, repo_root: Path
) -> tuple[str, str | None]:
    if not settings.resume_enabled or task.attempts < 2:
        return "fresh", None
    why = None
    if not task.session_id or not SESSION_ID_RE.fullmatch(task.session_id):
        why = "missing or malformed session id"
    elif previous is None:
        why = "no previous attempt"
    else:
        wt = settings.worktree_root / previous.worktree
        if wt.is_symlink() or not wt.is_dir():
            why = "previous worktree is missing or not a real directory"
        elif not gitops.branch_exists(repo_root, previous.branch):
            why = "previous branch is missing"
        else:
            evidence = _prior_session_evidence(settings, task.task_id, previous)
            if evidence.is_symlink() or not evidence.is_file():
                why = "previous private evidence is missing or not a regular file"
    if why:
        return "fresh", f"resume unavailable: {why}; fresh attempt"
    return "resume", None


def _invoke_owned_codex(settings: Settings, conn: sqlite3.Connection, task: Task, inv: Invocation):
    tid = task.task_id
    version = codex_version(settings) or "unknown"
    # Codex output is captured outside the worktree, so the worker cannot rewrite it; the
    # copies in runs/<id>/ are installed after Codex exits and are what gets hashed.
    private = private_run_dir(settings, private_dirname(attempt_names(tid, task.attempts)[1]))
    events_private = private / "events.jsonl"
    stderr_private = private / "stderr.log"

    def bind_owner(control: Control) -> None:
        if conn.in_transaction:
            raise RunnerError("supervision ownership must be committed before activation")
        update_attempt(
            conn,
            tid,
            task.attempts,
            supervisor_pid=control.supervisor_pid,
            control_port=control.port,
            control_token=control.token,
            control_path=str(control.completion_path),
        )

    outcome = run_codex(
        inv.args,
        cwd=inv.cwd,
        stdout_path=events_private,
        stderr_path=stderr_private,
        timeout_s=settings.timeout_s,
        env=child_env(os.environ),
        on_start=lambda pid: update_attempt(conn, tid, task.attempts, codex_pid=pid),
        on_owned=bind_owner,
        on_stopped=lambda: update_attempt(conn, tid, task.attempts, control_stopped=1),
    )
    return version, outcome, private, events_private, stderr_private


def _execute(settings: Settings, conn: sqlite3.Connection, task: Task) -> RunResult:
    tid = task.task_id
    previous_rows = [a for a in list_attempts(conn, tid) if a.attempt < task.attempts]
    previous = previous_rows[-1] if previous_rows else None
    mode, note = choose_mode(settings, task, previous, settings.repo_root)
    if mode == "resume":
        assert previous is not None
        wt = settings.worktree_root / previous.worktree
        inputs_commit = gitops.find_commit(wt, f"inputs: {tid}")
        if inputs_commit is None:
            mode, note = "fresh", "resume unavailable: inputs commit missing; fresh attempt"
    if mode == "fresh":
        wt, branch, base = _prepare_worktree(settings, task)
        _generate_inputs(settings, task, wt)
        inputs_commit = gitops.commit_all(wt, f"inputs: {tid}")
    else:
        assert previous is not None and inputs_commit is not None
        branch = previous.branch
        base = gitops.git(["rev-parse", f"{inputs_commit}^"], wt).strip()
        update_attempt(
            conn, tid, task.attempts, mode="resume", branch=branch, worktree=previous.worktree
        )

    template = (wt / "tasks" / task.task_type / "task.md").read_text(encoding="utf-8")
    _checked_run_dir(wt, tid)
    inv = build_invocation(settings, task, template, worktree=wt)
    if mode == "resume":
        inv.prompt = resume_prompt(inv.cwd, tid)
        inv.args = build_resume_args(
            settings,
            session_id=task.session_id,
            schema_path=str(wt / inv.schema_rel),
            output_path=str(wt / inv.output_rel),
            prompt=inv.prompt,
        )
    version, outcome, private, events_private, stderr_private = _invoke_owned_codex(
        settings, conn, task, inv
    )
    _checked_run_dir(wt, tid)
    events_artifact = events_private
    if mode == "resume":
        assert previous is not None
        events_artifact = private / "session.events.jsonl"
        combine_session_events(
            _prior_session_evidence(settings, tid, previous), events_private, events_artifact
        )
    install_copy(events_artifact, wt / inv.events_rel)
    install_copy(stderr_private, wt / inv.stderr_rel)
    summary = parse_events(events_private)
    set_session(conn, tid, summary.session_id)
    status, reason = _exit_status(
        settings, outcome.timed_out, outcome.exit_code, summary.error_message
    )

    gitops.git(["add", "-A"], wt)
    changed = gitops.changed_since(wt, inputs_commit)
    receipt_rel = f"{_run_dir(tid)}/receipt.json"
    tracked = [p for p in gitops.tracked_under(wt, f"{_run_dir(tid)}/") if p != receipt_rel]
    artifacts, unhashable = collect_artifacts(wt, tracked)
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
        "artifacts": artifacts,
        "result_path": inv.output_rel if (wt / inv.output_rel).is_file() else None,
        "base_commit": base,
        "run_branch": branch,
    }
    receipt_path = wt / receipt_rel
    _checked_run_dir(wt, tid)
    prepare_receipt_slot(receipt_path)
    write_receipt(receipt_path, receipt)
    gitops.commit_all(wt, f"run: {tid} {status}")
    reason = final_reason(reason, unhashable, summary.tampered)
    reason = "; ".join(p for p in (note, reason) if p) or None
    return RunResult(tid, status, reason, wt, receipt_path)


def run_task(settings: Settings, conn: sqlite3.Connection, task: Task) -> RunResult:
    """Run a claimed (running) task and move its queue row to its final status."""
    _, dirname = run_names(task.task_id, task.attempts)
    # A BaseException leaves the row running for startup recovery.
    try:
        result = _execute(settings, conn, task)
    except CleanupPendingError as exc:
        reason = f"process cleanup unconfirmed: {exc}; slot retained"
        if note_running_if(conn, task.task_id, pid=task.pid, reason=reason) is None:
            raise RunnerError("task ownership changed while cleanup was pending") from exc
        attempt = latest_attempt(conn, task.task_id)
        wt = settings.worktree_root / (attempt.worktree if attempt else dirname)
        return RunResult(task.task_id, "running", reason, wt, None)
    except Exception as e:  # noqa: BLE001 - every failure becomes the row's reason
        reason = f"runner error: {type(e).__name__}: {e}"
        fail(conn, task.task_id, reason, utc_now())
        return RunResult(task.task_id, "failed", reason, settings.worktree_root / dirname, None)
    # The final transition is deliberately outside the try: if it raises, the error
    # propagates and the row stays `running` for M2 recovery rather than being misreported.
    now = utc_now()
    if result.status == "completed":
        complete(conn, task.task_id, now, reason=result.reason)
    elif result.status == "interrupted":
        if task.attempts >= settings.max_attempts:
            result.status = "failed"
            result.reason = (
                f"attempt {task.attempts} of {settings.max_attempts} interrupted: "
                f"{result.reason or 'interrupted'}"
            )
            fail(conn, task.task_id, result.reason, now)
        else:
            interrupt(conn, task.task_id, result.reason or "interrupted", now)
    else:
        fail(conn, task.task_id, result.reason or "failed", now)
    return result


def run_once(settings: Settings, conn: sqlite3.Connection) -> RunResult | None:
    """Claim the oldest admitted task and run it. None if nothing is claimable."""
    goals = load_goals(settings.repo_root / "goals.yaml")
    task = claim(
        conn,
        pid=os.getpid(),
        ceiling=CEILING,
        now=utc_now(),
        goal_limits={g.id: g.max_concurrent for g in goals.values()},
        max_attempts=settings.max_attempts,
    )
    if task is None:
        return None
    return run_task(settings, conn, task)
