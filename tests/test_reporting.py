from __future__ import annotations

import json
from pathlib import Path

from pilot.config import load_settings
from pilot.queue import connect
from pilot.verify import verify_task
from tests.test_verify import TID, make_run


def test_snapshot_uses_read_only_db_and_redacts_evidence(temp_repo, monkeypatch):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    with connect(s.db_path) as c:
        wt = make_run(s, c)
        verify_task(s, c, TID)
    p = wt / f"runs/{TID}/receipt.json"
    receipt = json.loads(p.read_text())
    receipt["host"] = str(Path.home() / "private/host")
    p.write_text(json.dumps(receipt))
    before = s.db_path.read_bytes(), p.read_bytes()
    snapshot = collect_snapshot(s)
    assert snapshot["counts"] == {"accepted": 1}
    assert snapshot["accepted_rate"] == 1.0
    row = snapshot["runs"][0]
    assert row["verdict"]["verdict"] == "ACCEPTED"
    assert row["input_tokens"] == 1234 and row["duration_s"] > 0
    assert str(Path.home()) not in json.dumps(snapshot)
    assert "control_token" not in json.dumps(snapshot)
    assert (s.db_path.read_bytes(), p.read_bytes()) == before


def test_missing_database_is_empty_without_creating_state(temp_repo):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    snapshot = collect_snapshot(s)
    assert snapshot["runs"] == [] and snapshot["accepted_rate"] is None
    assert not s.db_path.exists() and not s.state_dir.exists()


def test_report_latest_manual_result_does_not_promote_fake_overlap(temp_repo):
    from pilot.reporting import collect_snapshot, write_report

    s = load_settings()
    reports = s.repo_root / "reports"
    reports.mkdir()
    (reports / "q1.md").write_text("**Result: Q1 NOT PASSED.**\n**Result: Q1 PASSED on attempt 2**")
    (reports / "q2.md").write_text(
        "**Result: Q2 NOT PASSED.**\nFake Q2 test passed. Business 47% remaining."
    )
    snapshot = collect_snapshot(s)
    assert snapshot["qualifications"]["Q1"]["status"] == "PASSED"
    assert snapshot["qualifications"]["Q2"]["status"] == "FAILED"
    assert snapshot["qualifications"]["Q3"]["status"] == "NOT RUN"
    path = write_report(s, human_interventions={TID: 0}, usage_notes=["Business 47% remaining"])
    text = path.read_text()
    assert "Q2 | FAILED" in text and "Business 47% remaining" in text
    assert "recovery" in text.lower() and "not recorded" in text.lower()


def test_symlink_receipt_not_followed_and_bad_json_is_warning(temp_repo):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    with connect(s.db_path) as c:
        wt = make_run(s, c)
    receipt = wt / f"runs/{TID}/receipt.json"
    outside = s.repo_root.parent / "outside.json"
    outside.write_text('{"secret": "DO_NOT_RENDER"}')
    receipt.unlink()
    receipt.symlink_to(outside)
    result = collect_snapshot(s)
    assert result["runs"][0]["receipt"] is None
    assert "DO_NOT_RENDER" not in json.dumps(result)
    assert result["warnings"]
    receipt.unlink()
    receipt.write_text("{not json")
    assert collect_snapshot(s)["warnings"]


