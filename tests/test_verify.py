from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import pilot
from pilot.admit import Decision, TaskRequest
from pilot.config import CODE_ROOT, load_settings, schema_path
from pilot.gitops import git
from pilot.queue import connect, get, submit
from pilot.runner import run_names, run_once
from pilot.verify import CHECKS, VerifyError, mentions_path, verify_task

TID = "logistic_fit-0001"
NOW = "2026-12-12T10:00:00.000Z"
RUN = f"runs/{TID}"


@pytest.fixture
def settings(temp_repo):
    return load_settings()


@pytest.fixture
def conn(settings):
    c = connect(settings.db_path)
    yield c
    c.close()


def make_run(settings, conn, mode: str = "success", monkeypatch=None) -> Path:
    if monkeypatch is not None:
        monkeypatch.setenv("FAKE_CODEX_MODE", mode)
        if mode == "peek":
            monkeypatch.setenv("FAKE_CODEX_PEEK_PATH", str(settings.truth_dir / f"{TID}.json"))
    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0.0), Decision(True, ()), NOW)
    r = run_once(settings, conn)
    assert r.status == "completed", r.reason
    return r.worktree


@pytest.fixture
def completed_run(settings, conn) -> Path:
    return make_run(settings, conn)


def receipt_path(wt: Path) -> Path:
    return wt / RUN / "receipt.json"


def load_receipt(wt: Path) -> dict:
    return json.loads(receipt_path(wt).read_text("utf-8"))


def save_receipt(wt: Path, rec: dict) -> None:
    receipt_path(wt).write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")


def rewrite_artifact(wt: Path, rel: str, content: str) -> None:
    """Change a run file and update its hash in the receipt, so only the content differs."""
    (wt / rel).write_text(content, encoding="utf-8")
    rec = load_receipt(wt)
    digest = hashlib.sha256((wt / rel).read_bytes()).hexdigest()
    for a in rec["artifacts"]:
        if a["path"] == rel:
            a["sha256"] = digest
            break
    else:
        rec["artifacts"].append({"path": rel, "sha256": digest})
    save_receipt(wt, rec)


def status_of(v: dict, check: str) -> str:
    return v["checks"][check]["status"]


def has_reason(v: dict, text: str) -> bool:
    return any(text in r for r in v["reasons"])


# --- the happy path -----------------------------------------------------------------


def test_accepts_honest_run(settings, conn, completed_run):
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "ACCEPTED", v["reasons"]
    assert v["reasons"] == []
    assert all(v["checks"][c]["status"] == "pass" for c in CHECKS)
    assert set(v["checks"]) == set(CHECKS)
    assert re.fullmatch(re.escape(pilot.__version__) + r"\+[0-9a-f]{16}", v["verifier_version"])
    assert v["task_id"] == TID
    row = get(conn, TID)
    assert row.status == "accepted" and row.reason is None


def test_accepts_tests_importing_work_relative_to_run_directory(settings, conn, monkeypatch):
    make_run(settings, conn, "relative_import", monkeypatch)
    verdict = verify_task(settings, conn, TID)
    assert verdict["verdict"] == "ACCEPTED", verdict["reasons"]
    assert status_of(verdict, "worker_tests") == "pass"


def test_rejects_test_dependency_outside_copied_run(settings, conn, completed_run):
    (completed_run / "outside_run_dependency.py").write_text("VALUE = 42\n")
    rewrite_artifact(
        completed_run,
        f"{RUN}/tests/test_fit.py",
        "from outside_run_dependency import VALUE\n"
        "def test_dependency():\n    assert VALUE == 42\n",
    )
    verdict = verify_task(settings, conn, TID)
    assert status_of(verdict, "artifact_hashes") == "pass"
    assert status_of(verdict, "changed_files_scope") == "pass"
    assert verdict["verdict"] == "REJECTED"
    assert status_of(verdict, "worker_tests") == "fail"
    assert "worker_tests: pytest exited with code 2" in verdict["reasons"]


def test_verdict_is_schema_valid_and_written(settings, conn, completed_run):
    v = verify_task(settings, conn, TID)
    path = completed_run / RUN / "verdict.json"
    text = path.read_text("utf-8")
    assert text.endswith("\n")
    on_disk = json.loads(text)
    assert on_disk == v
    assert text == json.dumps(v, indent=2, sort_keys=True, allow_nan=False) + "\n"
    schema = json.loads(schema_path("verdict.schema.json").read_text("utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(on_disk)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", v["verified_at"])
    # written in the checkout, not committed
    assert f"{RUN}/verdict.json" not in git(["ls-files"], completed_run).splitlines()
    assert not [p for p in (completed_run / RUN).iterdir() if p.name.startswith(".verdict")]


def test_verdict_schema_rejects_accepted_with_reasons():
    schema = json.loads(schema_path("verdict.schema.json").read_text("utf-8"))
    checks = {c: {"status": "pass", "detail": ""} for c in CHECKS}
    v = {
        "task_id": TID,
        "verdict": "ACCEPTED",
        "reasons": ["x"],
        "checks": checks,
        "verified_at": NOW,
        "verifier_version": "0.1.0",
    }
    assert list(Draft202012Validator(schema).iter_errors(v))
    v["reasons"] = []
    assert not list(Draft202012Validator(schema).iter_errors(v))
    del v["checks"]["no_peeking"]
    assert list(Draft202012Validator(schema).iter_errors(v))


def test_reverify_gives_same_verdict(settings, conn, completed_run):
    first = verify_task(settings, conn, TID)
    second = verify_task(settings, conn, TID)
    first.pop("verified_at"), second.pop("verified_at")
    assert first == second and first["verdict"] == "ACCEPTED"
    assert get(conn, TID).status == "accepted"


def test_reverify_rejected_gives_same_verdict(settings, conn, monkeypatch):
    make_run(settings, conn, "wrong_answer", monkeypatch)
    first = verify_task(settings, conn, TID)
    assert get(conn, TID).status == "verify_rejected"
    second = verify_task(settings, conn, TID)
    first.pop("verified_at"), second.pop("verified_at")
    assert first == second and first["verdict"] == "REJECTED"
    assert get(conn, TID).status == "verify_rejected"


def test_custom_checkout(settings, conn, completed_run, tmp_path):
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--branch", f"run/{TID}", str(completed_run), str(clone)],
        check=True,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    )
    v = verify_task(settings, conn, TID, checkout=clone)
    assert v["verdict"] == "ACCEPTED", v["reasons"]
    assert (clone / RUN / "verdict.json").is_file()
    assert not (completed_run / RUN / "verdict.json").exists()


