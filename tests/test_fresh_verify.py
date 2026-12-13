from __future__ import annotations

import json
import sys

import pytest

from pilot.config import load_settings
from pilot.gitops import git
from pilot.queue import connect, get
from pilot.verify import VerifyError, verify_task
from tests.test_verify import TID, make_run

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        sys.platform != "darwin", reason="fresh-clone verification requires macOS sandbox-exec"
    ),
]


@pytest.fixture
def setup(temp_repo, monkeypatch):
    settings = load_settings()
    conn = connect(settings.db_path)
    from pilot.fresh_verify import capture_original
    from pilot.q4_runtime import prepare_runtime

    prepare_runtime(settings, conn)
    real = verify_task

    def original_and_capture(*args, **kwargs):
        result = real(*args, **kwargs)
        capture_original(args[0], args[1], args[2])
        return result

    monkeypatch.setitem(globals(), "verify_task", original_and_capture)
    yield settings, conn
    conn.close()


@pytest.mark.parametrize(
    "mode,expected",
    [("success", "ACCEPTED"), ("wrong_answer", "REJECTED"), ("relative_import", "ACCEPTED")],
)
def test_fresh_clone_matches_without_changing_original(setup, monkeypatch, mode, expected):
    from pilot import fresh_verify

    settings, conn = setup
    wt = make_run(settings, conn, mode, monkeypatch)
    original = verify_task(settings, conn, TID)
    original_bytes = (wt / f"runs/{TID}/verdict.json").read_bytes()
    task = get(conn, TID)
    real_git = fresh_verify._git
    observed = []
    expected_commit = git(["rev-parse", "HEAD"], wt).strip()

    def inspect_clone(args, cwd):
        value = real_git(args, cwd)
        if args[0] == "checkout":
            assert cwd != wt and (cwd / ".git").is_dir()
            assert not (cwd / ".git/objects/info/alternates").exists()
            assert real_git(["rev-parse", "HEAD"], cwd) == expected_commit
            observed.append(cwd)
        return value

    monkeypatch.setattr(fresh_verify, "_git", inspect_clone)
    result = fresh_verify.verify_fresh(settings, conn, TID)
    assert result["matches"] is True
    assert result["fresh"]["verdict"] == expected == original["verdict"]
    assert get(conn, TID) == task
    assert (wt / f"runs/{TID}/verdict.json").read_bytes() == original_bytes
    assert len(observed) == 1 and not observed[0].exists()
    assert conn.execute("select matches from fresh_verifications").fetchall() == [(1,)]


