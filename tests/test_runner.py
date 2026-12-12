from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from pilot.admit import Decision, TaskRequest
from pilot.config import load_settings
from pilot.gitops import git
from pilot.queue import connect, get, submit
from pilot.receipt import validate_receipt
from pilot.runner import (
    RunnerError,
    build_invocation,
    collect_artifacts,
    final_reason,
    prepare_receipt_slot,
    render_prompt,
    run_names,
    run_once,
)

TID = "logistic_fit-0001"
NOW = "2026-12-12T10:00:00.000Z"


@pytest.fixture
def settings(temp_repo):
    return load_settings()


@pytest.fixture
def conn(settings):
    c = connect(settings.db_path)
    yield c
    c.close()


def add_task(conn, seed: int = 7):
    req = TaskRequest("G1", "logistic_fit", {"seed": seed}, 0.0)
    return submit(conn, TID, req, Decision(True, ()), NOW)


def receipt_of(r) -> dict:
    rec = json.loads(r.receipt_path.read_text("utf-8"))
    validate_receipt(rec)
    return rec


def test_run_names():
    assert run_names("logistic_fit-0001", 1) == ("run/logistic_fit-0001", "logistic_fit-0001")


def test_render_prompt_fills_all():
    template = 'id {task_id} py {python} in {input_path} json {"task_id": "x", "a": {}} {task_id}'
    out = render_prompt(template, task_id="T1", python="/py", input_path="runs/T1/input/data.csv")
    assert "{task_id}" not in out and "{python}" not in out and "{input_path}" not in out
    assert out == 'id T1 py /py in runs/T1/input/data.csv json {"task_id": "x", "a": {}} T1'


def test_render_prompt_real_template_keeps_braces(settings):
    template = (settings.repo_root / "tasks/logistic_fit/task.md").read_text("utf-8")
    out = render_prompt(template, task_id=TID, python="/py", input_path="in.csv")
    assert "{task_id}" not in out and "{python}" not in out and "{input_path}" not in out
    assert f"runs/{TID}/work/" in out


def test_build_invocation_relative_paths(settings, conn):
    task = add_task(conn)
    inv = build_invocation(settings, task, "do {task_id} with {python} on {input_path}")
    assert inv.schema_rel == "tasks/logistic_fit/result.schema.json"
    assert inv.output_rel == f"runs/{TID}/result.json"
    assert inv.events_rel == f"runs/{TID}/events.jsonl"
    assert inv.stderr_rel == f"runs/{TID}/stderr.log"
    wt = settings.worktree_root / TID
    assert inv.cwd == wt / "runs" / TID
    assert inv.prompt.endswith(f"do {TID} with {settings.worker_python} on input/data.csv")
    assert inv.args[-1] == inv.prompt
    assert inv.args[inv.args.index("--output-schema") + 1] == str(wt / inv.schema_rel)


