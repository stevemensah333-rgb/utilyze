"""No tracked file may spell the default state directory the way the verifier's no_peeking
scan would match it. The worker can read every tracked file; if its events then quote one,
an honest run would be rejected.

This file must not contain such a spelling itself, so every path is built at runtime.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from pilot.config import CODE_ROOT
from pilot.verify import path_pattern, state_dir_forms

STATE_NAME = ".utilyze" + "-pilot0"
SKIP = {"uv.lock"}


def _tracked_texts() -> list[tuple[str, str]]:
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=CODE_ROOT,
        capture_output=True,
        check=True,
        stdin=subprocess.DEVNULL,
    ).stdout
    texts = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8")
        if Path(rel).name in SKIP:
            continue
        path = CODE_ROOT / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue  # binary
        try:
            texts.append((rel, data.decode("utf-8")))
        except UnicodeDecodeError:
            continue  # binary
    return texts


def test_tracked_files_are_listed():
    names = {rel for rel, _ in _tracked_texts()}
    assert {"pilot/verify.py", "docs/superpowers/specs/2026-12-12-pilot0-design.md"} <= names


def test_no_tracked_file_spells_the_default_state_dir():
    home = Path.home()
    pattern = path_pattern(state_dir_forms(home / STATE_NAME))
    assert pattern is not None
    absolute = (str(home) + "/" + STATE_NAME).lower()
    hits = []
    for rel, text in _tracked_texts():
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line) or absolute in line.lower():
                hits.append(f"{rel}:{number}")
    assert hits == [], "state-dir spellings in tracked files: " + ", ".join(hits)