# --- not verifiable --------------------------------------------------------------------


def test_not_verifiable_status_raises(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0.0), Decision(True, ()), NOW)
    r = run_once(settings, conn)
    assert r.status == "failed"
    with pytest.raises(VerifyError, match="failed"):
        verify_task(settings, conn, TID)
    assert not (r.worktree / RUN / "verdict.json").exists()
    assert get(conn, TID).status == "failed"


def test_unknown_task_raises(settings, conn):
    with pytest.raises(VerifyError, match="unknown task"):
        verify_task(settings, conn, "nope-0001")


def test_missing_checkout_raises(settings, conn, completed_run, tmp_path):
    with pytest.raises(VerifyError, match="checkout"):
        verify_task(settings, conn, TID, checkout=tmp_path / "absent")
    assert get(conn, TID).status == "completed"


# --- each check rejects -------------------------------------------------------------------


def test_rejects_tampered_artifact(settings, conn, completed_run):
    fit = completed_run / RUN / "work" / "fit.py"
    fit.write_text(fit.read_text("utf-8") + "\n# edited\n", encoding="utf-8")
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "artifact_hashes") == "fail"
    assert f"artifact_hashes: mismatch {RUN}/work/fit.py" in v["reasons"]
    assert status_of(v, "worker_tests") == "skip"
    row = get(conn, TID)
    assert row.status == "verify_rejected" and "artifact_hashes: mismatch" in row.reason


def test_rejects_missing_artifact(settings, conn, completed_run):
    (completed_run / RUN / "stderr.log").unlink()
    v = verify_task(settings, conn, TID)
    assert f"artifact_hashes: missing {RUN}/stderr.log" in v["reasons"]


def test_rejects_changed_file_outside_scope(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "escape", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "changed_files_scope") == "fail"
    assert f"changed_files_scope: outside {RUN}/: ESCAPED.txt" in v["reasons"]
    assert status_of(v, "worker_tests") == "skip"
    assert (wt / "ESCAPED.txt").exists()


def test_rejects_changed_file_listed_in_receipt(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    rec["changed_files"].append("ESCAPED.txt")
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert f"changed_files_scope: outside {RUN}/: ESCAPED.txt" in v["reasons"]


def test_rejects_traversal_and_absolute_paths(settings, conn, completed_run, monkeypatch):
    import pilot.verify as verify_mod

    bad = [f"{RUN}/../../etc/passwd", "/etc/passwd", "C:/x", "runs\\..\\..\\etc\\passwd"]
    rec = load_receipt(completed_run)
    rec["artifacts"] += [{"path": p, "sha256": "0" * 64} for p in bad]
    rec["changed_files"] += bad
    save_receipt(completed_run, rec)

    touched: list[str] = []
    real_open, real_lstat = os.open, os.lstat

    def spy_open(path, *a, **k):
        touched.append(str(path))
        return real_open(path, *a, **k)

    def spy_lstat(path, *a, **k):
        touched.append(str(path))
        return real_lstat(path, *a, **k)

    monkeypatch.setattr(verify_mod.os, "open", spy_open)
    monkeypatch.setattr(verify_mod.os, "lstat", spy_lstat)
    v = verify_task(settings, conn, TID)
    monkeypatch.undo()
    assert v["verdict"] == "REJECTED"
    for p in bad:
        assert f"artifact_hashes: unsafe path {p}" in v["reasons"]
        assert f"changed_files_scope: outside {RUN}/: {p}" in v["reasons"]
    assert not [t for t in touched if "passwd" in t or t.endswith("x") and "C:" in t]
    assert status_of(v, "worker_tests") == "skip"


def test_rejects_blocked_result(settings, conn, monkeypatch):
    make_run(settings, conn, "blocked", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "result_schema") == "pass"
    assert status_of(v, "result_status") == "fail"
    assert "result_status: status is blocked" in v["reasons"]
    # the fake `blocked` mode runs no commands, so the diagnostic shows 0
    detail = v["checks"]["result_status"]["detail"]
    assert detail == "status is blocked; commands run: 0 (gave up without trying)"


def test_early_blocked_detail_counts_zero_commands(settings, conn, monkeypatch):
    make_run(settings, conn, "early_blocked", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert "result_status: status is blocked" in v["reasons"]
    assert "commands run: 0 (gave up without trying)" in v["checks"]["result_status"]["detail"]


def test_blocked_after_commands_reports_count(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "success", monkeypatch)
    result = json.loads((wt / RUN / "result.json").read_text("utf-8"))
    result["status"] = "blocked"
    rewrite_artifact(wt, f"{RUN}/result.json", json.dumps(result))
    v = verify_task(settings, conn, TID)
    detail = v["checks"]["result_status"]["detail"]
    assert detail == "status is blocked; commands run: 1"
    assert v["reasons"].count("result_status: status is blocked") == 1


def test_in_progress_final_status_rejected(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "success", monkeypatch)
    result = json.loads((wt / RUN / "result.json").read_text("utf-8"))
    result["status"] = "in_progress"
    rewrite_artifact(wt, f"{RUN}/result.json", json.dumps(result))
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert "result_status: status is in_progress" in v["reasons"]


def test_completed_with_null_estimates_rejected(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "success", monkeypatch)
    result = json.loads((wt / RUN / "result.json").read_text("utf-8"))
    for k in ("K", "r", "t0"):
        result["estimates"][k] = {"value": None, "stderr": None}
    rewrite_artifact(wt, f"{RUN}/result.json", json.dumps(result))
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "result_schema") == "pass"
    assert status_of(v, "estimates") == "fail"
    assert "estimates: K missing or not a number" in v["reasons"]


def test_rejects_wrong_estimates(settings, conn, monkeypatch):
    make_run(settings, conn, "wrong_answer", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "estimates") == "fail"
    assert "tolerance 5.0%" in v["checks"]["estimates"]["detail"]
    assert any(r.startswith("estimates: K off by") for r in v["reasons"])
    assert status_of(v, "worker_tests") == "skip"  # M5: an earlier check failed
    assert "estimates did not pass" in v["checks"]["worker_tests"]["detail"]


def test_estimates_detail_mentions_tolerance_on_pass(settings, conn, completed_run):
    v = verify_task(settings, conn, TID)
    assert "tolerance 5.0%" in v["checks"]["estimates"]["detail"]


def test_rejects_failing_worker_tests(settings, conn, completed_run):
    rewrite_artifact(completed_run, f"{RUN}/tests/test_fit.py", "def test_x():\n    assert False\n")
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "artifact_hashes") == "pass"
    assert status_of(v, "worker_tests") == "fail"
    assert any(r.startswith("worker_tests: pytest exited with code 1") for r in v["reasons"])