def test_success_run_writes_valid_receipt(settings, conn):
    add_task(conn)
    base = git(["rev-parse", "HEAD"], settings.repo_root).strip()
    r = run_once(settings, conn)
    assert r.status == "completed" and r.reason is None
    assert get(conn, TID).status == "completed"
    assert get(conn, TID).session_id
    wt = r.worktree
    assert wt == settings.worktree_root / TID
    assert r.receipt_path == wt / "runs" / TID / "receipt.json"
    rec = receipt_of(r)
    assert rec["model"] == "gpt-5.6-luna" and rec["reasoning_effort"] == "medium"
    assert rec["session_id"] == get(conn, TID).session_id
    assert rec["usage"]["input_tokens"] == 1234 and rec["usage"]["output_tokens"] == 567
    assert rec["usage"]["raw"]["cached_input_tokens"] == 0
    assert rec["exit_status"] == "completed" and rec["exit_code"] == 0
    assert rec["codex_version"] == "codex-cli 0.0.0-fake"
    assert rec["goal_id"] == "G1" and rec["task_type"] == "logistic_fit"
    assert rec["attempt"] == 1 and rec["run_branch"] == f"run/{TID}"
    assert rec["base_commit"] == base
    assert rec["result_path"] == f"runs/{TID}/result.json"
    assert rec["changed_files"]
    assert all(p.startswith(f"runs/{TID}/") for p in rec["changed_files"])
    assert f"runs/{TID}/work/fit.py" in rec["changed_files"]
    assert f"runs/{TID}/input/data.csv" not in rec["changed_files"]  # in the inputs commit
    assert rec["codex_command"][-1].startswith("sha256:")  # prompt redacted
    paths = [a["path"] for a in rec["artifacts"]]
    for rel in ("events.jsonl", "stderr.log", "input/data.csv", "result.json", "work/fit.py"):
        assert f"runs/{TID}/{rel}" in paths
    assert f"runs/{TID}/tests/test_fit.py" in paths
    assert f"runs/{TID}/receipt.json" not in paths
    assert git(["status", "--porcelain"], wt) == ""  # everything committed on run branch
    assert git(["rev-parse", "--abbrev-ref", "HEAD"], wt).strip() == f"run/{TID}"
    assert git(["log", "-1", "--format=%s"], wt).strip() == f"run: {TID} completed"
    truth = settings.truth_dir / f"{TID}.json"
    assert truth.is_file()
    assert not truth.resolve().is_relative_to(wt.resolve())
    assert not any(p.endswith(f"{TID}.json") for p in git(["ls-files"], wt).splitlines())
    # main checkout untouched
    assert git(["rev-parse", "HEAD"], settings.repo_root).strip() == base


def test_codex_called_with_cwd_task_directory_and_no_pilot_env(
    settings, conn, tmp_path, monkeypatch
):
    log = tmp_path / "argv.json"
    monkeypatch.setenv("FAKE_CODEX_ARGV_LOG", str(log))
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "completed"
    seen = json.loads(log.read_text("utf-8"))
    assert Path(seen["cwd"]).resolve() == (r.worktree / "runs" / TID).resolve()
    assert not [k for k in seen["env_keys"] if k.startswith("PILOT_")]
    argv = seen["argv"]
    assert argv[0] == "exec"
    assert argv[argv.index("-o") + 1] == str(r.worktree / f"runs/{TID}/result.json")
    assert argv[argv.index("--output-schema") + 1] == str(
        r.worktree / "tasks/logistic_fit/result.schema.json"
    )
    assert str(settings.worker_python) in argv[-1]
    assert "input/data.csv" in argv[-1]