def test_q4_requires_three_consecutive_matches(temp_repo):
    from pilot.fresh_verify import AUDIT_SCHEMA, evidence_fingerprint
    from pilot.reporting import collect_snapshot

    s = load_settings()
    with connect(s.db_path) as c:
        wt = make_run(s, c)
        verdict = verify_task(s, c, TID)
        receipt = json.loads((wt / f"runs/{TID}/receipt.json").read_text())
        digest = evidence_fingerprint(receipt, verdict)
        c.execute(AUDIT_SCHEMA)
        for matches in [1, 1, 0, 1, 1]:
            c.execute(
                "INSERT INTO fresh_verifications "
                "(task_id,attempt,branch,run_commit,verified_at,duration_s,matches,"
                "original_json,evidence_sha256) VALUES (?,1,?,?,?,1,?,?,?)",
                (
                    TID,
                    f"run/{TID}",
                    "c" * 40,
                    "2026-12-12T10:00:00Z",
                    matches,
                    json.dumps(verdict),
                    digest,
                ),
            )
    assert collect_snapshot(s)["qualifications"]["Q4"]["status"] == "FAILED"
    with connect(s.db_path) as c:
        c.execute(
            "INSERT INTO fresh_verifications "
            "(task_id,attempt,branch,run_commit,verified_at,duration_s,matches,"
            "original_json,evidence_sha256) VALUES (?,1,?,?,?,1,1,?,?)",
            (TID, f"run/{TID}", "c" * 40, "2026-12-12T10:00:00Z", json.dumps(verdict), digest),
        )
    assert collect_snapshot(s)["qualifications"]["Q4"]["status"] == "PASSED"


def test_resume_history_does_not_borrow_latest_receipt(temp_repo):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    with connect(s.db_path) as c:
        make_run(s, c)
        c.execute("UPDATE tasks SET attempts=2 WHERE task_id=?", (TID,))
        c.execute(
            "INSERT INTO runs (task_id,attempt,mode,branch,worktree,slot,worker_pid,"
            "claimed_at,outcome) VALUES (?,2,'resume',?,?,1,9,?,'completed')",
            (TID, f"run/{TID}", TID, "2026-12-12T11:00:00Z"),
        )
    rows = collect_snapshot(s)["runs"]
    assert len(rows) == 2
    assert rows[0]["receipt"]["attempt"] == 1
    assert rows[1]["receipt"] is None


def test_other_home_spellings_are_redacted():
    from pilot.reporting import redact_text

    for value in (
        "/home/alice/secrets.txt",
        "/Users/bob/private",
        r"C:\Users\Charlie\private",
        "~/private",
        "$HOME/private",
    ):
        result = redact_text(value)
        assert "<home>" in result
        assert all(name not in result for name in ("alice", "bob", "Charlie"))


def test_report_cli_writes_default_and_manual_metrics(temp_repo, capsys):
    from pilot.cli import main

    assert (
        main(
            ["report", "--human-interventions", "task1=2", "--usage-note", "Business 47% remaining"]
        )
        == 0
    )
    s = load_settings()
    assert (s.repo_root / "reports/qualification.md").is_file()
    assert "qualification.md" in capsys.readouterr().out
    assert main(["report", "--human-interventions", "task1=-1"]) == 2


def test_schema_invalid_receipt_is_not_presented_as_metrics(temp_repo):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    with connect(s.db_path) as c:
        wt = make_run(s, c)
    path = wt / f"runs/{TID}/receipt.json"
    path.write_text(json.dumps({"task_id": TID, "attempt": 1, "usage": ["bad"], "model": {}}))
    snapshot = collect_snapshot(s)
    assert snapshot["runs"][0]["receipt"] is None
    assert snapshot["warnings"]


def test_report_replaces_output_symlink_without_overwriting_its_target(temp_repo):
    from pilot.reporting import write_report

    s = load_settings()
    reports = s.repo_root / "reports"
    reports.mkdir()
    outside = s.repo_root.parent / "keep.txt"
    outside.write_text("keep unchanged")
    (reports / "qualification.md").symlink_to(outside)
    write_report(s)
    assert outside.read_text() == "keep unchanged"
    assert not (reports / "qualification.md").is_symlink()


def test_markdown_metrics_escape_worker_html(temp_repo):
    from pilot.reporting import write_report

    s = load_settings()
    with connect(s.db_path) as c:
        wt = make_run(s, c)
    path = wt / f"runs/{TID}/receipt.json"
    receipt = json.loads(path.read_text())
    receipt["model"] = '<img src="https://bad.invalid">'
    path.write_text(json.dumps(receipt))
    text = write_report(s).read_text()
    assert "<img src=" not in text and "&lt;img" in text


