from __future__ import annotations

import json

from pilot.cli import main
from pilot.config import load_settings
from pilot.queue import connect, list_tasks


def submit_args(*extra: str) -> list[str]:
    return ["submit", "--goal", "G1", "--type", "logistic_fit", *extra]


def test_submit_admitted_then_status(temp_repo, capsys):
    assert main(submit_args("--seed", "7")) == 0
    assert capsys.readouterr().out.strip() == "logistic_fit-0001 admitted"
    assert main(["status"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["task_id", "status", "attempts", "slot", "reason"]
    assert lines[1].split()[:3] == ["logistic_fit-0001", "admitted", "0"]
    assert main(["status", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["task_id"] == "logistic_fit-0001"
    assert rows[0]["params"]["seed"] == 7


def test_submit_explicit_task_id(temp_repo, capsys):
    assert main(submit_args("--seed", "1", "--task-id", "custom-1")) == 0
    assert capsys.readouterr().out.strip() == "custom-1 admitted"


def test_submit_rejected_unknown_goal(temp_repo, capsys):
    code = main(["submit", "--goal", "G9", "--type", "logistic_fit", "--seed", "1"])
    assert code == 1
    assert "logistic_fit-0001 rejected: unknown goal G9" in capsys.readouterr().out
    with connect(load_settings().db_path) as c:
        assert [t.status for t in list_tasks(c)] == ["rejected"]


def test_submit_rejected_nonzero_cost(temp_repo, capsys):
    assert main(submit_args("--seed", "1", "--incremental-cost-usd", "5")) == 1
    assert "rejected" in capsys.readouterr().out


def test_submit_bad_seed_is_usage_error(temp_repo, capsys):
    for bad in ("-1", "abc", "1.5"):
        assert main(submit_args("--seed", bad)) == 2
    capsys.readouterr()
    assert not load_settings().db_path.exists() or not list_tasks(connect(load_settings().db_path))


def test_run_once_empty(temp_repo, capsys):
    assert main(["run", "--once"]) == 0
    assert capsys.readouterr().out.strip() == "no admitted tasks"


def test_run_once_completes_with_fake_codex(temp_repo, capsys):
    assert main(submit_args("--seed", "7")) == 0
    capsys.readouterr()
    assert main(["run", "--once"]) == 0
    assert capsys.readouterr().out.startswith("logistic_fit-0001 completed")
    assert main(["verify", "logistic_fit-0001"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == "logistic_fit-0001 ACCEPTED"


def test_run_once_failure_exit_1(temp_repo, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_CODEX_MODE", "fail")
    assert main(submit_args("--seed", "7")) == 0
    capsys.readouterr()
    assert main(["run", "--once"]) == 1
    assert "logistic_fit-0001 failed" in capsys.readouterr().out


def test_dry_run_prints_real_argv_without_running(monkeypatch, capsys):
    monkeypatch.delenv("PILOT_CODEX_CMD")
    settings = load_settings()
    assert main(["dry-run", "--seed", "3"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert set(out) == {"cwd", "argv", "stdin", "timeout_s", "env_removed"}
    assert out["argv"][:2] == ["codex", "exec"] and "--ignore-user-config" in out["argv"]
    assert out["stdin"] == "DEVNULL" and out["env_removed"] == ["PILOT_*"]
    assert out["timeout_s"] == settings.timeout_s
    assert out["cwd"] == str(
        settings.worktree_root / "logistic_fit-DRYRUN/runs/logistic_fit-DRYRUN"
    )
    assert not settings.db_path.exists()
    assert not settings.state_dir.exists()
    assert not settings.worktree_root.exists()


def test_verify_unknown_task_exit_2(temp_repo, capsys):
    assert main(["verify", "nope-1"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("pilot: error: ") and "unknown task" in err


def test_goals_error_exit_2(temp_repo, capsys):
    (temp_repo / "goals.yaml").write_text("goals: nonsense\n", encoding="utf-8")
    assert main(submit_args("--seed", "1")) == 2
    assert capsys.readouterr().err.startswith("pilot: error: ")


def test_setup_worker_env_wired(temp_repo, monkeypatch):
    import pilot.cli as cli

    monkeypatch.setattr(cli, "setup_worker_env", lambda settings: 7)
    assert main(["setup-worker-env"]) == 7


def test_oserror_and_sqlite_error_are_clean_errors(temp_repo, monkeypatch, capsys):
    import sqlite3

    import pilot.cli as cli

    for exc in (PermissionError("denied"), sqlite3.OperationalError("db locked")):

        def boom(settings, exc=exc):
            raise exc

        monkeypatch.setattr(cli, "setup_worker_env", boom)
        assert main(["setup-worker-env"]) == 2
        err = capsys.readouterr().err
        assert err.startswith("pilot: error: ") and str(exc) in err
        assert "Traceback" not in err


def test_non_finite_cost_is_usage_error(temp_repo, capsys):
    for bad in ("nan", "inf", "-inf"):
        assert main(submit_args("--seed", "1", "--incremental-cost-usd", bad)) == 2
        assert "pilot: error:" in capsys.readouterr().err


def test_submit_refuses_reused_seed(temp_repo, capsys):
    """I3: two runs with one seed share data via the git object store; refuse the second."""
    assert main(submit_args("--seed", "7")) == 0
    capsys.readouterr()
    assert main(submit_args("--seed", "7")) == 2
    captured = capsys.readouterr()
    assert captured.err.strip() == (
        "pilot: error: seed 7 already used for logistic_fit (task logistic_fit-0001)"
    )
    with connect(load_settings().db_path) as c:
        assert [t.task_id for t in list_tasks(c)] == ["logistic_fit-0001"]
    assert main(submit_args("--seed", "8")) == 0


def test_submit_refuses_seed_of_any_status(temp_repo, capsys):
    assert main(["submit", "--goal", "G9", "--type", "logistic_fit", "--seed", "4"]) == 1
    capsys.readouterr()
    assert main(submit_args("--seed", "4")) == 2
    assert "seed 4 already used for logistic_fit (task logistic_fit-0001)" in (
        capsys.readouterr().err
    )


def test_submit_task_id_must_be_safe(temp_repo, capsys):
    """M4: a task id becomes a path and a branch name."""
    for bad in ("../x", "a/b", "a b", "", "x.y"):
        assert main(submit_args("--seed", "1", "--task-id", bad)) == 2, bad
        assert "pilot: error:" in capsys.readouterr().err
    with connect(load_settings().db_path) as c:
        assert list_tasks(c) == []
    assert main(submit_args("--seed", "1", "--task-id", "Ok_id-9")) == 0


def test_workers_bounds(temp_repo, capsys):
    for n in ("0", "3"):
        assert main(["run", "--workers", n]) == 2
        assert "pilot: error: --workers must be between 1 and 2" in capsys.readouterr().err


def test_run_modes_mutually_exclusive(temp_repo, capsys):
    for args in (["run"], ["run", "--once", "--worker"], ["run", "--workers", "2", "--once"]):
        assert main(args) == 2
        assert "pilot: error:" in capsys.readouterr().err


def test_dry_run_resume_prints_resume_argv(monkeypatch, capsys):
    from pilot.runner import RESUME_PROMPT

    monkeypatch.delenv("PILOT_CODEX_CMD")
    sid = "00000000-0000-0000-0000-000000000001"
    assert main(["dry-run", "--resume", sid]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["mode"] == "resume"
    assert data["argv"][:3] == ["codex", "exec", "resume"]
    assert data["argv"][-2] == sid
    assert data["argv"][-1].endswith(RESUME_PROMPT)
    assert data["argv"][-1].count(data["cwd"].replace("\\", "/")) == 1
    assert "--sandbox" not in data["argv"]
    settings = load_settings()
    assert not settings.state_dir.exists() and not settings.worktree_root.exists()


def test_dry_run_resume_rejects_bad_session(temp_repo, capsys):
    assert main(["dry-run", "--resume", "abc"]) == 2
    assert "session" in capsys.readouterr().err


def test_status_runs_lists_attempts(temp_repo, capsys):
    assert main(submit_args("--seed", "1")) == 0
    assert main(["run", "--once"]) == 0
    capsys.readouterr()
    assert main(["status", "--runs"]) == 0
    text = capsys.readouterr().out
    assert "worker_pid" in text and "codex_pid" in text and "outcome" in text
    assert "logistic_fit-0001" in text and "fresh" in text and "completed" in text
    assert main(["status", "--runs", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["attempt"] == 1 and rows[0]["outcome"] == "completed"


def test_run_once_recovers_dead_row(temp_repo, capsys):
    import subprocess
    import sys

    from pilot.clock import utc_now
    from pilot.queue import claim, get

    assert main(submit_args("--seed", "1")) == 0
    settings = load_settings()
    c = connect(settings.db_path)
    child = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL)
    child.wait(timeout=5)
    claim(c, pid=child.pid, ceiling=2, now=utc_now())
    capsys.readouterr()
    assert main(["run", "--once"]) == 0
    assert "recovered logistic_fit-0001 interrupted" in capsys.readouterr().out
    assert get(c, "logistic_fit-0001").attempts == 2
    c.close()


def test_run_once_reports_retained_orphan_cleanup_failure(temp_repo, monkeypatch, capsys):
    from pilot import workers
    from pilot.clock import utc_now
    from pilot.queue import claim, get, update_attempt
    from pilot.recovery import recover

    assert main(submit_args("--seed", "1")) == 0
    settings = load_settings()
    c = connect(settings.db_path)
    claim(c, pid=4242, ceiling=2, now=utc_now())
    update_attempt(
        c,
        "logistic_fit-0001",
        1,
        codex_pid=77,
        supervisor_pid=77,
        control_port=12345,
        control_token="1" * 64,
        control_path=str(settings.state_dir / "proof.json"),
    )

    def cannot_kill(pid):
        raise OSError("cannot kill orphan")

    monkeypatch.setattr(
        workers,
        "recover",
        lambda s, conn: recover(s, conn, alive=lambda p: False, kill=cannot_kill),
    )
    capsys.readouterr()
    assert main(["run", "--once"]) == 1
    out = capsys.readouterr().out
    assert "cannot kill orphan" in out and "slot retained" in out
    assert get(c, "logistic_fit-0001").status == "running"
    c.close()


def test_status_runs_does_not_disclose_supervision_secret(temp_repo, capsys):
    assert main(submit_args("--seed", "51")) == 0
    assert main(["run", "--once"]) == 0
    capsys.readouterr()
    c = connect(load_settings().db_path)
    from pilot.queue import list_attempts

    token = list_attempts(c)[0].control_token
    c.close()
    assert token
    assert main(["status", "--runs", "--json"]) == 0
    output = capsys.readouterr().out
    assert token not in output
    assert "control_token" not in json.loads(output)[0]
