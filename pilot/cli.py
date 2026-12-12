from __future__ import annotations

import argparse
import dataclasses
import json
import math
import re
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path

from pilot.admit import TaskRequest, admit
from pilot.clock import utc_now
from pilot.codex_client import SESSION_ID_RE, build_resume_args
from pilot.config import CEILING, ConfigError, Settings, load_settings, task_dir
from pilot.dashboard import write_dashboard
from pilot.fresh_verify import capture_original, verify_fresh
from pilot.goals import GoalsError, load_goals
from pilot.q4_runtime import prepare_runtime
from pilot.queue import QueueError, Task, connect, list_attempts, list_tasks, next_task_id, submit
from pilot.reporting import write_report
from pilot.runner import RunnerError, build_invocation, resume_prompt, run_once
from pilot.verify import VerifyError, verify_task
from pilot.worker_env import setup_worker_env
from pilot.workers import recover_and_report, run_workers, worker_loop

EXPECTED_ERRORS = (GoalsError, QueueError, ConfigError, VerifyError, RunnerError)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # usage errors exit 2, like every other CLI error
        self.print_usage(sys.stderr)
        self.exit(2, f"pilot: error: {message}\n")


def _seed(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"seed must be an integer >= 0, got {text!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"seed must be an integer >= 0, got {text!r}")
    return value


_TASK_ID = re.compile(r"[A-Za-z0-9_-]+")


def _task_id(text: str) -> str:
    """A task id names a directory and a branch: letters, digits, '_' and '-' only."""
    if not _TASK_ID.fullmatch(text):
        raise argparse.ArgumentTypeError(f"task id must match ^[A-Za-z0-9_-]+$, got {text!r}")
    return text


def _cost(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"cost must be a number, got {text!r}") from None
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"cost must be finite, got {text!r}")
    return value


def cmd_submit(args: argparse.Namespace, settings: Settings) -> int:
    goals = load_goals(settings.repo_root / "goals.yaml")
    req = TaskRequest(args.goal, args.type, {"seed": args.seed}, args.incremental_cost_usd)
    decision = admit(req, goals, CEILING)
    conn = connect(settings.db_path)
    try:
        # Not an admission rule (spec 5.2): two runs of one seed would share their data through
        # the repo's git object store, so a later run could read an earlier run's inputs.
        for prior in list_tasks(conn):
            if prior.task_type == args.type and prior.params.get("seed") == args.seed:
                print(
                    f"pilot: error: seed {args.seed} already used for {args.type} "
                    f"(task {prior.task_id})",
                    file=sys.stderr,
                )
                return 2
        task_id = args.task_id or next_task_id(conn, args.type)
        task = submit(conn, task_id, req, decision, utc_now())
    finally:
        conn.close()
    if decision.admitted:
        print(f"{task.task_id} admitted")
        return 0
    print(f"{task.task_id} rejected: {task.reason}")
    return 1


def cmd_run(args: argparse.Namespace, settings: Settings) -> int:
    if args.workers is not None:
        return run_workers(settings, args.workers)
    if args.worker:
        return worker_loop(settings)
    conn = connect(settings.db_path)
    try:
        recovery_ok = recover_and_report(settings, conn)
        result = run_once(settings, conn)
    finally:
        conn.close()
    if result is None:
        print("no admitted tasks")
        return 0 if recovery_ok else 1
    print(f"{result.task_id} {result.status}" + (f" {result.reason}" if result.reason else ""))
    return 0 if recovery_ok and result.status == "completed" else 1


def _slot(value: int | None) -> str:
    return "-" if value is None else str(value)


def cmd_status(args: argparse.Namespace, settings: Settings) -> int:
    conn = connect(settings.db_path)
    try:
        tasks = list_attempts(conn) if args.runs else list_tasks(conn)
    finally:
        conn.close()
    if args.json:
        data = [dataclasses.asdict(t) for t in tasks]
        if args.runs:
            for row in data:
                row.pop("control_token", None)
        print(json.dumps(data, indent=2))
        return 0
    if args.runs:
        columns = (
            "task_id",
            "attempt",
            "mode",
            "slot",
            "worker_pid",
            "codex_pid",
            "claimed_at",
            "finished_at",
            "outcome",
        )
        print("  ".join(columns))
        for row in tasks:
            print(
                "  ".join(
                    "-" if (value := getattr(row, c)) is None else str(value) for c in columns
                )
            )
        return 0
    print("task_id  status  attempts  slot  reason")
    for t in tasks:
        print(f"{t.task_id}  {t.status}  {t.attempts}  {_slot(t.slot)}  {t.reason or ''}".rstrip())
    return 0


def cmd_verify(args: argparse.Namespace, settings: Settings) -> int:
    checkout = Path(args.checkout) if args.checkout else None
    conn = connect(settings.db_path)
    try:
        if args.fresh_clone:
            result = verify_fresh(settings, conn, args.task_id, attempt=args.attempt)
            verdict = result["fresh"]
            print(f"{args.task_id} fresh-clone {'MATCH' if result['matches'] else 'MISMATCH'}")
            print(f"  prepared verifier_version: {verdict['verifier_version']}")
            print("  Snapshot comparison; re-verify original after verifier/checker updates.")
            if not result["matches"]:
                print("  fresh verdict or committed receipt differs from the saved original")
                return 1
        else:
            if checkout is None:
                prepare_runtime(settings, conn)
            verdict = verify_task(settings, conn, args.task_id, checkout)
            if checkout is None:
                capture_original(settings, conn, args.task_id)
    finally:
        conn.close()
    print(f"{args.task_id} {verdict['verdict']}")
    for reason in verdict["reasons"]:
        print(f"  {reason}")
    return 0 if verdict["verdict"] == "ACCEPTED" else 1