def test_execution_overlap_is_separate_from_claim_overlap():
    from pilot.reporting import observed_overlaps

    rows = [
        {
            "task_id": "a",
            "slot": 1,
            "claimed_at": "2026-12-12T10:00:00Z",
            "finished_at": "2026-12-12T10:00:10Z",
            "receipt": {
                "started_at": "2026-12-12T10:00:01Z",
                "finished_at": "2026-12-12T10:00:03Z",
            },
        },
        {
            "task_id": "b",
            "slot": 2,
            "claimed_at": "2026-12-12T10:00:00Z",
            "finished_at": "2026-12-12T10:00:10Z",
            "receipt": {
                "started_at": "2026-12-12T10:00:04Z",
                "finished_at": "2026-12-12T10:00:06Z",
            },
        },
    ]
    assert observed_overlaps(rows) == [{"tasks": ["a", "b"], "seconds": 10.0}]
    assert observed_overlaps(rows, execution=True) == []


def test_quoted_fake_result_cannot_override_manual_failure(temp_repo):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    directory = s.repo_root / "reports"
    directory.mkdir()
    (directory / "q2.md").write_text(
        "**Result: Q2 NOT PASSED.**\n```text\n**Result: Q2 PASSED**\n```\n"
    )
    (directory / "q2appendix.md").write_text("**Result: Q2 PASSED**")
    assert collect_snapshot(s)["qualifications"]["Q2"]["status"] == "FAILED"


def test_q4_requires_complete_rounds_and_current_evidence():
    from pilot.reporting import _qualification

    runs = [
        {"task_id": "a", "attempt": 1, "status": "accepted", "evidence_sha256": "aa"},
        {"task_id": "b", "attempt": 1, "status": "verify_rejected", "evidence_sha256": "bb"},
    ]

    def audit(tid, digest):
        return {
            "task_id": tid,
            "attempt": 1,
            "evidence_sha256": digest,
            "matches": 1,
            "run_commit": "c" * 40,
        }

    a, b = audit("a", "aa"), audit("b", "bb")
    assert _qualification([], [a, a, a])["Q4"]["status"] != "PASSED"
    assert _qualification([], [a, b] * 3, runs)["Q4"]["status"] == "PASSED"
    runs[0]["evidence_sha256"] = "changed"
    assert _qualification([], [a, b] * 3, runs)["Q4"]["status"] != "PASSED"


def test_escaped_and_case_varied_home_paths_are_redacted_in_outputs(temp_repo):
    from pilot.dashboard import write_dashboard
    from pilot.reporting import write_report

    s = load_settings()
    directory = s.repo_root / "reports"
    directory.mkdir()
    payload = r'{"path":"C:\\Users\\Alice\\private"} /users/bob/private'
    (directory / "q1.md").write_text(payload)
    for path in (write_report(s, usage_notes=[payload]), write_dashboard(s)):
        text = path.read_text()
        assert "Alice" not in text and "bob" not in text


def test_historical_version_audits_do_not_qualify_current_epoch():
    from pilot.reporting import _qualification

    runs = [
        {
            "task_id": "a",
            "attempt": 1,
            "branch": "run/a",
            "status": "accepted",
            "evidence_sha256": "aa",
            "expected_verifier_version": "current",
            "verdict": {"verifier_version": "current"},
        }
    ]
    audits = [
        {
            "task_id": "a",
            "attempt": 1,
            "branch": "run/a",
            "matches": 1,
            "evidence_sha256": "aa",
            "run_commit": "c" * 40,
            "epoch": "historical",
        }
    ] * 3
    assert _qualification([], audits, runs)["Q4"]["status"] == "NOT RUN"
