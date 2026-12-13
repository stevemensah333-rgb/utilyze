"""Reproduce a saved verdict on committed evidence in an independent local clone."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from jsonschema import Draft202012Validator

from pilot.clock import utc_now
from pilot.config import Settings, schema_path
from pilot.isolation import sandbox_command
from pilot.naming import attempt_names
from pilot.q4_runtime import runtime_digest
from pilot.queue import get, transaction
from pilot.verify import VerifyError, _read_capped, verifier_version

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


BASELINE_SCHEMA = """
CREATE TABLE IF NOT EXISTS original_verdicts (
 task_id TEXT, attempt INTEGER, task_type TEXT NOT NULL, branch TEXT NOT NULL,
 run_commit TEXT NOT NULL, receipt_json TEXT NOT NULL, verdict_json TEXT NOT NULL,
 evidence_sha256 TEXT NOT NULL, captured_at TEXT NOT NULL, verifier_version TEXT NOT NULL,
 PRIMARY KEY(task_id,attempt,verifier_version)
)
"""


def _ensure_baselines(conn: sqlite3.Connection) -> None:
    """Retain old originals while introducing a separate immutable version epoch."""
    with transaction(conn):
        columns = {r[1] for r in conn.execute("PRAGMA table_info(original_verdicts)")}
        if columns and "verifier_version" not in columns:
            rows = conn.execute(
                "SELECT task_id,attempt,task_type,branch,run_commit,receipt_json,"
                "verdict_json,evidence_sha256,captured_at FROM original_verdicts"
            ).fetchall()
            conn.execute("ALTER TABLE original_verdicts RENAME TO original_verdicts_legacy")
            conn.execute(BASELINE_SCHEMA)
            for row in rows:
                version = json.loads(row[6])["verifier_version"]
                conn.execute(
                    "INSERT INTO original_verdicts VALUES (?,?,?,?,?,?,?,?,?,?)", (*row, version)
                )
            conn.execute("DROP TABLE original_verdicts_legacy")
        else:
            conn.execute(BASELINE_SCHEMA)


def capture_original(
    settings: Settings, conn: sqlite3.Connection, task_id: str, *, attempt: int | None = None
) -> dict:
    """Explicit pre-isolation capture only; never re-evaluate or replace a saved verdict."""
    from pilot.queue import list_attempts

    task = get(conn, task_id)
    number = attempt or task.attempts
    rows = [r for r in list_attempts(conn, task_id) if r.attempt == number]
    branch, dirname = attempt_names(task_id, number)
    if rows:
        branch, dirname = rows[0].branch, rows[0].worktree
    root = settings.worktree_root / dirname
    values = []
    for kind in ("receipt", "verdict"):
        data, error = _read_capped(root, f"runs/{task_id}/{kind}.json", 1024 * 1024)
        try:
            value = json.loads(data) if data else None
            schema = json.loads(schema_path(f"{kind}.schema.json").read_text())
            if value is None or not Draft202012Validator(schema).is_valid(value):
                raise ValueError(error or "invalid schema")
            if value["task_id"] != task_id:
                raise ValueError("wrong task")
            values.append(value)
        except (ValueError, TypeError, RecursionError) as exc:
            raise VerifyError(f"cannot capture original {kind}: {type(exc).__name__}") from exc
    receipt, verdict = values
    if receipt["attempt"] != number or receipt["run_branch"] != branch:
        raise VerifyError("original receipt identity does not match selected attempt")
    commit = _git(["rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}"], settings.repo_root)
    digest = evidence_fingerprint(receipt, verdict)
    _ensure_baselines(conn)
    version = verdict["verifier_version"]
    prior = conn.execute(
        "SELECT evidence_sha256,run_commit FROM original_verdicts "
        "WHERE task_id=? AND attempt=? AND verifier_version=?",
        (task_id, number, version),
    ).fetchone()
    if prior and prior != (digest, commit):
        raise VerifyError("original baseline is immutable; refusing replacement")
    conn.execute(
        "INSERT OR IGNORE INTO original_verdicts VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            task_id,
            number,
            task.task_type,
            branch,
            commit,
            json.dumps(receipt),
            json.dumps(verdict),
            digest,
            utc_now(),
            version,
        ),
    )
    return {
        "task_id": task_id,
        "attempt": number,
        "branch": branch,
        "run_commit": commit,
        "evidence_sha256": digest,
    }


def _fresh_runtime(conn: sqlite3.Connection, task_type: str) -> tuple[Path, str]:
    try:
        runtime = conn.execute("SELECT path,digest FROM verifier_runtime WHERE id=1").fetchone()
    except sqlite3.OperationalError as exc:
        raise VerifyError(
            "prepare trusted runtime and original verdict before fresh verification"
        ) from exc
    if not runtime:
        raise VerifyError("prepare trusted runtime and original verdict before fresh verification")
    trusted = Path(runtime[0])
    if runtime_digest(trusted) != runtime[1]:
        raise VerifyError("trusted verifier runtime fingerprint mismatch")
    expected_version = verifier_version(task_type, root=trusted)
    return trusted, expected_version


def _prepare_fresh_clone(settings: Settings, trusted: Path, commit: str, workspace: Path):
    clone = workspace / "checkout"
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
        workspace,
    )
    _git(["checkout", "--quiet", "--detach", commit], clone)
    bundle = clone / ".q4-trusted-runtime"
    if bundle.exists() or bundle.is_symlink():
        raise VerifyError("reserved verifier path occupied by worker branch")
    shutil.copytree(trusted, bundle)
    scratch = workspace / "scratch"
    scratch.mkdir()
    return clone, bundle, scratch


def _isolated_fresh_verdict(
    settings: Settings,
    identity: dict,
    clone: Path,
    bundle: Path,
    scratch: Path,
    truth,
    truth_problem,
) -> dict:
    values = dataclasses.asdict(settings)
    for key, value in values.items():
        if isinstance(value, Path):
            values[key] = str(value)
    values["repo_root"] = str(clone)
    payload = {
        "settings": values,
        "identity": identity,
        "checkout": str(clone),
        "truth": truth,
        "truth_error": truth_problem if truth is None else None,
    }
    cmd = sandbox_command(
        [
            str(Path(sys.executable).resolve()),
            "-I",
            "-B",
            str(bundle / "pilot/q4_entry.py"),
        ],
        read_roots=[clone, scratch, settings.worker_python.parent.parent],
        write_roots=[clone / "runs" / identity["task_id"], scratch],
        directory=scratch,
        deny_roots=[settings.repo_root, settings.worktree_root, settings.state_dir],
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PILOT_", "FAKE_", "PYTHON"))}
    env.update(TMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch))
    result = subprocess.run(
        cmd,
        cwd=clone,
        env=env,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=settings.verify_timeout_s + 60,
    )
    if result.returncode:
        raise VerifyError(
            f"isolated verifier failed ({result.returncode}): {result.stderr[-2000:]}"
        )
    return json.loads(result.stdout)


def verify_fresh(
    settings: Settings, conn: sqlite3.Connection, task_id: str, *, attempt: int | None = None
) -> dict:
    """Use captured state + clone only. Original run directories are never opened here."""
    task = get(conn, task_id)
    number = attempt or task.attempts
    _ensure_baselines(conn)
    trusted, expected_version = _fresh_runtime(conn, task.task_type)
    row = conn.execute(
        "SELECT task_type,branch,run_commit,receipt_json,verdict_json,evidence_sha256 "
        "FROM original_verdicts WHERE task_id=? AND attempt=? AND verifier_version=?",
        (task_id, number, expected_version),
    ).fetchone()
    if not row:
        raise VerifyError(
            "no original verdict for current verifier_version; re-verify original checkout"
        )
    task_type, branch, commit, receipt_json, original_json, fingerprint = row
    original = json.loads(original_json)
    start = time.monotonic()
    fresh = None
    clone_fingerprint = None
    failure = None
    identity = {"task_id": task_id, "task_type": task_type, "attempt": number, "branch": branch}
    try:
        truth_data, truth_problem = _read_capped(
            settings.state_dir, f"truth/{task_id}.json", 1024 * 1024
        )
        truth = json.loads(truth_data) if truth_data else None
        with tempfile.TemporaryDirectory(prefix="pilot-fresh-") as temporary:
            workspace = Path(temporary).resolve()
            clone, bundle, scratch = _prepare_fresh_clone(settings, trusted, commit, workspace)
            fresh = _isolated_fresh_verdict(
                settings, identity, clone, bundle, scratch, truth, truth_problem
            )
            data, _ = _read_capped(clone, f"runs/{task_id}/receipt.json", 1024 * 1024)
            if data:
                clone_fingerprint = evidence_fingerprint(json.loads(data), fresh)
    except (VerifyError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        failure = str(exc)
    same_version = fresh is not None and fresh.get("verifier_version") == expected_version
    if fresh is not None and not same_version:
        failure = "different verifier_version; verdicts not compared"
    matches = (
        same_version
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
            number,
            branch,
            commit,
            verified_at,
            duration,
            int(matches),
            original_json,
            json.dumps(fresh) if fresh else None,
            failure or ("verdict or committed receipt mismatch" if not matches else None),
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
        "isolated": True,
    }