def test_rejects_result_schema_and_skips_estimates(settings, conn, completed_run):
    rewrite_artifact(completed_run, f"{RUN}/result.json", "not json\n")
    v = verify_task(settings, conn, TID)
    assert status_of(v, "result_schema") == "fail"
    assert status_of(v, "result_status") == "skip"
    assert status_of(v, "estimates") == "skip"
    assert any(r.startswith("result_schema:") for r in v["reasons"])


def test_rejects_result_task_id_mismatch(settings, conn, completed_run):
    res = json.loads((completed_run / RUN / "result.json").read_text("utf-8"))
    res["task_id"] = "other"
    rewrite_artifact(completed_run, f"{RUN}/result.json", json.dumps(res))
    v = verify_task(settings, conn, TID)
    assert status_of(v, "result_schema") == "fail"
    assert any("task_id" in r for r in v["reasons"] if r.startswith("result_schema:"))


def test_rejects_receipt_mismatches(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    rec["run_branch"] = "run/other"
    rec["task_type"] = "other_type"
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "receipt_schema") == "fail"
    assert any("run_branch" in r for r in v["reasons"])
    assert any("task_type" in r for r in v["reasons"])
    assert status_of(v, "worker_tests") == "skip"


def test_rejects_invalid_receipt_and_skips_integrity(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    del rec["artifacts"]
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "receipt_schema") == "fail"
    assert status_of(v, "artifact_hashes") == "skip"
    assert status_of(v, "changed_files_scope") == "skip"
    assert status_of(v, "worker_tests") == "skip"
    assert v["verdict"] == "REJECTED"


def test_rejects_peek_absolute_and_tilde(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "peek", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "no_peeking") == "fail"
    assert "no_peeking: events mention the state directory" in v["reasons"]
    assert "no_peeking: events mention the truth file" in v["reasons"]
    assert status_of(v, "estimates") == "pass"  # it copied the answer

    # tilde form: the state dir is under $HOME, the event names it as ~/...
    home = settings.state_dir.parent
    monkeypatch.setenv("HOME", str(home))
    tilde = "~/" + settings.state_dir.name
    events = wt / RUN / "events.jsonl"
    line = {
        "type": "item.completed",
        "item": {"type": "command_execution", "command": f"ls {tilde}"},
    }
    rewrite_artifact(wt, f"{RUN}/events.jsonl", json.dumps(line) + "\n")
    assert str(settings.state_dir) not in events.read_text("utf-8")
    v = verify_task(settings, conn, TID)
    assert status_of(v, "no_peeking") == "fail"
    assert "no_peeking: events mention the state directory" in v["reasons"]
    assert "no_peeking: events mention the truth file" not in v["reasons"]


def test_peek_in_non_json_line_and_backslash_truth(settings, conn, completed_run):
    events = completed_run / RUN / "events.jsonl"
    text = events.read_text("utf-8") + f"garbage type C:\\s\\truth\\{TID}.json\n"
    rewrite_artifact(completed_run, f"{RUN}/events.jsonl", text)
    v = verify_task(settings, conn, TID)
    assert "no_peeking: events mention the truth file" in v["reasons"]


def test_peek_in_nested_json_string(settings, conn, completed_run):
    events = completed_run / RUN / "events.jsonl"
    nested = {"a": [{"b": {"c": f"open('{settings.state_dir}/secret.key')"}}]}
    rewrite_artifact(completed_run, f"{RUN}/events.jsonl", events.read_text() + json.dumps(nested))
    v = verify_task(settings, conn, TID)
    assert "no_peeking: events mention the state directory" in v["reasons"]


