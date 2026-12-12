from __future__ import annotations

import json
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

from pilot.admit import Decision, TaskRequest
from pilot.config import load_settings
from pilot.queue import connect, submit
from pilot.runner import run_once
from pilot.verify import verify_task


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attributes = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)


def test_dashboard_fake_outcomes_are_read_only_and_offline(temp_repo, monkeypatch):
    from pilot.dashboard import write_dashboard

    s = load_settings()
    with connect(s.db_path) as c:
        for n, mode in enumerate(("success", "wrong_answer", "fail", "hang"), 1):
            tid = f"task{n}"
            submit(
                c,
                tid,
                TaskRequest("G1", "logistic_fit", {"seed": n}, 0),
                Decision(True, ()),
                f"2026-12-12T10:00:0{n}Z",
            )
            monkeypatch.setenv("FAKE_CODEX_MODE", mode)
            result = run_once(replace(s, timeout_s=0.6) if mode == "hang" else s, c)
            if result.status == "completed":
                verify_task(s, c, tid)
    receipt = s.worktree_root / "task1/runs/task1/receipt.json"
    value = json.loads(receipt.read_text())
    value["model"] = '<img src="https://bad.invalid/a" onerror="alert(1)">'
    value["host"] = str(Path.home() / "private/host")
    receipt.write_text(json.dumps(value))
    before = s.db_path.read_bytes(), receipt.read_bytes()
    path = write_dashboard(s)
    text = path.read_text()
    parsed = Elements()
    parsed.feed(text)
    assert path == s.repo_root / "reports/dashboard.html"
    assert all(
        t in text
        for t in (
            "task1",
            "task2",
            "task3",
            "task4",
            "ACCEPTED",
            "REJECTED",
            "failed",
            "interrupted",
            "25.0%",
            "Q1",
            "Q4",
        )
    )
    assert all(
        word in text
        for word in (
            "Attempt",
            "Slot",
            "Duration",
            "Tokens",
            "Model",
            "Verdict reasons",
            "Receipt fields",
            "Changed files",
        )
    )
    assert "&lt;img" in text and str(Path.home()) not in text
    assert not set(parsed.tags) & {"script", "button", "form", "link", "iframe", "img", "object"}
    assert not any(k.startswith("on") or k in ("src", "action") for k, v in parsed.attributes)
    assert not any(k == "href" and not v.startswith("#") for k, v in parsed.attributes)
    assert "control_token" not in text
    assert (s.db_path.read_bytes(), receipt.read_bytes()) == before
    assert len([tag for tag in parsed.tags if tag == "section"]) >= 4


def test_dashboard_cli_empty_state_no_database(temp_repo, capsys):
    from pilot.cli import main

    assert main(["dashboard"]) == 0
    s = load_settings()
    assert not s.db_path.exists()
    text = (s.repo_root / "reports/dashboard.html").read_text()
    assert "No tasks recorded" in text and "NOT RUN" in text
    assert "dashboard.html" in capsys.readouterr().out
