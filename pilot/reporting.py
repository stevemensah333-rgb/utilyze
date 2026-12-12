"""Read-only evidence snapshots and a Markdown qualification report. Never runs worker code."""

from __future__ import annotations

import base64
import html
import json
import math
import os
import re
import sqlite3
import tempfile
from collections import Counter
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from pilot.clock import utc_now
from pilot.config import Settings, schema_path
from pilot.fresh_verify import evidence_fingerprint
from pilot.verify import _read_capped, verifier_version

CAP = 1024 * 1024


def redact_text(text: str, markers: tuple[str, ...] = ()) -> str:
    for marker in markers:
        text = text.replace(marker, "[REDACTED_SECRET]")
    home = Path.home()
    for spelling in sorted({str(home), home.as_posix()}, key=len, reverse=True):
        text = text.replace(spelling, "<home>")
    text = re.sub(r"(?i)\\\\[^/\\]+[/\\]+Users[/\\]+[^/\\\r\n\"'<>]+", "<home>", text)
    text = re.sub(r"(?i)[A-Z]:[/\\]+Users[/\\]+[^/\\\r\n\"'<>]+", "<home>", text)
    text = re.sub(r"(?i)[/\\]+(?:Users|home)[/\\]+[^/\\\r\n\"'<>]+", "<home>", text)
    for spelling in ("${HOME}", "$HOME", "%USERPROFILE%"):
        text = text.replace(spelling, "<home>")
    return re.sub(r"~[/\\]", "<home>/", text)


def redact(value: Any, markers: tuple[str, ...] = ()) -> Any:
    if isinstance(value, str):
        return redact_text(value, markers)
    if isinstance(value, dict):
        return {redact_text(str(k), markers): redact(v, markers) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, markers) for v in value]
    return value


def secret_markers(settings: Settings) -> tuple[str, ...]:
    data, error = _read_capped(settings.state_dir, "secret.key", 33)
    if data is None:
        if error == "missing":
            return ()
        raise OSError("cannot safely read the export privacy key")
    if len(data) != 32:
        raise OSError("invalid export privacy key length")
    forms = {
        data.hex(),
        data.hex().upper(),
        base64.b64encode(data).decode(),
        base64.urlsafe_b64encode(data).decode(),
        repr(data),
    }
    forms.update(value.rstrip("=") for value in tuple(forms))
    text = data.decode("latin-1")
    forms.update((text, json.dumps(text)[1:-1]))
    try:
        text = data.decode("utf-8")
        forms.update((text, json.dumps(text)[1:-1]))
    except UnicodeError:
        forms.add(json.dumps(data.decode("latin-1"))[1:-1])
    return tuple(sorted(forms, key=len, reverse=True))


def _json(root: Path, rel: str, warnings: list[str], *, optional: bool = False) -> dict | None:
    data, error = _read_capped(root, rel, CAP)
    if data is None:
        if not optional or (root / rel).exists() or (root / rel).is_symlink():
            warnings.append(f"{rel}: {error}")
        return None
    try:
        value = json.loads(
            data, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value))
        )
        if not isinstance(value, dict):
            raise ValueError("not an object")
        kind = Path(rel).name.removesuffix(".json")
        if kind in ("receipt", "verdict"):
            schema = json.loads(schema_path(f"{kind}.schema.json").read_text())
            if not Draft202012Validator(schema).is_valid(value):
                raise ValueError("invalid schema")
        return value
    except (ValueError, TypeError, RecursionError) as exc:
        warnings.append(f"{rel}: invalid JSON ({type(exc).__name__})")
        return None


def _number(value: Any) -> int | float | None:
    try:
        return (
            value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None
        )
    except OverflowError:
        return None


def _span(start: str | None, end: str | None) -> float | None:
    try:
        value = (
            datetime.fromisoformat(end.replace("Z", "+00:00"))
            - datetime.fromisoformat(start.replace("Z", "+00:00"))
        ).total_seconds()
        return value if value >= 0 else None
    except (ValueError, AttributeError, TypeError):
        return None