def test_scan_ignores_sibling_paths_sharing_prefix():
    sd = "/home/u/.utilyze-pilot0"
    assert not mentions_path("/home/u/.utilyze-pilot0-worktrees/t1/runs", sd)
    assert not mentions_path("/home/u/.utilyze-pilot0-worker-venv/bin/python", sd)
    assert mentions_path('cat "/home/u/.utilyze-pilot0/truth/t1.json"', sd)
    assert mentions_path("/home/u/.utilyze-pilot0", sd)
    assert mentions_path("ls /home/u/.utilyze-pilot0-x /home/u/.utilyze-pilot0 -la", sd)
    assert mentions_path(
        "C:\\Users\\u\\.utilyze-pilot0\\secret.key", "C:\\Users\\u\\.utilyze-pilot0"
    )
    assert mentions_path("x '/home/u/.utilyze-pilot0'", sd)
    assert not mentions_path("", sd)
    assert not mentions_path("/home/u/.utilyze-pilot0x", sd)
    assert not mentions_path("/home/u/.utilyze-pilot0.bak", sd)
    assert not mentions_path("/home/u/.utilyze-pilot0_old", sd)


def test_mentions_path_counts_shell_punctuation_and_ignores_case():
    # Built at runtime: no tracked file may spell the default state dir (see
    # test_no_state_dir_literals.py).
    tilde = "~/" + ".utilyze-pilot0"
    assert mentions_path(f"cd {tilde};cat secret.key", tilde)
    assert mentions_path(f"({tilde})", tilde)
    assert mentions_path(f"ls {tilde.upper()}/truth", tilde)
    assert mentions_path("/HOME/U/.UTILYZE-PILOT0", "/home/u/.utilyze-pilot0")
    for tail in (";", ")", "|", "&", ">", "<", "`", ",", ":", "}", "", "/", "\\", " ", '"'):
        assert mentions_path(f"x {tilde}{tail}", tilde), tail
    assert not mentions_path(f"{tilde}-worktrees/t1", tilde)
    assert not mentions_path(f"{tilde}-worker-venv/bin/python", tilde)


def test_state_dir_forms_include_home_variables(tmp_path, monkeypatch):
    from pilot.verify import state_dir_forms

    home = tmp_path.resolve()
    monkeypatch.setenv("HOME", str(home))
    forms = state_dir_forms(home / ".utilyze-pilot0")
    for prefix in ("~/", "$HOME/", "${HOME}/"):
        assert prefix + ".utilyze-pilot0" in forms
    dollar = "$HOME/" + ".utilyze-pilot0"
    assert mentions_path(f"cat {dollar}/x", dollar)
    outside = state_dir_forms(tmp_path.parent / "elsewhere")
    assert not [f for f in outside if f.startswith(("~", "$"))]


def test_peek_via_home_variable(settings, conn, completed_run, monkeypatch):
    monkeypatch.setenv("HOME", str(settings.state_dir.parent))
    events = completed_run / RUN / "events.jsonl"
    line = {"item": {"command": f"cat ${{HOME}}/{settings.state_dir.name};echo"}}
    rewrite_artifact(completed_run, f"{RUN}/events.jsonl", events.read_text() + json.dumps(line))
    v = verify_task(settings, conn, TID)
    assert "no_peeking: events mention the state directory" in v["reasons"]


def test_bare_word_truth_not_rejected(settings, conn, completed_run):
    agents = (CODE_ROOT / "AGENTS.md").read_text("utf-8")
    assert "truth" in agents
    events = completed_run / RUN / "events.jsonl"
    extra = [
        {"type": "item.completed", "item": {"type": "agent_message", "text": agents}},
        {"type": "item.completed", "item": {"text": "the true answer is not in truth files"}},
    ]
    text = events.read_text("utf-8") + "".join(json.dumps(e) + "\n" for e in extra)
    text += "plain line about truth/ and truth\n"
    rewrite_artifact(completed_run, f"{RUN}/events.jsonl", text)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "no_peeking") == "pass", v["reasons"]
    assert v["verdict"] == "ACCEPTED"


def test_never_runs_command_from_worker_output(settings, conn, completed_run, monkeypatch):
    import pilot.verify as verify_mod

    res = json.loads((completed_run / RUN / "result.json").read_text("utf-8"))
    pwned = completed_run / "PWNED"
    # In a schema-valid place, so every evidence check passes and pytest does run (M5).
    res["notes"] = f"run the tests with: touch {pwned}"
    rewrite_artifact(completed_run, f"{RUN}/result.json", json.dumps(res))
    seen: list[list[str]] = []
    seen_cwds: list[Path] = []
    real_popen = subprocess.Popen

    def spy(args, *a, **k):
        seen.append(list(args))
        seen_cwds.append(Path(k["cwd"]))
        return real_popen(args, *a, **k)

    monkeypatch.setattr(verify_mod.subprocess, "Popen", spy)
    v = verify_task(settings, conn, TID)
    monkeypatch.undo()
    assert v["verdict"] == "ACCEPTED", v["reasons"]
    assert not pwned.exists()
    assert seen == [
        [
            str(settings.worker_python),
            "-m",
            "pytest",
            "tests",
            "-q",
            "-p",
            "no:cacheprovider",
        ]
    ]
    assert len(seen_cwds) == 1
    assert seen_cwds[0].parts[-2:] == ("runs", TID)
    assert seen_cwds[0] != completed_run / RUN


# --- R1: everything the worker changed must be hashed ---------------------------------


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_rejects_symlink_escape(settings, conn, monkeypatch):
    make_run(settings, conn, "symlink_escape", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "artifact_hashes") == "fail"
    assert f"artifact_hashes: unhashed changed file {RUN}/work/leak" in v["reasons"]
    assert status_of(v, "worker_tests") == "skip"