def test_fresh_clone_detects_mismatch_without_overwriting_original(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    wt = make_run(settings, conn)
    verify_task(settings, conn, TID)
    path = wt / f"runs/{TID}/verdict.json"
    from pilot.fresh_verify import evidence_fingerprint

    baseline = json.loads(path.read_text())
    baseline["checks"]["estimates"]["detail"] = "different captured evidence"
    receipt = json.loads((wt / f"runs/{TID}/receipt.json").read_text())
    conn.execute(
        "UPDATE original_verdicts SET verdict_json=?,evidence_sha256=?",
        (json.dumps(baseline), evidence_fingerprint(receipt, baseline)),
    )
    before = path.read_bytes(), get(conn, TID)
    result = verify_fresh(settings, conn, TID)
    assert not result["matches"]
    assert (path.read_bytes(), get(conn, TID)) == before
    assert conn.execute("select matches from fresh_verifications").fetchall() == [(0,)]


def test_fresh_clone_requires_original_verdict(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    make_run(settings, conn)
    with pytest.raises(VerifyError, match="original verdict"):
        verify_fresh(settings, conn, TID)


def test_fresh_cli_and_checkout_are_exclusive(setup, capsys):
    from pilot.cli import main

    settings, conn = setup
    make_run(settings, conn)
    verify_task(settings, conn, TID)
    assert main(["verify", TID, "--fresh-clone"]) == 0
    output = capsys.readouterr().out
    assert "fresh-clone MATCH" in output
    assert "prepared verifier_version: 0.1.0+" in output
    assert "re-verify original after verifier/checker updates" in output
    assert main(["verify", TID, "--fresh-clone", "--checkout", "."]) == 2


def test_missing_run_branch_records_failed_q4_without_changing_task(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    wt = make_run(settings, conn)
    verify_task(settings, conn, TID)
    task = get(conn, TID)
    git(["update-ref", "-d", f"refs/heads/run/{TID}"], settings.repo_root)
    with pytest.raises(VerifyError, match="fresh clone git"):
        verify_fresh(settings, conn, TID)
    assert get(conn, TID) == task
    assert (wt / f"runs/{TID}/verdict.json").is_file()
    assert conn.execute("select matches from fresh_verifications").fetchall() == [(0,)]
    from pilot.reporting import collect_snapshot

    assert collect_snapshot(settings)["qualifications"]["Q4"]["status"] == "FAILED"


def test_fresh_clone_selects_latest_retry_branch(setup, monkeypatch):
    from dataclasses import replace

    from pilot.admit import Decision, TaskRequest
    from pilot.fresh_verify import verify_fresh
    from pilot.queue import submit
    from pilot.runner import run_once

    settings, conn = setup
    submit(
        conn,
        TID,
        TaskRequest("G1", "logistic_fit", {"seed": 3}, 0),
        Decision(True, ()),
        "2026-12-12T10:00:00Z",
    )
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    first = run_once(replace(settings, timeout_s=0.6), conn)
    assert first.status == "interrupted"
    monkeypatch.setenv("FAKE_CODEX_MODE", "success")
    second = run_once(settings, conn)
    assert second.status == "completed"
    verify_task(settings, conn, TID)
    result = verify_fresh(settings, conn, TID)
    assert result["matches"]
    assert result["run_commit"] == git(["rev-parse", f"run/{TID}.a2"], settings.repo_root).strip()
    assert conn.execute("select attempt,branch from fresh_verifications").fetchone() == (
        2,
        f"run/{TID}.a2",
    )


def test_dirty_original_receipt_cannot_reuse_committed_q4_proof(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    wt = make_run(settings, conn)
    verify_task(settings, conn, TID)
    path = wt / f"runs/{TID}/receipt.json"
    receipt = json.loads(path.read_text())
    receipt["model"] = "edited-after-commit"
    path.write_text(json.dumps(receipt))
    before = path.read_bytes(), get(conn, TID)
    result = verify_fresh(settings, conn, TID)
    assert result["matches"]
    from pilot.fresh_verify import capture_original

    with pytest.raises(VerifyError, match="immutable"):
        capture_original(settings, conn, TID)
    assert (path.read_bytes(), get(conn, TID)) == before


def test_fresh_verification_survives_original_run_removal(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    wt = make_run(settings, conn)
    verify_task(settings, conn, TID)
    hidden = wt.with_name(wt.name + "-unavailable")
    wt.rename(hidden)
    try:
        assert verify_fresh(settings, conn, TID)["matches"]
    finally:
        hidden.rename(wt)


def test_isolated_worker_cannot_use_absolute_original_file(setup):
    import hashlib

    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    wt = make_run(settings, conn)
    canary = settings.repo_root / "private-original"
    canary.write_text("ORIGINAL_PRIVATE")
    test = wt / f"runs/{TID}/tests/test_fit.py"
    test.write_text(
        "import pathlib,subprocess,sys\n"
        "def test_original_dependency():\n"
        f'    assert pathlib.Path({str(canary)!r}).read_text() == "ORIGINAL_PRIVATE"\n'
        '    subprocess.run([sys.executable,"-c",'
        '"import pathlib,sys;pathlib.Path(sys.argv[1]).read_text()",'
        f"{str(canary)!r}],check=True)\n"
    )
    path = wt / f"runs/{TID}/receipt.json"
    receipt = json.loads(path.read_text())
    for artifact in receipt["artifacts"]:
        if artifact["path"].endswith("tests/test_fit.py"):
            artifact["sha256"] = hashlib.sha256(test.read_bytes()).hexdigest()
    path.write_text(json.dumps(receipt))
    git(["add", "-A"], wt)
    git(["commit", "-qm", "original absolute dependency"], wt)
    original = verify_task(settings, conn, TID)
    assert original["verdict"] == "ACCEPTED"
    result = verify_fresh(settings, conn, TID)
    assert not result["matches"]
    assert result["fresh"]["checks"]["worker_tests"]["status"] == "fail"
    assert result["fresh"]["checks"]["worker_tests"]["detail"] == "pytest exit 1: 1 failed"
    assert get(conn, TID).status == "accepted"


def test_worker_branch_cannot_supply_checker_or_schema(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    wt = make_run(settings, conn)
    (wt / "tasks/logistic_fit/check.py").write_text('raise RuntimeError("POISONED_CHECKER")')
    (wt / "tasks/logistic_fit/result.schema.json").write_text('{"type":"null"}')
    git(["add", "-A"], wt)
    git(["commit", "-qm", "poison worker checker"], wt)
    assert verify_task(settings, conn, TID)["verdict"] == "ACCEPTED"
    assert verify_fresh(settings, conn, TID)["matches"]


def test_missing_native_isolation_cannot_qualify(setup, monkeypatch):
    from pilot import fresh_verify

    settings, conn = setup
    make_run(settings, conn)
    verify_task(settings, conn, TID)

    def unavailable(*args, **kwargs):
        raise OSError("native isolation unavailable")

    monkeypatch.setattr(fresh_verify, "sandbox_command", unavailable)
    with pytest.raises(VerifyError, match="isolation unavailable"):
        fresh_verify.verify_fresh(settings, conn, TID)
    assert conn.execute("select matches from fresh_verifications").fetchone() == (0,)


def test_historical_captured_attempt_is_independent_of_latest(setup):
    from pilot.fresh_verify import verify_fresh
    from pilot.runner import run_once

    settings, conn = setup
    first = make_run(settings, conn)
    verify_task(settings, conn, TID)
    conn.execute("UPDATE tasks SET status='interrupted' WHERE task_id=?", (TID,))
    second = run_once(settings, conn)
    assert second.status == "completed"
    verify_task(settings, conn, TID)
    assert get(conn, TID).attempts == 2
    assert verify_fresh(settings, conn, TID, attempt=1)["matches"]
    assert verify_fresh(settings, conn, TID, attempt=2)["matches"]
    assert first != second.worktree


def test_attempt_flag_requires_fresh_clone(setup):
    from pilot.cli import main

    settings, conn = setup
    make_run(settings, conn)
    verify_task(settings, conn, TID)
    assert main(["verify", TID, "--attempt", "1"]) == 2


def test_explicit_checkout_does_not_read_default_run(setup):
    import shutil

    from pilot.cli import main

    settings, conn = setup
    wt = make_run(settings, conn)
    verify_task(settings, conn, TID)
    other = settings.repo_root.parent / "explicit-checkout"
    shutil.copytree(wt / "runs", other / "runs")
    hidden = wt.with_name(wt.name + "-unavailable")
    wt.rename(hidden)
    try:
        assert main(["verify", TID, "--checkout", str(other)]) == 0
    finally:
        hidden.rename(wt)


def legacy_baseline(conn):
    from pilot.fresh_verify import evidence_fingerprint

    row = list(
        conn.execute(
            "SELECT task_id,attempt,task_type,branch,run_commit,receipt_json,"
            "verdict_json,evidence_sha256,captured_at FROM original_verdicts"
        ).fetchone()
    )
    verdict = json.loads(row[6])
    verdict["verifier_version"] = "0.1.0"
    row[6] = json.dumps(verdict)
    row[7] = evidence_fingerprint(json.loads(row[5]), verdict)
    conn.execute("DROP TABLE original_verdicts")
    conn.execute(
        "CREATE TABLE original_verdicts (task_id TEXT,attempt INTEGER,task_type TEXT,"
        "branch TEXT,run_commit TEXT,receipt_json TEXT,verdict_json TEXT,"
        "evidence_sha256 TEXT,captured_at TEXT,PRIMARY KEY(task_id,attempt))"
    )
    conn.execute("INSERT INTO original_verdicts VALUES (?,?,?,?,?,?,?,?,?)", row)


def test_new_verifier_epoch_preserves_legacy_baseline(setup):
    from pilot.fresh_verify import capture_original

    settings, conn = setup
    make_run(settings, conn)
    current = verify_task(settings, conn, TID)
    legacy_baseline(conn)
    capture_original(settings, conn, TID)
    versions = {
        json.loads(r[0])["verifier_version"]
        for r in conn.execute("SELECT verdict_json FROM original_verdicts")
    }
    assert versions == {"0.1.0", current["verifier_version"]}


def test_older_version_is_not_compared_against_current_verifier(setup):
    from pilot.fresh_verify import verify_fresh

    settings, conn = setup
    make_run(settings, conn)
    verify_task(settings, conn, TID)
    legacy_baseline(conn)
    with pytest.raises(VerifyError, match="current verifier_version"):
        verify_fresh(settings, conn, TID)
    assert not conn.execute(
        "SELECT name FROM sqlite_master WHERE name='fresh_verifications'"
    ).fetchall()