def _reports(settings: Settings, warnings: list[str]) -> list[dict]:
    reports = []
    for path in sorted((settings.repo_root / "reports").glob("q[1-4]*.md")):
        data, error = _read_capped(settings.repo_root, f"reports/{path.name}", CAP)
        if data is None:
            warnings.append(f"{path.name}: {error}")
            continue
        try:
            reports.append({"name": path.name, "text": data.decode("utf-8")})
        except UnicodeError:
            warnings.append(f"{path.name}: invalid UTF-8")
    return reports


def _qualification(reports: list[dict], audits: list[dict], runs: list[dict] | None = None) -> dict:
    result = {f"Q{i}": {"status": "NOT RUN", "source": "no recorded result"} for i in range(1, 5)}
    for report in reports:
        if not re.fullmatch(r"q[1-4]\.md", report["name"]):
            continue
        fence = None
        for line in report["text"].splitlines():
            marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
            if marker:
                if fence is None:
                    fence = marker[1]
                elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                    fence = None
                continue
            if fence:
                continue
            match = re.match(r"^\*\*Result:\s*(Q[1-4])\s+(NOT PASSED|PASSED|FAILED)\b", line, re.I)
            if match and report["name"] == match[1].lower() + ".md":
                result[match[1].upper()] = {
                    "status": "PASSED" if match[2].upper() == "PASSED" else "FAILED",
                    "source": report["name"],
                }
    audits = [a for a in audits if a.get("epoch", "current") == "current"]
    # One round must cover every current saved verdict, not merely one task.
    required = {
        (
            r["task_id"],
            r["attempt"],
            r.get("evidence_sha256")
            if not r.get("expected_verifier_version")
            or (r.get("verdict") or {}).get("verifier_version") == r["expected_verifier_version"]
            else None,
            r.get("branch"),
        )
        for r in (runs or [])
        if r["status"] in ("completed", "accepted", "verify_rejected")
    }
    result["Q4"] = {"status": "NOT RUN", "source": "no current fresh-clone evidence"}
    if audits and required:
        remaining = set(required)
        rounds = 0
        failed = False
        current_tasks = {key[0] for key in required}
        for audit in reversed(audits):
            if audit["task_id"] not in current_tasks:
                continue
            identity = (
                audit["task_id"],
                audit["attempt"],
                audit.get("evidence_sha256"),
                audit.get("branch"),
            )
            if identity not in required or not identity[2]:
                break
            if audit["matches"] != 1:
                failed = True
                break
            if not re.fullmatch(r"[0-9a-f]{40}", audit.get("run_commit") or ""):
                break
            remaining.discard(identity)
            if not remaining:
                rounds += 1
                remaining = set(required)
        result["Q4"] = {
            "status": "PASSED" if rounds >= 3 else ("FAILED" if failed else "INCOMPLETE"),
            "source": f"fresh-clone audit: {rounds}/3 complete rounds covering "
            f"{len(required)} current verdicts",
        }
    return result


def observed_overlaps(rows: list[dict], *, execution: bool = False) -> list[dict]:
    intervals = []
    for row in rows:
        evidence = (row.get("receipt") or {}) if execution else row
        start_key = "started_at" if execution else "claimed_at"
        try:
            start = datetime.fromisoformat(evidence[start_key].replace("Z", "+00:00"))
            end = datetime.fromisoformat(evidence["finished_at"].replace("Z", "+00:00"))
            if start.tzinfo is None or end.tzinfo is None or end < start:
                continue
            intervals.append((row, start, end))
        except (KeyError, TypeError, AttributeError, ValueError):
            continue
    overlaps = []
    for index, (a, start_a, end_a) in enumerate(intervals):
        for b, start_b, end_b in intervals[index + 1 :]:
            if (
                a["task_id"] == b["task_id"]
                or not a["slot"]
                or not b["slot"]
                or a["slot"] == b["slot"]
            ):
                continue
            seconds = (min(end_a, end_b) - max(start_a, start_b)).total_seconds()
            if seconds > 0:
                overlaps.append({"tasks": [a["task_id"], b["task_id"]], "seconds": seconds})
    return overlaps