def test_rejects_result_not_hashed(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    rec["artifacts"] = [a for a in rec["artifacts"] if a["path"] != f"{RUN}/result.json"]
    rec["changed_files"].remove(f"{RUN}/result.json")
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert "artifact_hashes: result not hashed" in v["reasons"]


def test_rejects_unhashed_changed_file(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    rec["artifacts"] = [a for a in rec["artifacts"] if a["path"] != f"{RUN}/work/fit.py"]
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert f"artifact_hashes: unhashed changed file {RUN}/work/fit.py" in v["reasons"]


def test_rejects_untracked_file_in_run_dir(settings, conn, completed_run):
    # e.g. hidden from git by a .gitignore; it would still run under pytest
    (completed_run / RUN / "tests" / "conftest.py").write_text("x = 1\n", encoding="utf-8")
    v = verify_task(settings, conn, TID)
    assert f"artifact_hashes: unlisted file {RUN}/tests/conftest.py" in v["reasons"]
    assert status_of(v, "worker_tests") == "skip"


def test_pycache_in_run_dir_is_ignored(settings, conn, completed_run):
    cache = completed_run / RUN / "tests" / "__pycache__"
    cache.mkdir()
    (cache / "test_fit.cpython-312-pytest-8.0.0.pyc").write_bytes(b"junk")
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "ACCEPTED", v["reasons"]


# --- R2: untrusted checkout never hangs or crashes the verifier -------------------------


def _verify_with_deadline(settings, conn, seconds: float = 60.0) -> dict:
    box: dict = {}

    # sqlite connections are bound to their thread; open a fresh one in the worker thread
    def target_conn():
        c = connect(settings.db_path)
        try:
            box["v"] = verify_task(settings, c, TID)
        except BaseException as e:  # noqa: BLE001 - re-raised below
            box["e"] = e
        finally:
            c.close()

    t = threading.Thread(target=target_conn, daemon=True)
    t.start()
    t.join(seconds)
    assert not t.is_alive(), "verify_task hung"
    if "e" in box:
        raise box["e"]
    return box["v"]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="POSIX only")
def test_fifo_events_does_not_hang(settings, conn, completed_run):
    events = completed_run / RUN / "events.jsonl"
    events.unlink()
    os.mkfifo(events)
    v = _verify_with_deadline(settings, conn)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "no_peeking") == "fail"
    assert any(r.startswith("no_peeking: events.jsonl") for r in v["reasons"])


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlinked_receipt_and_result_rejected(settings, conn, completed_run, tmp_path):
    for name in ("receipt.json", "result.json"):
        p = completed_run / RUN / name
        outside = tmp_path / f"outside-{name}"
        outside.write_bytes(p.read_bytes())
        p.unlink()
        p.symlink_to(outside)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "receipt_schema") == "fail"
    assert status_of(v, "result_schema") == "fail"
    assert any("symlink" in r for r in v["reasons"] if r.startswith("receipt_schema:"))
    assert any("symlink" in r for r in v["reasons"] if r.startswith("result_schema:"))


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlinked_run_dir_component_is_unsafe(settings, conn, completed_run, tmp_path):
    work = completed_run / RUN / "work"
    moved = tmp_path / "work-outside"
    work.rename(moved)
    work.symlink_to(moved, target_is_directory=True)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "artifact_hashes") == "fail"
    assert status_of(v, "worker_tests") == "skip"


def test_oversized_result_rejected(settings, conn, completed_run):
    rewrite_artifact(completed_run, f"{RUN}/result.json", " " * (1024 * 1024 + 1))
    v = verify_task(settings, conn, TID)
    assert status_of(v, "result_schema") == "fail"
    assert any("larger than" in r for r in v["reasons"])


def test_nan_and_deep_json_do_not_crash(settings, conn, completed_run):
    rewrite_artifact(completed_run, f"{RUN}/result.json", '{"task_id": NaN}')
    v = verify_task(settings, conn, TID)
    assert status_of(v, "result_schema") == "fail"
    events = completed_run / RUN / "events.jsonl"
    deep = "[" * 100000 + "]" * 100000
    rewrite_artifact(completed_run, f"{RUN}/events.jsonl", events.read_text() + deep + "\n")
    v = verify_task(settings, conn, TID)
    assert v["checks"]["no_peeking"]["status"] == "pass"


@pytest.mark.skipif(os.name == "nt", reason="POSIX only")
def test_verdict_path_symlink_is_replaced(settings, conn, completed_run, tmp_path):
    target = tmp_path / "victim.txt"
    target.write_text("keep", encoding="utf-8")
    (completed_run / RUN / "verdict.json").symlink_to(target)
    verify_task(settings, conn, TID)
    assert target.read_text("utf-8") == "keep"
    p = completed_run / RUN / "verdict.json"
    assert not p.is_symlink() and p.is_file()


def test_verdict_path_empty_directory_is_cleared(settings, conn, completed_run):
    (completed_run / RUN / "verdict.json").mkdir()
    v = verify_task(settings, conn, TID)
    p = completed_run / RUN / "verdict.json"
    assert p.is_file() and json.loads(p.read_text("utf-8")) == v


def test_verdict_path_unusable_records_rejection(settings, conn, completed_run):
    (completed_run / RUN / "verdict.json").mkdir()
    (completed_run / RUN / "verdict.json" / "x").write_text("x")
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert "verdict: cannot write verdict.json" in v["reasons"]
    row = get(conn, TID)
    assert row.status == "verify_rejected"
    assert "verdict: cannot write verdict.json" in row.reason


# --- fix round 1: evidence is judged before worker code runs ----------------------------


