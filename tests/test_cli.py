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
    assert out["cwd"] == str(settings.worktree_root / "logistic_fit-DRYRUN")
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
