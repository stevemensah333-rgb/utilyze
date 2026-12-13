from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pilot.receipt import validate_receipt

pytestmark = pytest.mark.slow

TID = "logistic_fit-0001"
SEED = "3"


def _cli(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    argv = json.loads(env["PILOT_CODEX_CMD"])
    assert argv[0] == sys.executable and Path(argv[1]).name == "fake_codex.py", (
        "e2e must use the fake Codex"
    )
    return subprocess.run(
        [sys.executable, "-m", "pilot.cli", *args],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _msg(what: str, p: subprocess.CompletedProcess[str]) -> str:
    return f"{what}: rc={p.returncode}\nstdout:\n{p.stdout}\nstderr:\n{p.stderr}"


# A blocked worker writes null estimates, so that check fails too, by design. worker_tests is
# skipped (not failed): worker code never runs once an earlier check has failed.
BY_DESIGN_EXTRA = {"blocked": {"estimates"}, "early_blocked": {"estimates"}}

CASES = [
    ("success", 0, "completed", 0, "ACCEPTED", None),
    ("wrong_answer", 0, "completed", 1, "REJECTED", "estimates"),
    ("escape", 0, "completed", 1, "REJECTED", "changed_files_scope"),
    ("peek", 0, "completed", 1, "REJECTED", "no_peeking"),
    ("blocked", 0, "completed", 1, "REJECTED", "result_status"),
    ("early_blocked", 0, "completed", 1, "REJECTED", "result_status"),
    ("fail", 1, "failed", None, None, None),
    ("hang", 1, "interrupted", None, None, None),
    pytest.param(
        "symlink_escape",
        0,
        "completed",
        1,
        "REJECTED",
        "artifact_hashes",
        marks=pytest.mark.skipif(os.name == "nt", reason="symlinks are POSIX only"),
    ),
]


@pytest.mark.parametrize("mode,run_rc,queue_after_run,verify_rc,verdict,failed_check", CASES)
def test_end_to_end(
    temp_repo, pilot_env, mode, run_rc, queue_after_run, verify_rc, verdict, failed_check
):
    base = {
        k: v
        for k, v in os.environ.items()
        if k not in ("CODEX_API_KEY", "OPENAI_API_KEY", "PILOT_TIMEOUT_S")
        and not k.startswith("FAKE_CODEX_")
    }
    env = {**base, "FAKE_CODEX_MODE": mode}
    if mode == "hang":
        env["PILOT_TIMEOUT_S"] = "3"
    if mode == "peek":
        env["FAKE_CODEX_PEEK_PATH"] = str(
            Path(pilot_env["PILOT_STATE_DIR"]) / "truth" / f"{TID}.json"
        )

    sub = _cli(env, "submit", "--goal", "G1", "--type", "logistic_fit", "--seed", SEED)
    assert sub.returncode == 0, _msg("submit", sub)

    run = _cli(env, "run", "--once")
    assert run.returncode == run_rc, _msg("run", run)

    def status() -> str:
        st = _cli(env, "status", "--json")
        assert st.returncode == 0, _msg("status", st)
        rows = {r["task_id"]: r for r in json.loads(st.stdout)}
        return rows[TID]["status"]

    assert status() == queue_after_run, _msg("run", run)

    wt = Path(pilot_env["PILOT_WORKTREE_ROOT"]) / TID
    run_dir = wt / "runs" / TID
    receipt_path = run_dir / "receipt.json"
    assert receipt_path.exists(), _msg("run", run)
    validate_receipt(json.loads(receipt_path.read_text()))

    porcelain = subprocess.run(
        ["git", "-C", str(wt), "status", "--porcelain"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        check=True,
    )
    assert porcelain.stdout == "", f"uncommitted changes in run branch:\n{porcelain.stdout}"

    ver = _cli(env, "verify", TID)
    verdict_path = run_dir / "verdict.json"
    if verdict is None:
        assert ver.returncode == 2, _msg("verify", ver)
        assert not verdict_path.exists(), _msg("verify", ver)
        assert "pilot: error:" in ver.stderr, _msg("verify", ver)
        assert status() == queue_after_run, _msg("verify", ver)
        return

    assert ver.returncode == verify_rc, _msg("verify", ver)
    data = json.loads(verdict_path.read_text())
    assert data["verdict"] == verdict, _msg("verify", ver) + f"\n{data}"
    checks = data["checks"]
    failing = {k for k, v in checks.items() if v["status"] == "fail"}
    expected = {failed_check, *BY_DESIGN_EXTRA.get(mode, set())} if failed_check else set()
    assert failing == expected, str(data)
    if failed_check:
        assert checks["worker_tests"]["status"] == "skip", str(data)
    if mode in ("blocked", "early_blocked"):
        assert "commands run: 0 (gave up without trying)" in checks["result_status"]["detail"]
    if failed_check:
        assert any(r.startswith(f"{failed_check}:") for r in data["reasons"]), str(data["reasons"])
    else:
        assert data["reasons"] == [], str(data)
        assert all(v["status"] == "pass" for v in checks.values()), str(data)
    assert status() == ("accepted" if verdict == "ACCEPTED" else "verify_rejected")