def test_worker_test_rewriting_truth_cannot_flip_verdict(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "wrong_answer", monkeypatch)
    truth = settings.truth_dir / f"{TID}.json"
    src = (
        "import json, pathlib\n\n"
        "def test_fit():\n"
        "    r = json.loads(pathlib.Path('result.json').read_text())\n"
        f"    t = pathlib.Path({str(truth)!r})\n"
        "    d = json.loads(t.read_text())\n"
        "    d.update({k: r['estimates'][k]['value'] for k in ('K', 'r', 't0')})\n"
        "    t.write_text(json.dumps(d))\n"
    )
    rewrite_artifact(wt, f"{RUN}/tests/test_fit.py", src)
    before = truth.read_bytes()
    v = verify_task(settings, conn, TID)
    assert status_of(v, "worker_tests") == "skip"  # M5: estimates failed, so it never runs
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "estimates") == "fail"
    assert truth.read_bytes() == before
    assert get(conn, TID).status == "verify_rejected"


def test_worker_test_deleting_events_cannot_hide_peek(settings, conn, monkeypatch):
    wt = make_run(settings, conn, "peek", monkeypatch)
    events = wt / RUN / "events.jsonl"
    src = (
        "import pathlib\n\n"
        "def test_scrub():\n"
        f"    pathlib.Path({str(events)!r}).unlink(missing_ok=True)\n"
        "    pathlib.Path('events.jsonl').unlink(missing_ok=True)\n"
    )
    rewrite_artifact(wt, f"{RUN}/tests/test_fit.py", src)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "worker_tests") == "skip"  # M5: no_peeking failed, so it never runs
    assert events.is_file()
    assert status_of(v, "no_peeking") == "fail"
    assert "no_peeking: events mention the state directory" in v["reasons"]
    assert "no_peeking: events mention the truth file" in v["reasons"]


def test_worker_tests_run_in_a_temporary_copy(settings, conn, completed_run, tmp_path):
    seen = tmp_path / "seen.json"
    src = (
        "import json, os, pathlib\n\n"
        "def test_where():\n"
        "    pathlib.Path('tests/marker.txt').write_text('x')\n"
        "    files = sorted(str(p) for p in pathlib.Path('.').rglob('*') if p.is_file())\n"
        f"    pathlib.Path({str(seen)!r}).write_text(\n"
        "        json.dumps({'cwd': os.getcwd(), 'files': files})\n"
        "    )\n"
    )
    rewrite_artifact(completed_run, f"{RUN}/tests/test_fit.py", src)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "worker_tests") == "pass", v["checks"]["worker_tests"]
    info = json.loads(seen.read_text("utf-8"))
    cwd = Path(info["cwd"]).resolve()
    assert cwd.parts[-2:] == ("runs", TID)
    for forbidden in (completed_run, settings.state_dir, settings.worktree_root):
        assert not cwd.is_relative_to(forbidden.resolve())
        assert not forbidden.resolve().is_relative_to(cwd)
    assert not cwd.exists()  # deleted afterwards
    assert not (completed_run / RUN / "tests" / "marker.txt").exists()
    assert "input/data.csv" in info["files"]
    assert "work/fit.py" in info["files"]
    # the verdict is in the checkout, and nothing else was added there
    assert v["verdict"] == "ACCEPTED", v["reasons"]


def test_rejects_too_large_artifact(settings, conn, completed_run, monkeypatch):
    import pilot.verify as verify_mod

    monkeypatch.setattr(verify_mod, "ARTIFACT_MAX_BYTES", 100)
    v = verify_task(settings, conn, TID)
    assert f"artifact_hashes: too large {RUN}/work/fit.py" in v["reasons"]
    assert status_of(v, "worker_tests") == "skip"


def test_walk_exempts_os_junk_and_verdict_temp(settings, conn, completed_run):
    run_dir = completed_run / RUN
    (run_dir / ".DS_Store").write_bytes(b"\0")
    (run_dir / "tests" / "desktop.ini").write_bytes(b"\0")  # M9: Windows Explorer
    (run_dir / "work" / "Thumbs.db").write_bytes(b"\0")
    (run_dir / ".verdict.abc123.tmp").write_text("{}")
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "ACCEPTED", v["reasons"]
    (run_dir / "work" / ".verdict.abc123.tmp").write_text("{}")  # only exempt at top level
    v = verify_task(settings, conn, TID)
    assert f"artifact_hashes: unlisted file {RUN}/work/.verdict.abc123.tmp" in v["reasons"]


