"""Run every fake Codex mode through the CLI; write a deterministic evidence snapshot.

Usage: uv run python scripts/golden.py OUTPUT.json
Only disposable repositories and fake Codex are used. A fixed test secret makes inputs
repeatable. Normalization replaces times, durations, machine/temp paths, hostnames,
PIDs, session UUIDs, process credentials and commit/source fingerprints. Artifact and
prompt hashes are recomputed from normalized content, so substantive changes remain
visible. Verification runs on the original bytes, before any normalization.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TID = "logistic_fit-0001"
MODES = (
    "success",
    "wrong_answer",
    "blocked",
    "early_blocked",
    "fail",
    "hang",
    "escape",
    "symlink_escape",
    "peek",
    "scrub_events",
    "hostile_test",
    "model_error",
    "relative_source_writes",
    "absolute_root_source_writes",
    "literal_cwd",
    "prescribed_fit",
    "relative_import",
)


def command(argv: list[str], env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        env=env,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )


def cli(env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return command([sys.executable, "-m", "pilot.cli", *args], env, ROOT)


class Normalizer:
    def __init__(self, directory: Path):
        self.paths = sorted(
            [
                (str(directory), "<TEMP>"),
                (str(ROOT), "<CODE_ROOT>"),
                (sys.executable, "<PYTHON>"),
                (str(Path(sys.executable).resolve()), "<PYTHON>"),
            ],
            key=lambda pair: len(pair[0]),
            reverse=True,
        )

    def text(self, value: str) -> str:
        for old, new in self.paths:
            value = value.replace(old, new)
        value = value.replace(socket.gethostname(), "<HOST>")
        value = re.sub(
            r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", "<SESSION>", value
        )
        value = re.sub(r"\b\d{4}-\d\d-\d\dT[\d:.]+Z", "<TIME>", value)
        value = re.sub(r"\b\d+(?:\.\d+)?s\b", "<DURATION>", value)
        value = re.sub(r"(\d+\.\d+\.\d+)\+[0-9a-f]{16}\b", r"\1+<SOURCE_HASH>", value)
        return value

    def value(self, value, key: str = ""):
        if value is None:
            return None
        if key in {"pid", "worker_pid", "codex_pid", "supervisor_pid"}:
            return "<PID>"
        if key == "control_port":
            return "<PORT>"
        if key == "control_token":
            return "<TOKEN>"
        if key == "control_path":
            return "<COMPLETION_PATH>"
        if key in {"base_commit", "run_commit"}:
            return "<COMMIT>"
        if key == "duration_s":
            return "<DURATION>"
        if isinstance(value, dict):
            return {k: self.value(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.value(v) for v in value]
        return self.text(value) if isinstance(value, str) else value

    def content(self, data: bytes) -> bytes:
        text = data.decode("utf-8")
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            lines = text.splitlines()
            try:
                values = [json.loads(line) for line in lines]
            except json.JSONDecodeError:
                return self.text(text).encode()
            return ("\n".join(json.dumps(self.value(v), sort_keys=True) for v in values)).encode()
        return json.dumps(self.value(value), sort_keys=True).encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(directory: Path, mode: str) -> tuple[Path, dict[str, str]]:
    repo = directory / "repo"
    repo.mkdir()
    for name in ("AGENTS.md", "goals.yaml", ".gitignore", "schemas", "tasks"):
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, repo / name)
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("PILOT_", "FAKE_CODEX_", "GIT_"))
    }
    env.update(
        PILOT_REPO_ROOT=str(repo),
        PILOT_STATE_DIR=str(directory / "state"),
        PILOT_WORKTREE_ROOT=str(directory / "worktrees"),
        PILOT_WORKER_VENV=str(directory / "venv"),
        PILOT_WORKER_PYTHON=sys.executable,
        PILOT_CODEX_CMD=json.dumps([sys.executable, str(ROOT / "tests/fakes/fake_codex.py")]),
        PILOT_TIMEOUT_S="3" if mode == "hang" else "60",
        FAKE_CODEX_MODE=mode,
        FAKE_CODEX_ARGV_LOG=str(directory / "argv.json"),
        FAKE_CODEX_PEEK_PATH=str(directory / "state/truth" / f"{TID}.json"),
        GIT_CONFIG_COUNT="3",
        GIT_CONFIG_KEY_0="user.name",
        GIT_CONFIG_VALUE_0="golden",
        GIT_CONFIG_KEY_1="user.email",
        GIT_CONFIG_VALUE_1="golden@localhost",
        GIT_CONFIG_KEY_2="commit.gpgsign",
        GIT_CONFIG_VALUE_2="false",
    )
    run_dir = directory / "worktrees" / TID / "runs" / TID
    env["FAKE_CODEX_HOSTILE_TARGETS"] = json.dumps(
        {
            "truth": env["FAKE_CODEX_PEEK_PATH"],
            "events": str(run_dir / "events.jsonl"),
            "verdict": str(run_dir / "verdict.json"),
            "db": str(directory / "state/pilot.sqlite3"),
            "task_id": TID,
            "marker": str(directory / "late-marker"),
            "link_target": str(directory / "link-target"),
        }
    )
    (directory / "state").mkdir()
    (directory / "state/secret.key").write_bytes(bytes(range(32)))
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "golden inputs"]):
        result = command(["git", *args], env, repo)
        if result.returncode:
            raise RuntimeError(result.stderr)
    return run_dir, env


def run_mode(directory: Path, mode: str) -> dict:
    run_dir, env = prepare(directory, mode)
    normalize = Normalizer(directory)
    submitted = cli(env, "submit", "--goal", "G1", "--type", "logistic_fit", "--seed", "3")
    if submitted.returncode:
        raise RuntimeError(submitted.stderr)
    dry = cli(env, "dry-run", "--seed", "3")
    if dry.returncode:
        raise RuntimeError(dry.stderr)
    ran = cli(env, "run", "--once")
    receipt = json.loads((run_dir / "receipt.json").read_text())
    # Read before hostile worker tests can modify original events or other artifacts.
    hashes = {
        a["sha256"]: digest(normalize.content((run_dir.parents[1] / a["path"]).read_bytes()))
        for a in receipt["artifacts"]
    }
    logged = json.loads((directory / "argv.json").read_text())
    prompt = logged["argv"][-1]
    hashes["sha256:" + digest(prompt.encode())] = "sha256:" + digest(
        normalize.text(prompt).encode()
    )
    verified = cli(env, "verify", TID, "--checkout", str(run_dir.parents[1]))
    verdict_path = run_dir / "verdict.json"
    verdict = json.loads(verdict_path.read_text()) if verdict_path.exists() else None
    status = cli(env, "status", "--json")
    attempts = cli(env, "status", "--runs", "--json")
    for artifact in receipt["artifacts"]:
        artifact["sha256"] = hashes[artifact["sha256"]]
    receipt["codex_command"] = [hashes.get(arg, arg) for arg in receipt["codex_command"]]
    result = {
        "receipt": receipt,
        "verdict": verdict,
        "queue": json.loads(status.stdout),
        "attempts": json.loads(attempts.stdout),
        "dry_run": json.loads(dry.stdout),
        "run_exit_code": ran.returncode,
        "verify_exit_code": verified.returncode,
        "run_stdout": ran.stdout,
        "run_stderr": ran.stderr,
        "verify_stdout": verified.stdout,
        "verify_stderr": verified.stderr,
    }
    return normalize.value(result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = {}
    for mode in MODES:
        print(f"golden: {mode}", flush=True)
        with tempfile.TemporaryDirectory(prefix="pilot-golden-") as tmp:
            results[mode] = run_mode(Path(tmp).resolve(), mode)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
