from __future__ import annotations

import json

import pytest

from pilot.config import load_settings
from pilot.gitops import git
from pilot.queue import connect, get
from pilot.verify import VerifyError, verify_task
from tests.test_verify import TID, make_run


@pytest.fixture
def setup(temp_repo):
    settings = load_settings()
    conn = connect(settings.db_path)
    yield settings, conn
    conn.close()


@pytest.mark.parametrize("mode,expected", [("success", "ACCEPTED"), ("wrong_answer", "REJECTED")])
def test_fresh_clone_matches_without_changing_original(setup, monkeypatch, mode, expected):
    from pilot import fresh_verify

    settings, conn = setup
    wt = make_run(settings, conn, mode, monkeypatch)
    original = verify_task(settings, conn, TID)
    original_bytes = (wt / f"runs/{TID}/verdict.json").read_bytes()
    task = get(conn, TID)
    real_verify = fresh_verify.verify_task
    observed = []

    def inspect_clone(settings, conn, task_id, checkout=None, **kwargs):
        assert checkout != wt and checkout.is_dir()
        assert (checkout / ".git").is_dir()
        assert not (checkout / ".git/objects/info/alternates").exists()
        assert (
            git(["rev-parse", "HEAD"], checkout).strip() == git(["rev-parse", "HEAD"], wt).strip()
        )
        observed.append(checkout)
        return real_verify(settings, conn, task_id, checkout, **kwargs)

    monkeypatch.setattr(fresh_verify, "verify_task", inspect_clone)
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
    baseline = json.loads(path.read_text())
    baseline["checks"]["estimates"]["detail"] = "different original evidence"
    path.write_text(json.dumps(baseline))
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
    assert "fresh-clone MATCH" in capsys.readouterr().out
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
    assert not result["matches"]
    assert (path.read_bytes(), get(conn, TID)) == before