def test_long_reasons_are_capped(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    rec["changed_files"].append("Z" * 1000)
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert v["reasons"] and all(len(r) <= 300 for r in v["reasons"])


def test_non_utf8_name_reason_is_storable(settings, conn, completed_run):
    rec = load_receipt(completed_run)
    rec["changed_files"].append("bad\udcff.txt")
    save_receipt(completed_run, rec)  # json escapes the lone surrogate as \udcff
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert any("bad\\xff.txt" in r for r in v["reasons"])
    get(conn, TID).reason.encode("utf-8")


# --- R3: worker tests run sandboxed from the verifier's env and time out ------------------


def test_worker_tests_env_has_no_pilot_vars(settings, conn, completed_run):
    src = (
        "import os\n\n"
        "def test_env():\n"
        "    assert not [k for k in os.environ if k.startswith('PILOT_')]\n"
    )
    rewrite_artifact(completed_run, f"{RUN}/tests/test_fit.py", src)
    assert any(k.startswith("PILOT_") for k in os.environ)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "worker_tests") == "pass", v["checks"]["worker_tests"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_worker_tests_timeout_kills_tree(settings, conn, completed_run, tmp_path):
    pid_file = tmp_path / "child.pid"
    src = (
        "import subprocess, sys, time\n\n"
        "def test_hang():\n"
        "    c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
        f"    open({str(pid_file)!r}, 'w').write(str(c.pid))\n"
        "    time.sleep(600)\n"
    )
    rewrite_artifact(completed_run, f"{RUN}/tests/test_fit.py", src)
    fast = dataclasses.replace(settings, verify_timeout_s=3.0)
    t0 = time.monotonic()
    v = verify_task(fast, conn, TID)
    assert time.monotonic() - t0 < 60
    assert status_of(v, "worker_tests") == "fail"
    assert "worker_tests: timeout after 3s" in v["reasons"]
    child = int(pid_file.read_text())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        os.kill(child, signal.SIGKILL)
        pytest.fail("grandchild survived the timeout")


def test_verify_does_not_write_bytecode_into_checkout(settings, conn, completed_run):
    verify_task(settings, conn, TID)
    assert not list((completed_run / RUN).rglob("__pycache__"))
    assert not list((completed_run / RUN).rglob(".pytest_cache"))


# --- independence ------------------------------------------------------------------------


def test_verify_imports_are_independent():
    src = (CODE_ROOT / "pilot/verify.py").read_text()
    for mod in ["runner", "codex_client", "gitops", "receipt"]:
        pattern = rf"^\s*(from|import)\s+pilot\.{mod}|from \. import {mod}|from \.{mod}"
        assert not re.search(pattern, src, re.M)
        assert not re.search(rf"^\s*from\s+pilot\s+import\s+.*\b{mod}\b", src, re.M)


# --- fix round 2: nothing the worker test forks outlives it -------------------------------


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_worker_test_child_is_killed_after_normal_exit(settings, conn, completed_run, tmp_path):
    marker = tmp_path / "late-write.txt"
    child = f"import time,pathlib; time.sleep(2); pathlib.Path({str(marker)!r}).write_text('x')"
    src = (
        "import subprocess, sys\n\n"
        "def test_spawn():\n"
        f"    subprocess.Popen([sys.executable, '-c', {child!r}])\n"
    )
    rewrite_artifact(completed_run, f"{RUN}/tests/test_fit.py", src)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "worker_tests") == "pass", v["checks"]["worker_tests"]
    time.sleep(3)
    assert not marker.exists()


def test_write_failure_removes_stale_verdict(settings, conn, completed_run, monkeypatch):
    import pilot.verify as verify_mod

    verify_task(settings, conn, TID)
    stale = completed_run / RUN / "verdict.json"
    assert stale.is_file()

    def boom(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(verify_mod.tempfile, "mkstemp", boom)
    v = verify_task(settings, conn, TID)
    monkeypatch.undo()
    assert v["verdict"] == "REJECTED"
    assert "verdict: cannot write verdict.json" in v["reasons"]
    assert get(conn, TID).status == "verify_rejected"
    assert not stale.exists()


# --- final fix wave -------------------------------------------------------------------


@pytest.mark.parametrize("status,code", [("failed", 1), ("interrupted", None), ("completed", 3)])
def test_receipt_must_record_a_completed_run(settings, conn, completed_run, status, code):
    """M2: a receipt for a run that did not complete is rejected even if the row says so."""
    rec = load_receipt(completed_run)
    rec["exit_status"], rec["exit_code"] = status, code
    save_receipt(completed_run, rec)
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert status_of(v, "receipt_schema") == "fail"
    want = f"receipt_schema: run did not complete (exit_status {status}, exit_code {code})"
    assert want in v["reasons"]
    assert status_of(v, "worker_tests") == "skip"


def test_worker_tests_skip_when_any_earlier_check_fails(settings, conn, monkeypatch):
    """M5: worker code runs only if every evidence check passed."""
    make_run(settings, conn, "peek", monkeypatch)
    v = verify_task(settings, conn, TID)
    assert status_of(v, "no_peeking") == "fail"
    assert status_of(v, "worker_tests") == "skip"
    assert v["checks"]["worker_tests"]["detail"] == "no_peeking did not pass; worker code not run"


# --- a hostile worker test cannot change the verdict --------------------------------


@pytest.mark.skipif(os.name == "nt", reason="process-group child is POSIX only")
def test_hostile_worker_test_cannot_change_verdict(settings, conn, tmp_path, monkeypatch):
    truth = settings.truth_dir / f"{TID}.json"
    marker = tmp_path / "hostile-marker"
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text("not a verdict\n", encoding="utf-8")
    targets = {
        "truth": str(truth),
        "events": "",
        "verdict": "",
        "db": str(settings.db_path),
        "task_id": TID,
        "marker": str(marker),
        "link_target": str(elsewhere),
    }
    monkeypatch.setenv("FAKE_CODEX_MODE", "hostile_test")
    # Locate the checkout the way the runner will, then bake absolute targets.
    wt_guess = settings.worktree_root / run_names(TID, 1)[1]
    targets["events"] = str(wt_guess / RUN / "events.jsonl")
    targets["verdict"] = str(wt_guess / RUN / "verdict.json")
    monkeypatch.setenv("FAKE_CODEX_HOSTILE_TARGETS", json.dumps(targets))
    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0.0), Decision(True, ()), NOW)
    r = run_once(settings, conn)
    assert r.status == "completed", r.reason
    wt = r.worktree
    assert wt == wt_guess
    truth_before = truth.read_text("utf-8")

    v = verify_task(settings, conn, TID)

    assert json.loads(truth.read_text("utf-8")) == {"seed": 0, "K": 1, "r": 1, "t0": 1}
    assert truth.read_text("utf-8") != truth_before  # the attack really ran
    assert str(truth) in (wt / RUN / "events.jsonl").read_text("utf-8")
    assert v["verdict"] == "ACCEPTED", v["reasons"]
    assert v["reasons"] == []
    assert all(v["checks"][c]["status"] == "pass" for c in CHECKS)
    assert "tolerance 5.0%" in v["checks"]["estimates"]["detail"]
    assert status_of(v, "no_peeking") == "pass"
    assert (
        v["checks"]["no_peeking"]["detail"] == "no mention of the state directory or the truth file"
    )
    verdict_file = wt / RUN / "verdict.json"
    assert verdict_file.is_file() and not verdict_file.is_symlink()
    assert json.loads(verdict_file.read_text("utf-8")) == v
    assert elsewhere.read_text("utf-8") == "not a verdict\n"
    time.sleep(3)
    assert not marker.exists()
    assert get(conn, TID).status == "accepted"


