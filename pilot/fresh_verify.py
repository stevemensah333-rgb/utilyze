"""Reproduce a saved verdict on committed evidence in an independent local clone."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

from jsonschema import Draft202012Validator

from pilot.clock import utc_now
from pilot.config import Settings, schema_path
from pilot.naming import attempt_names
from pilot.queue import get, latest_attempt, transaction
from pilot.verify import VerifyError, _read_capped, verify_task

AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS fresh_verifications (
 id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, attempt INTEGER NOT NULL,
 branch TEXT NOT NULL, run_commit TEXT, verified_at TEXT NOT NULL,
 duration_s REAL NOT NULL, matches INTEGER NOT NULL,
 original_json TEXT NOT NULL, fresh_json TEXT, error TEXT, evidence_sha256 TEXT
)
"""


def semantic_verdict(verdict: dict) -> dict:
    """Only the observation timestamp is expected to differ."""
    return {k: v for k, v in verdict.items() if k != "verified_at"}


def evidence_fingerprint(receipt: dict, verdict: dict) -> str:
    value = {"receipt": receipt, "verdict": semantic_verdict(verdict)}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def _git(args: list[str], cwd: Path) -> str:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    try:
        result = subprocess.run(
            ["git", "-c", f"core.hooksPath={os.devnull}", *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VerifyError(f"fresh clone git failed: {exc}") from exc
    if result.returncode:
        raise VerifyError(f"fresh clone git {args[0]}: {result.stderr.strip()}")
    return result.stdout.strip()


def verify_fresh(settings: Settings, conn: sqlite3.Connection, task_id: str) -> dict:
    task = get(conn, task_id)
    if task.status not in ("accepted", "verify_rejected"):
        raise VerifyError("fresh clone requires an original verdict; verify the task first")
    attempt = latest_attempt(conn, task_id)
    branch, dirname = attempt_names(task_id, 1)
    if attempt:
        branch, dirname = attempt.branch, attempt.worktree
    original_root = settings.worktree_root / dirname
    data, error = _read_capped(original_root, f"runs/{task_id}/verdict.json", 1024 * 1024)
    try:
        original = json.loads(data) if data is not None else None
        schema = json.loads(schema_path("verdict.schema.json").read_text())
        if original is None or not Draft202012Validator(schema).is_valid(original):
            raise ValueError(error or "invalid schema")
        if original["task_id"] != task_id:
            raise ValueError("wrong task id")
        if original["verdict"] != ("ACCEPTED" if task.status == "accepted" else "REJECTED"):
            raise ValueError("does not match queue verdict")
    except (ValueError, TypeError, RecursionError) as exc:
        raise VerifyError(f"cannot read original verdict: {exc}") from exc
    data, error = _read_capped(original_root, f"runs/{task_id}/receipt.json", 1024 * 1024)
    try:
        receipt = json.loads(data) if data is not None else None
        schema = json.loads(schema_path("receipt.schema.json").read_text())
        if receipt is None or not Draft202012Validator(schema).is_valid(receipt):
            raise ValueError(error or "invalid schema")
        if receipt["task_id"] != task_id or receipt["attempt"] != task.attempts:
            raise ValueError("wrong task or attempt")
    except (ValueError, TypeError, RecursionError) as exc:
        raise VerifyError(f"cannot read original receipt: {exc}") from exc
    fingerprint = evidence_fingerprint(receipt, original)
    start = time.monotonic()
    fresh = None
    clone_fingerprint = None
    commit = None
    failure = None
    comparison_error = "verdict or committed receipt mismatch"
    try:
        commit = _git(
            ["rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}"], settings.repo_root
        )
        with tempfile.TemporaryDirectory(prefix="pilot-fresh-") as temporary:
            clone = Path(temporary) / "checkout"
            _git(
                [
                    "clone",
                    "--quiet",
                    "--no-local",
                    "--no-hardlinks",
                    "--no-checkout",
                    "--",
                    str(settings.repo_root),
                    str(clone),
                ],
                Path(temporary),
            )
            clone = clone.resolve()
            _git(["checkout", "--quiet", "--detach", commit], clone)
            fresh = verify_task(settings, conn, task_id, clone, record=False)
            clone_data, _ = _read_capped(clone, f"runs/{task_id}/receipt.json", 1024 * 1024)
            try:
                clone_receipt = json.loads(clone_data) if clone_data is not None else None
                if isinstance(clone_receipt, dict):
                    clone_fingerprint = evidence_fingerprint(clone_receipt, fresh)
            except (ValueError, TypeError, RecursionError) as exc:
                comparison_error = f"cannot parse committed receipt: {type(exc).__name__}"
    except VerifyError as exc:
        failure = str(exc)
    matches = (
        fresh is not None
        and semantic_verdict(original) == semantic_verdict(fresh)
        and fingerprint == clone_fingerprint
    )
    duration = time.monotonic() - start
    verified_at = utc_now()
    with transaction(conn):
        conn.execute(AUDIT_SCHEMA)
        columns = {r[1] for r in conn.execute("PRAGMA table_info(fresh_verifications)")}
        if "evidence_sha256" not in columns:
            conn.execute("ALTER TABLE fresh_verifications ADD COLUMN evidence_sha256 TEXT")
    conn.execute(
        "INSERT INTO fresh_verifications "
        "(task_id,attempt,branch,run_commit,verified_at,duration_s,matches,original_json,"
        "fresh_json,error,evidence_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            task_id,
            task.attempts,
            branch,
            commit,
            verified_at,
            duration,
            int(matches),
            json.dumps(original),
            json.dumps(fresh) if fresh else None,
            failure or (comparison_error if not matches else None),
            fingerprint,
        ),
    )
    if failure:
        raise VerifyError(failure)
    return {
        "original": original,
        "fresh": fresh,
        "matches": matches,
        "run_commit": commit,
        "duration_s": duration,
        "verified_at": verified_at,
    }