def cmd_dry_run(args: argparse.Namespace, settings: Settings) -> int:
    """Show what a run would execute. Touches no database, state dir or worktree."""
    task = Task(
        task_id="logistic_fit-DRYRUN",
        goal_id="G1",
        task_type="logistic_fit",
        params={"seed": args.seed},
        status="running",
        reason=None,
        attempts=1,
        slot=None,
        pid=None,
        session_id=None,
        created_at=utc_now(),
        claimed_at=None,
        finished_at=None,
    )
    template = (task_dir("logistic_fit") / "task.md").read_text(encoding="utf-8")
    inv = build_invocation(settings, task, template)
    extra = {}
    if args.resume is not None:
        inv.args = build_resume_args(
            settings,
            session_id=args.resume,
            schema_path=str(inv.cwd.parents[1] / inv.schema_rel),
            output_path=str(inv.cwd.parents[1] / inv.output_rel),
            prompt=resume_prompt(inv.cwd, task.task_id),
        )
        extra["mode"] = "resume"
    print(
        json.dumps(
            {
                "cwd": str(inv.cwd),
                "argv": inv.args,
                "stdin": "DEVNULL",
                "timeout_s": settings.timeout_s,
                "env_removed": ["PILOT_*"],
                **extra,
            },
            indent=2,
        )
    )
    return 0


def cmd_setup_worker_env(args: argparse.Namespace, settings: Settings) -> int:
    return setup_worker_env(settings)


def _interventions(value: str) -> tuple[str, int]:
    match = re.fullmatch(r"([A-Za-z0-9_-]+)=(0|[1-9][0-9]*)", value)
    if not match:
        raise argparse.ArgumentTypeError("use TASK_ID=COUNT with a nonnegative integer count")
    return match[1], int(match[2])


def cmd_report(args: argparse.Namespace, settings: Settings) -> int:
    path = write_report(
        settings, human_interventions=dict(args.human_interventions), usage_notes=args.usage_note
    )
    print(path)
    return 0


def cmd_dashboard(args: argparse.Namespace, settings: Settings) -> int:
    print(write_dashboard(settings))
    return 0


def _session_id(text: str) -> str:
    if not SESSION_ID_RE.fullmatch(text):
        raise argparse.ArgumentTypeError("session id must be a UUID")
    return text


def build_parser() -> argparse.ArgumentParser:
    """One subparser per command; add new commands here (e.g. setup-worker-env)."""
    parser = _Parser(prog="pilot", description="Pilot 0 orchestrator")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)

    p = sub.add_parser("submit", help="submit a task for admission")
    p.add_argument("--goal", required=True)
    p.add_argument("--type", required=True)
    p.add_argument("--seed", type=_seed, required=True)
    p.add_argument("--incremental-cost-usd", type=_cost, default=0.0)
    p.add_argument("--task-id", type=_task_id)
    p.set_defaults(func=cmd_submit)

    p = sub.add_parser("run", help="run the next admitted task")
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--once", action="store_true")
    modes.add_argument("--workers", type=int)
    modes.add_argument("--worker", action="store_true", help="internal: one worker loop")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("status", help="list tasks")
    p.add_argument("--json", action="store_true")
    p.add_argument("--runs", action="store_true", help="list every attempt")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("verify", help="verify a completed run")
    p.add_argument("task_id")
    checkout = p.add_mutually_exclusive_group()
    checkout.add_argument("--checkout")
    checkout.add_argument("--fresh-clone", action="store_true")
    p.add_argument("--attempt", type=int, help="captured historical attempt for --fresh-clone")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("dry-run", help="print the codex invocation without running it")
    p.add_argument("--seed", type=_seed, default=0)
    p.add_argument("--resume", type=_session_id)
    p.set_defaults(func=cmd_dry_run)

    p = sub.add_parser("setup-worker-env", help="create the worker virtualenv")
    p.set_defaults(func=cmd_setup_worker_env)

    p = sub.add_parser("report", help="write reports/qualification.md from saved evidence")
    p.add_argument("--human-interventions", action="append", type=_interventions, default=[])
    p.add_argument("--usage-note", action="append", default=[])
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("dashboard", help="write the offline reports/dashboard.html snapshot")
    p.set_defaults(func=cmd_dashboard)

    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        if args.command == "verify" and args.attempt is not None:
            if not args.fresh_clone or args.attempt < 1:
                parser.error("--attempt requires --fresh-clone and a positive attempt number")
        if args.command == "run" and args.workers is not None and not 1 <= args.workers <= CEILING:
            parser.error("--workers must be between 1 and 2")
    except SystemExit as exc:  # --help exits 0, usage errors exit 2
        return exc.code if isinstance(exc.code, int) else 2
    func: Callable[[argparse.Namespace, Settings], int] = args.func
    try:
        return func(args, load_settings())
    except (*EXPECTED_ERRORS, OSError, sqlite3.Error) as exc:
        print(f"pilot: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