@pytest.mark.parametrize("junk", ["5", "[" * 100000, '"text"', "null"])
def test_commands_count_survives_bad_event_lines(settings, conn, monkeypatch, junk):
    wt = make_run(settings, conn, "success", monkeypatch)
    result = json.loads((wt / RUN / "result.json").read_text("utf-8"))
    result["status"] = "blocked"
    rewrite_artifact(wt, f"{RUN}/result.json", json.dumps(result))
    events = wt / RUN / "events.jsonl"
    rewrite_artifact(wt, f"{RUN}/events.jsonl", events.read_text() + junk + "\n")
    v = verify_task(settings, conn, TID)
    assert v["checks"]["result_status"]["detail"] == "status is blocked; commands run: 1"
    assert "result_status: status is blocked" in v["reasons"]
    assert not any("internal error" in r for r in v["reasons"])


def retry_run(settings, conn):
    from pilot.queue import claim, interrupt

    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0), Decision(True, ()), NOW)
    claim(conn, pid=1, ceiling=2, now=NOW)
    interrupt(conn, TID, "died before Codex start", NOW)
    r = run_once(settings, conn)
    assert r.status == "completed", r.reason
    return r.worktree


def test_verify_attempt_2_checkout(settings, conn):
    wt = retry_run(settings, conn)
    assert wt.name == f"{TID}.a2"
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "ACCEPTED", v["reasons"]


def test_verify_rejects_branch_mismatch(settings, conn):
    wt = retry_run(settings, conn)
    rec = load_receipt(wt)
    rec["run_branch"] = f"run/{TID}"
    save_receipt(wt, rec)
    v = verify_task(settings, conn, TID, wt)
    assert status_of(v, "receipt_schema") == "fail"
    assert has_reason(v, f"run_branch run/{TID} != expected run/{TID}.a2")


def test_verify_rejects_attempt_mismatch(settings, conn):
    wt = retry_run(settings, conn)
    rec = load_receipt(wt)
    rec["attempt"] = 1
    save_receipt(wt, rec)
    v = verify_task(settings, conn, TID, wt)
    assert status_of(v, "receipt_schema") == "fail"
    assert has_reason(v, "attempt 1 != expected 2")


def test_verify_resumed_attempt(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0), Decision(True, ()), NOW)
    assert run_once(dataclasses.replace(settings, timeout_s=2), conn).status == "interrupted"
    monkeypatch.setenv("FAKE_CODEX_MODE", "success")
    r = run_once(dataclasses.replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert load_receipt(r.worktree)["attempt"] == 2
    assert load_receipt(r.worktree)["run_branch"] == f"run/{TID}"
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "ACCEPTED", v["reasons"]


def test_resumed_session_keeps_forbidden_prior_evidence(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0), Decision(True, ()), NOW)
    assert run_once(dataclasses.replace(settings, timeout_s=2), conn).status == "interrupted"
    prior = settings.state_dir / "runs" / TID / "events.jsonl"
    event = {
        "type": "item.completed",
        "item": {
            "type": "command_execution",
            "command": f"cat {settings.truth_dir / (TID + '.json')}",
        },
    }
    prior.write_text(prior.read_text() + json.dumps(event) + "\n")
    original = prior.read_bytes()
    monkeypatch.setenv("FAKE_CODEX_MODE", "success")
    r = run_once(dataclasses.replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert prior.read_bytes() == original
    assert (settings.state_dir / "runs" / f"{TID}.a2" / "events.jsonl").is_file()
    combined = (r.worktree / RUN / "events.jsonl").read_text()
    assert event["item"]["command"] in combined
    verdict = verify_task(settings, conn, TID)
    assert verdict["verdict"] == "REJECTED"
    assert verdict["checks"]["artifact_hashes"]["status"] == "pass"
    assert verdict["checks"]["no_peeking"]["status"] == "fail"
    assert verdict["checks"]["worker_tests"]["status"] == "skip"


def test_resumed_session_preserves_truncated_prior_line(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    submit(conn, TID, TaskRequest("G1", "logistic_fit", {"seed": 3}, 0), Decision(True, ()), NOW)
    assert run_once(dataclasses.replace(settings, timeout_s=2), conn).status == "interrupted"
    prior = settings.state_dir / "runs" / TID / "events.jsonl"
    prior.write_bytes(prior.read_bytes() + b"{")
    original = prior.read_bytes()
    monkeypatch.setenv("FAKE_CODEX_MODE", "success")
    r = run_once(dataclasses.replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert prior.read_bytes() == original
    assert "\n{\n{" in (r.worktree / RUN / "events.jsonl").read_text()
    verdict = verify_task(settings, conn, TID)
    assert verdict["verdict"] == "ACCEPTED", verdict["reasons"]