def test_fail_mode_marks_failed_with_receipt(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "failed" and r.reason == "codex exited with code 1: fake failure"
    row = get(conn, TID)
    assert row.status == "failed" and row.reason == "codex exited with code 1: fake failure"
    rec = receipt_of(r)
    assert rec["exit_status"] == "failed" and rec["exit_code"] == 1
    assert rec["result_path"] is None
    assert git(["status", "--porcelain"], r.worktree) == ""


def test_model_error_marks_failed_with_reason(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "model_error")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "failed"
    row = get(conn, TID)
    assert row.status == "failed" and row.session_id
    assert row.reason.startswith("codex exited with code 1: ")
    assert "not supported" in row.reason and "model_not_found" in row.reason
    rec = receipt_of(r)
    assert rec["exit_status"] == "failed" and rec["exit_code"] == 1
    assert rec["session_id"] == row.session_id
    assert rec["result_path"] is None


def test_hang_mode_marks_interrupted(temp_repo, monkeypatch):
    monkeypatch.setenv("PILOT_TIMEOUT_S", "2")
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    settings = load_settings()
    conn = connect(settings.db_path)
    try:
        add_task(conn)
        r = run_once(settings, conn)
        assert r.status == "interrupted"
        row = get(conn, TID)
        assert row.status == "interrupted" and row.reason == "timeout after 2s"
        rec = receipt_of(r)
        assert rec["exit_status"] == "interrupted" and rec["exit_code"] is None
        assert rec["result_path"] is None
        assert git(["status", "--porcelain"], r.worktree) == ""
    finally:
        conn.close()


def test_escape_recorded_in_changed_files(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "escape")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "completed"  # the runner never judges
    rec = receipt_of(r)
    assert "ESCAPED.txt" in rec["changed_files"]
    assert "ESCAPED.txt" not in [a["path"] for a in rec["artifacts"]]


def test_existing_branch_fails_task_cleanly(settings, conn, temp_repo):
    git(["branch", f"run/{TID}"], temp_repo)
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "failed" and r.receipt_path is None
    row = get(conn, TID)
    assert row.status == "failed"
    assert row.reason.startswith("runner error") and f"run/{TID}" in row.reason
    assert r.reason == row.reason


def test_existing_worktree_dir_fails_task_cleanly(settings, conn):
    (settings.worktree_root / TID).mkdir(parents=True)
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "failed" and r.receipt_path is None
    row = get(conn, TID)
    assert row.reason.startswith("runner error") and "worktree" in row.reason


def test_data_gen_failure_fails_task_with_stderr(settings, conn):
    settings.secret_path.parent.mkdir(parents=True, exist_ok=True)
    settings.secret_path.write_bytes(b"x" * 32)
    req = TaskRequest("G1", "logistic_fit", {"seed": "not-an-int"}, 0.0)
    submit(conn, TID, req, Decision(True, ()), NOW)
    r = run_once(settings, conn)
    assert r.status == "failed" and r.receipt_path is None
    row = get(conn, TID)
    assert row.reason.startswith("runner error") and "data_gen" in row.reason
    assert "--seed" in row.reason  # argparse's message from stderr


def test_run_once_none_when_queue_empty(settings, conn):
    assert run_once(settings, conn) is None


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlink_escape_still_writes_receipt(settings, conn, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "symlink_escape")
    add_task(conn)
    r = run_once(settings, conn)
    leak = f"runs/{TID}/work/leak"
    assert r.status == "completed" and r.receipt_path is not None
    rec = receipt_of(r)
    assert leak in rec["changed_files"]
    assert leak not in [a["path"] for a in rec["artifacts"]]
    assert f"runs/{TID}/work/fit.py" in [a["path"] for a in rec["artifacts"]]
    row = get(conn, TID)
    assert row.status == "completed" and row.reason == f"unhashable artifacts: {leak}"
    assert r.reason == row.reason
    assert git(["status", "--porcelain"], r.worktree) == ""


def test_collect_artifacts_tolerates_odd_paths(tmp_path):
    root = tmp_path / "wt"
    (root / "d").mkdir(parents=True)
    (root / "ok.txt").write_text("hi")
    (root / "sub").mkdir()
    paths = ["ok.txt", "sub", "missing.txt"]
    if os.name != "nt":
        (root / "d" / "dangling").symlink_to(root / "nope")
        (root / "d" / "todir").symlink_to(root / "sub")
        (root / "d" / "inside").symlink_to(root / "ok.txt")
        (root / "back\\slash").write_text("b")
        paths += ["d/dangling", "d/todir", "d/inside", "back\\slash"]
    arts, bad = collect_artifacts(root, paths)
    hashed = [a["path"] for a in arts]
    assert "ok.txt" in hashed
    assert {"sub", "missing.txt"} <= set(bad)
    if os.name != "nt":
        assert {"d/dangling", "d/todir", "d/inside"} <= set(bad)
        assert "back\\slash" in hashed  # a real file name on POSIX, not a separator


def test_final_reason():
    assert final_reason(None, [], False) is None
    assert final_reason("codex exited with code 1", [], False) == "codex exited with code 1"
    assert final_reason(None, ["a", "b"], True) == (
        "unhashable artifacts: a, b; events.jsonl tampered"
    )
    assert final_reason("timeout after 2s", [], True) == "timeout after 2s; events.jsonl tampered"


@pytest.mark.skipif(os.name == "nt", reason="POSIX-only")
def test_prepare_receipt_slot(tmp_path):
    p = tmp_path / "receipt.json"
    p.symlink_to(tmp_path / "elsewhere")
    prepare_receipt_slot(p)
    assert not p.is_symlink() and not p.exists()
    p.mkdir()
    prepare_receipt_slot(p)
    assert not p.exists()
    p.mkdir()
    (p / "x").write_text("x")
    with pytest.raises(RunnerError):
        prepare_receipt_slot(p)


def test_tracked_gitlink_and_non_utf8_name(tmp_path):
    from pilot.gitops import changed_since, commit_all, head, tracked_under

    repo = tmp_path / "r"
    (repo / "runs/x").mkdir(parents=True)
    git(["init", "-q"], repo)
    (repo / "runs/x/a.txt").write_text("a")
    base = commit_all(repo, "base")
    nested = repo / "runs/x/nested"
    nested.mkdir()
    git(["init", "-q"], nested)
    (nested / "f").write_text("f")
    commit_all(nested, "inner")
    expect = {"runs/x/a.txt"}
    odd = os.fsdecode(b"runs/x/bad\xff.txt")
    try:
        (repo / odd).write_bytes(b"z")
        expect.add(odd)
    except OSError:
        pass  # APFS and others reject non-UTF-8 names; the gitlink part still runs
    git(["add", "-A"], repo)
    assert {"runs/x/nested"} | (expect - {"runs/x/a.txt"}) <= set(changed_since(repo, base))
    arts, bad = collect_artifacts(repo, tracked_under(repo, "runs/x/"))
    assert bad == ["runs/x/nested"]
    assert {a["path"] for a in arts} == expect
    assert head(repo) == base


def test_final_reason_non_utf8_name_is_encodable():
    bad = b"runs/x/bad\xff".decode("utf-8", "surrogateescape")  # os.fsdecode on POSIX
    r = final_reason(None, [bad], False)
    r.encode("utf-8")
    assert r == "unhashable artifacts: runs/x/bad\\xff"


def test_final_reason_caps_unhashable_list():
    names = [f"runs/x/f{i:02d}" for i in range(13)]
    r = final_reason("codex exited with code 1", names, False)
    assert r == (
        "codex exited with code 1; unhashable artifacts: " + ", ".join(names[:10]) + " (+3 more)"
    )
    assert final_reason(None, names[:10], False).endswith("f09")


def test_final_queue_transition_error_propagates(settings, conn, monkeypatch):
    import pilot.runner as runner_mod

    def boom(*a, **k):
        raise RuntimeError("db gone")

    monkeypatch.setattr(runner_mod, "complete", boom)
    add_task(conn)
    with pytest.raises(RuntimeError, match="db gone"):
        run_once(settings, conn)


def test_events_captured_outside_worktree_and_copied_back(settings, conn, monkeypatch):
    """I2: the worker cannot rewrite the events the runner parses and hashes."""
    monkeypatch.setenv("FAKE_CODEX_MODE", "scrub_events")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "completed"
    private = settings.state_dir / "runs" / TID
    assert (private / "events.jsonl").is_file() and (private / "stderr.log").is_file()
    if os.name != "nt":
        assert (private.stat().st_mode & 0o777) == 0o700
    wt_events = r.worktree / "runs" / TID / "events.jsonl"
    assert wt_events.read_bytes() == (private / "events.jsonl").read_bytes()
    assert '"thread.started"' in wt_events.read_text("utf-8")
    assert (r.worktree / "runs" / TID / "stderr.log").read_bytes() == (
        private / "stderr.log"
    ).read_bytes()
    rec = receipt_of(r)
    assert rec["session_id"] and rec["usage"]["input_tokens"] == 1234
    assert git(["status", "--porcelain"], r.worktree) == ""


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_events_copy_replaces_worker_symlink(settings, conn, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CODEX_MODE", "scrub_events")
    monkeypatch.setenv("FAKE_CODEX_SCRUB_SYMLINK", str(tmp_path / "outside.txt"))
    (tmp_path / "outside.txt").write_text("outside\n")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "completed"
    wt_events = r.worktree / "runs" / TID / "events.jsonl"
    assert not wt_events.is_symlink()
    assert '"thread.started"' in wt_events.read_text("utf-8")
    assert (tmp_path / "outside.txt").read_text() == "outside\n"


def test_hang_events_copied_into_worktree(temp_repo, monkeypatch):
    monkeypatch.setenv("PILOT_TIMEOUT_S", "2")
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    settings = load_settings()
    conn = connect(settings.db_path)
    try:
        add_task(conn)
        r = run_once(settings, conn)
        assert r.status == "interrupted"
        wt_events = r.worktree / "runs" / TID / "events.jsonl"
        private = settings.state_dir / "runs" / TID / "events.jsonl"
        assert wt_events.read_bytes() == private.read_bytes()
        assert '"thread.started"' in wt_events.read_text("utf-8")
    finally:
        conn.close()


@pytest.fixture
def interrupted_run(settings, conn, monkeypatch):
    from dataclasses import replace

    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    add_task(conn)
    first = run_once(replace(settings, timeout_s=2), conn)
    assert first.status == "interrupted"
    monkeypatch.setenv("FAKE_CODEX_MODE", "success")
    return first


def test_attempt_2_fresh_uses_new_worktree_and_branch(settings, conn, interrupted_run):
    first_bytes = interrupted_run.receipt_path.read_bytes()
    r = run_once(settings, conn)
    assert r.status == "completed", r.reason
    assert r.worktree == settings.worktree_root / f"{TID}.a2"
    rec = receipt_of(r)
    assert rec["attempt"] == 2 and rec["run_branch"] == f"run/{TID}.a2"
    assert interrupted_run.receipt_path.read_bytes() == first_bytes


def test_private_dir_per_attempt(settings, conn, interrupted_run):
    first = (settings.state_dir / "runs" / TID / "events.jsonl").read_bytes()
    assert run_once(settings, conn).status == "completed"
    assert (settings.state_dir / "runs" / f"{TID}.a2" / "events.jsonl").is_file()
    assert (settings.state_dir / "runs" / TID / "events.jsonl").read_bytes() == first


def test_codex_pid_recorded(settings, conn):
    from pilot.queue import latest_attempt

    add_task(conn)
    assert run_once(settings, conn).status == "completed"
    assert isinstance(latest_attempt(conn, TID).codex_pid, int)


def test_interrupted_final_attempt_fails(settings, conn, interrupted_run, monkeypatch):
    from dataclasses import replace

    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    r = run_once(replace(settings, timeout_s=2), conn)
    assert r.status == "failed"
    assert get(conn, TID).status == "failed"
    assert r.reason.startswith("attempt 2 of 2 interrupted: timeout")
    assert run_once(settings, conn) is None


def test_resume_used_when_enabled(settings, conn, interrupted_run, monkeypatch, tmp_path):
    from dataclasses import replace

    from pilot.queue import latest_attempt
    from pilot.runner import RESUME_PROMPT

    sid = get(conn, TID).session_id
    log = tmp_path / "argv.json"
    monkeypatch.setenv("FAKE_CODEX_ARGV_LOG", str(log))
    r = run_once(replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert r.worktree == interrupted_run.worktree
    a = latest_attempt(conn, TID)
    assert a.mode == "resume" and a.attempt == 2
    rec = receipt_of(r)
    assert rec["attempt"] == 2 and rec["run_branch"] == f"run/{TID}"
    seen = json.loads(log.read_text())
    assert seen["argv"][:2] == ["exec", "resume"]
    assert seen["argv"][-2] == sid
    assert seen["argv"][-1].endswith(RESUME_PROMPT)
    assert seen["argv"][-1].count((r.worktree / "runs" / TID).as_posix()) == 1
    assert Path(seen["cwd"]) == r.worktree / "runs" / TID
    assert "--sandbox" not in seen["argv"]
    assert rec["session_id"] == sid


def test_resume_disabled_by_default_goes_fresh(settings, conn, interrupted_run):
    from pilot.queue import latest_attempt

    assert settings.resume_enabled is False
    r = run_once(settings, conn)
    assert r.status == "completed" and latest_attempt(conn, TID).mode == "fresh"
    assert r.worktree != interrupted_run.worktree


def test_resume_falls_back_to_fresh_when_worktree_missing(settings, conn, interrupted_run):
    from dataclasses import replace

    interrupted_run.worktree.rename(interrupted_run.worktree.with_name("saved"))
    r = run_once(replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert "resume unavailable" in get(conn, TID).reason
    assert r.worktree.name == f"{TID}.a2"


def test_resume_rejects_malformed_session_id(
    settings, conn, interrupted_run, monkeypatch, tmp_path
):
    from dataclasses import replace

    from pilot.queue import set_session

    set_session(conn, TID, "--last")
    log = tmp_path / "argv.json"
    monkeypatch.setenv("FAKE_CODEX_ARGV_LOG", str(log))
    r = run_once(replace(settings, resume_enabled=True), conn)
    assert r.status == "completed" and "resume unavailable" in r.reason
    assert json.loads(log.read_text())["argv"][0:2] != ["exec", "resume"]
    assert "--last" not in json.loads(log.read_text())["argv"]


def test_resume_missing_inputs_commit_falls_back(settings, conn, interrupted_run, monkeypatch):
    from dataclasses import replace

    monkeypatch.setattr("pilot.gitops.find_commit", lambda *a: None)
    r = run_once(replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert r.worktree.name == f"{TID}.a2" and "inputs commit" in r.reason


def test_find_commit_matches_exact_subject(settings):
    from pilot.gitops import find_commit

    assert find_commit(settings.repo_root, "absent") is None
    assert (
        find_commit(settings.repo_root, "init")
        == git(["rev-parse", "HEAD"], settings.repo_root).strip()
    )


def test_resume_missing_private_evidence_retries_fresh(settings, conn, interrupted_run):
    from dataclasses import replace

    (settings.state_dir / "runs" / TID / "events.jsonl").unlink()
    r = run_once(replace(settings, resume_enabled=True), conn)
    assert r.status == "completed", r.reason
    assert r.worktree.name == f"{TID}.a2"
    assert "private evidence" in r.reason


def test_supervisor_ownership_and_completion_are_persisted(settings, conn):
    from pilot.queue import latest_attempt
    from pilot.supervision import Control, read_completion

    add_task(conn)
    result = run_once(settings, conn)
    assert result.status == "completed", result.reason
    a = latest_attempt(conn, TID)
    assert a.launch_protocol == 1 and a.control_stopped == 1
    assert a.supervisor_pid != a.codex_pid
    control = Control(a.control_port, a.control_token, Path(a.control_path), a.supervisor_pid)
    assert read_completion(control).codex_pid == a.codex_pid


def test_unconfirmed_supervision_retains_attempt_slot(settings, conn, monkeypatch):
    from pilot.queue import latest_attempt
    from pilot.supervision import CleanupPendingError, Control

    add_task(conn)

    def pending(*args, **kwargs):
        kwargs["on_owned"](Control(12345, "1" * 64, settings.state_dir / "proof.json", 77))
        raise CleanupPendingError("owner cannot confirm termination")

    monkeypatch.setattr("pilot.runner.run_codex", pending)
    result = run_once(settings, conn)
    task = get(conn, TID)
    assert result.status == task.status == "running"
    assert task.slot == 1 and task.pid == os.getpid()
    assert "slot retained" in task.reason
    assert latest_attempt(conn, TID).outcome is None


@pytest.mark.parametrize("resume", [False, True])
def test_custom_task_id_does_not_alias_another_tasks_retry(settings, conn, monkeypatch, resume):
    from dataclasses import replace

    other = "sample-a2"
    queue_req = TaskRequest("G1", "logistic_fit", {"seed": 4}, 0)
    submit(conn, other, queue_req, Decision(True, ()), NOW)
    assert run_once(settings, conn).status == "completed"
    capture = settings.state_dir / "runs" / other / "events.jsonl"
    saved = capture.read_bytes()
    submit(
        conn, "sample", TaskRequest("G1", "logistic_fit", {"seed": 3}, 0), Decision(True, ()), NOW
    )
    monkeypatch.setenv("FAKE_CODEX_MODE", "hang")
    assert run_once(replace(settings, timeout_s=2), conn).status == "interrupted"
    monkeypatch.setenv("FAKE_CODEX_MODE", "success")
    retry = run_once(replace(settings, resume_enabled=resume), conn)
    assert retry.status == "completed", retry.reason
    assert retry.worktree.name == ("sample" if resume else "sample.a2")
    assert capture.read_bytes() == saved
    assert (settings.state_dir / "runs" / "sample.a2" / "events.jsonl").is_file()


def test_relative_source_edits_stay_in_task_directory(settings, conn, monkeypatch):
    """Moving Codex back to repo cwd makes relative source edits escape task scope."""
    from pilot.verify import verify_task

    monkeypatch.setenv("FAKE_CODEX_MODE", "relative_source_writes")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "completed", r.reason
    assert not (r.worktree / "work/fit_logistic.py").exists()
    assert not (r.worktree / "tests/test_fit_logistic.py").exists()
    assert (r.worktree / f"runs/{TID}/work/fit_logistic.py").is_file()
    assert (r.worktree / f"runs/{TID}/tests/test_fit_logistic.py").is_file()
    assert verify_task(settings, conn, TID)["verdict"] == "ACCEPTED"


def test_instruction_command_preserves_paths_with_spaces(settings, conn):
    import re
    import shlex
    from dataclasses import replace

    settings = replace(
        settings,
        worktree_root=settings.worktree_root / "Pilot Worktrees",
        worker_python=Path("/Worker Environment/bin/python"),
    )
    task = add_task(conn)
    template = (settings.repo_root / "tasks/logistic_fit/task.md").read_text()
    inv = build_invocation(settings, task, template)
    command = re.search(r"Run the test with `([^`]+)`", inv.prompt).group(1)
    assert shlex.split(command) == [
        str(settings.worker_python),
        "-m",
        "pytest",
        "tests",
        "-q",
        "-p",
        "no:cacheprovider",
    ]


def test_absolute_root_edits_remain_rejected_with_task_cwd(settings, conn, monkeypatch):
    """The fake bypasses native policy; cwd must never hide literal outside writes."""
    from pilot.verify import verify_task

    monkeypatch.setenv("FAKE_CODEX_MODE", "absolute_root_source_writes")
    add_task(conn)
    r = run_once(settings, conn)
    assert r.status == "completed", r.reason
    assert (r.worktree / "work/fit_logistic.py").is_file()
    assert (r.worktree / "tests/test_fit_logistic.py").is_file()
    v = verify_task(settings, conn, TID)
    assert v["verdict"] == "REJECTED"
    assert set(v["reasons"]) == {
        f"changed_files_scope: outside runs/{TID}/: tests/test_fit_logistic.py",
        f"changed_files_scope: outside runs/{TID}/: work/fit_logistic.py",
    }


def test_worker_follows_cwd_local_instructions_literally(settings, conn, monkeypatch):
    from pilot.verify import verify_task

    monkeypatch.setenv("FAKE_CODEX_MODE", "literal_cwd")
    add_task(conn)
    result = run_once(settings, conn)
    assert result.status == "completed", result.reason
    assert (result.worktree / f"runs/{TID}/work/fit.py").is_file()
    assert (result.worktree / f"runs/{TID}/tests/test_fit.py").is_file()
    assert not (result.worktree / f"runs/{TID}/runs").exists()
    assert verify_task(settings, conn, TID)["verdict"] == "ACCEPTED"
    rec = receipt_of(result)
    assert all(p.startswith(f"runs/{TID}/") for p in rec["changed_files"])


def test_worker_follows_prescribed_unbounded_fit_recipe(settings, conn, monkeypatch):
    from pilot.verify import verify_task

    monkeypatch.setenv("FAKE_CODEX_MODE", "prescribed_fit")
    add_task(conn)
    result = run_once(settings, conn)
    assert result.status == "completed", result.reason
    assert verify_task(settings, conn, TID)["verdict"] == "ACCEPTED"