def collect_snapshot(settings: Settings) -> dict:
    markers = secret_markers(settings)
    warnings: list[str] = []
    tasks, attempts, audits = [], [], []
    if settings.db_path.exists():
        with sqlite3.connect(settings.db_path.as_uri() + "?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            tables = {
                r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if "tasks" in tables:
                tasks = [
                    dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY created_at,task_id")
                ]
            if "runs" in tables:
                attempts = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT task_id,attempt,mode,branch,worktree,slot,worker_pid,codex_pid,"
                        "claimed_at,finished_at,outcome FROM runs ORDER BY task_id,attempt"
                    )
                ]
            if "fresh_verifications" in tables:
                columns = {r[1] for r in conn.execute("PRAGMA table_info(fresh_verifications)")}
                fingerprint = "evidence_sha256" if "evidence_sha256" in columns else "NULL"
                audits = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT id,task_id,attempt,branch,run_commit,verified_at,"
                        "duration_s,matches,error,original_json,"
                        + fingerprint
                        + " AS evidence_sha256 FROM fresh_verifications ORDER BY id"
                    )
                ]
    rows = []
    for task in tasks:
        task_id = task["task_id"]
        history = [a for a in attempts if a["task_id"] == task_id]
        if not history:
            history = [
                {
                    "task_id": task_id,
                    "attempt": task["attempts"],
                    "mode": "legacy",
                    "branch": f"run/{task_id}",
                    "worktree": task_id,
                    "slot": task["slot"],
                    "worker_pid": task["pid"],
                    "codex_pid": None,
                    "claimed_at": task["claimed_at"],
                    "finished_at": task["finished_at"],
                    "outcome": task["status"],
                }
            ]
        for attempt in history:
            row = {
                **attempt,
                "status": task["status"]
                if attempt["attempt"] == task["attempts"]
                else (attempt["outcome"] or "running"),
                "reason": task.get("reason"),
                "receipt": None,
                "verdict": None,
            }
            expected_version = None
            if re.fullmatch(r"[A-Za-z0-9_-]+", task["task_type"]):
                try:
                    expected_version = verifier_version(task["task_type"])
                except OSError:
                    warnings.append(f"{task_id}: verifier code unavailable")
            row["expected_verifier_version"] = expected_version
            name = attempt["worktree"]
            valid = (
                re.fullmatch(r"[A-Za-z0-9_-]+", task_id)
                and isinstance(name, str)
                and re.fullmatch(r"[A-Za-z0-9_.-]+", name)
                and name not in (".", "..")
            )
            if valid and attempt["attempt"]:
                root = settings.worktree_root / name
                receipt = _json(root, f"runs/{task_id}/receipt.json", warnings)
                if (
                    receipt
                    and receipt.get("task_id") == task_id
                    and receipt.get("attempt") == attempt["attempt"]
                ):
                    row["receipt"] = receipt
                    verdict = _json(root, f"runs/{task_id}/verdict.json", warnings, optional=True)
                    if verdict and verdict.get("task_id") == task_id:
                        row["verdict"] = verdict
                elif receipt:
                    warnings.append(
                        f"{task_id} attempt {attempt['attempt']}: receipt identity mismatch"
                    )
            elif not valid:
                warnings.append(f"{task_id}: unsafe evidence directory name; not read")
            receipt = row["receipt"] or {}
            usage = receipt.get("usage") if isinstance(receipt.get("usage"), dict) else {}
            row.update(
                duration_s=_number(receipt.get("duration_s")),
                wall_duration_s=_span(receipt.get("started_at"), receipt.get("finished_at")),
                input_tokens=_number(usage.get("input_tokens")),
                output_tokens=_number(usage.get("output_tokens")),
                model=receipt.get("model"),
                evidence_sha256=(
                    evidence_fingerprint(receipt, row["verdict"])
                    if receipt and row["verdict"]
                    else None
                ),
            )
            rows.append(row)
    current_versions = {r["expected_verifier_version"] for r in rows}
    for audit in audits:
        try:
            version = json.loads(audit.pop("original_json"))["verifier_version"]
        except (ValueError, TypeError, KeyError, RecursionError):
            version = None
        audit["verifier_version"] = version
        audit["epoch"] = "current" if version and version in current_versions else "historical"
    reports = _reports(settings, warnings)
    overlaps = observed_overlaps(rows)
    retries = []
    for a, b in pairwise(rows):
        if a["task_id"] == b["task_id"] and b["attempt"] > a["attempt"]:
            retries.append(
                {"task_id": a["task_id"], "seconds": _span(a["finished_at"], b["claimed_at"])}
            )
    counts = dict(Counter(t["status"] for t in tasks))
    return redact(
        {
            "generated_at": utc_now(),
            "tasks": tasks,
            "runs": rows,
            "counts": counts,
            "accepted_rate": counts.get("accepted", 0) / len(tasks) if tasks else None,
            "qualifications": _qualification(reports, audits, rows),
            "manual_reports": reports,
            "fresh_verifications": audits,
            "overlaps": overlaps,
            "execution_overlaps": observed_overlaps(rows, execution=True),
            "retry_delays": retries,
            "warnings": warnings,
        },
        markers,
    )


def cell(value: Any) -> str:
    if value is None:
        return "not recorded"
    return (
        html.escape(str(value), quote=False)
        .replace("|", "\\|")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def write_output(settings: Settings, filename: str, text: str) -> Path:
    """Replace the output atomically, never write through an existing output symlink."""
    directory = settings.repo_root / "reports"
    if directory.is_symlink():
        raise OSError("reports must be a real directory, not a symlink")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    fd, temporary = tempfile.mkstemp(prefix=".report-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return path


def write_report(
    settings: Settings,
    *,
    human_interventions: dict[str, int] | None = None,
    usage_notes: list[str] | None = None,
) -> Path:
    snapshot = collect_snapshot(settings)
    markers = secret_markers(settings)
    lines = [
        "# Pilot 0 qualification report",
        "",
        f"Generated: {snapshot['generated_at']}",
        "",
        "Qualification status comes from explicit manual results and fresh-clone audit records. "
        "Observed overlaps alone do not qualify Q2. Missing evidence is not a pass.",
        "",
        "## Per-test metrics",
        "",
        "| Test | Result | Evidence |",
        "| --- | --- | --- |",
    ]
    for key, value in snapshot["qualifications"].items():
        lines.append(f"| {key} | {value['status']} | {cell(value['source'])} |")
    lines += [
        "",
        "Q2 observed attempt interval overlaps (seconds): " + cell(snapshot["overlaps"] or None),
        "Q2 observed receipt execution overlaps (seconds): "
        + cell(snapshot["execution_overlaps"] or None),
        "Q3 recovery detection latency: not recorded. Recovery-to-retry delays (seconds): "
        + cell(snapshot["retry_delays"] or None),
        "",
        "Q4 fresh-clone checks: " + str(len(snapshot["fresh_verifications"])),
        "",
        "| Task | Attempt | Verifier version | Epoch | Match | Clone commit | Duration s | Error |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for a in snapshot["fresh_verifications"]:
        lines.append(
            "| "
            + " | ".join(
                cell(a[k])
                for k in (
                    "task_id",
                    "attempt",
                    "verifier_version",
                    "epoch",
                    "matches",
                    "run_commit",
                    "duration_s",
                    "error",
                )
            )
            + " |"
        )
    lines += [
        "",
        "## Per-run metrics",
        "",
        "| Task | Attempt | Slot | Status | Verdict | Duration s | Wall s | Input tokens | "
        "Output tokens | Model | Human interventions (task total, manual) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in snapshot["runs"]:
        values = [
            r["task_id"],
            r["attempt"],
            r["slot"],
            r["status"],
            (r["verdict"] or {}).get("verdict"),
            r["duration_s"],
            r["wall_duration_s"],
            r["input_tokens"],
            r["output_tokens"],
            r["model"],
            (human_interventions or {}).get(r["task_id"]),
        ]
        lines.append("| " + " | ".join(cell(v) for v in values) + " |")
    lines += [
        "",
        "Accepted rate (accepted / all tasks): " + cell(snapshot["accepted_rate"]),
        "",
        "## Usage and manual evidence",
        "",
        "Dashboard allowance changes include operator usage on the same login; "
        "receipt token counts cover workers only.",
    ]
    lines.extend(redact_text(n, markers) for n in (usage_notes or []))
    for report in snapshot["manual_reports"]:
        lines += ["", f"### {report['name']}", "", "````text", report["text"], "````"]
    lines += ["", "## Evidence warnings", ""] + [cell(w) for w in snapshot["warnings"]]
    return write_output(
        settings, "qualification.md", redact_text("\n".join(lines).rstrip() + "\n", markers)
    )
