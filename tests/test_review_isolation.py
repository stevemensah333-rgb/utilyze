from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import pytest

from pilot.config import load_settings


def test_exports_scrub_key_contents_and_encoded_paths(temp_repo):
    from pilot.dashboard import write_dashboard
    from pilot.reporting import write_report

    s = load_settings()
    s.state_dir.mkdir()
    key = b"0123456789ABCDEF0123456789ABCDEF"
    s.secret_path.write_bytes(key)
    forms = [key.decode(), key.hex(), base64.b64encode(key).decode()]
    payload = " ".join(forms) + r" /Users\/Alice/private \\server\Users\Bob\private"
    (s.repo_root / "reports").mkdir()
    (s.repo_root / "reports/q1.md").write_text(payload)
    for path in (write_report(s, usage_notes=[payload]), write_dashboard(s)):
        text = path.read_text()
        assert all(value not in text for value in forms)
        assert "Alice" not in text and "Bob" not in text
        assert "REDACTED_SECRET" in text


def test_anchored_reader_cannot_follow_swapped_parent(tmp_path, monkeypatch):
    from pilot.verify import _read_capped

    root = (tmp_path / "root").resolve()
    inside = root / "runs"
    inside.mkdir(parents=True)
    (inside / "value.json").write_text("inside")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "value.json").write_text("PRIVATE_OUTSIDE")
    actual_open = os.open
    swapped = False

    def swap(path, flags, *args, **kwargs):
        nonlocal swapped
        if str(path).endswith("value.json") and not swapped:
            swapped = True
            inside.rename(root / "old-runs")
            inside.symlink_to(outside, target_is_directory=True)
        return actual_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap)
    data, error = _read_capped(root, "runs/value.json", 100)
    assert data != b"PRIVATE_OUTSIDE"
    assert data == b"inside" or error is not None


def test_huge_valid_number_cannot_crash_metrics():
    from pilot.reporting import _number

    assert _number(10**500) is None


@pytest.mark.skipif(sys.platform != "darwin", reason="native isolation requires macOS sandbox-exec")
def test_native_policy_denies_original_reads_in_children(tmp_path):
    import subprocess

    from pilot.isolation import sandbox_command

    allowed = (tmp_path / "allowed").resolve()
    allowed.mkdir()
    outside = (tmp_path / "original").resolve()
    outside.write_text("ORIGINAL_PRIVATE")
    code = (
        "import pathlib,subprocess,sys\n"
        "p=pathlib.Path(sys.argv[1])\n"
        "try: p.read_text()\n"
        "except PermissionError: pass\n"
        "else: raise SystemExit('original read allowed')\n"
        "r=subprocess.run([sys.executable,'-I','-c',"
        "'import pathlib,sys;pathlib.Path(sys.argv[1]).read_text()',str(p)],"
        "capture_output=True)\n"
        "assert r.returncode != 0\n"
        "pathlib.Path(sys.argv[2]).write_text('ok')\n"
    )
    command = sandbox_command(
        [
            str(Path(sys.executable).resolve()),
            "-I",
            "-c",
            code,
            str(outside),
            str(allowed / "marker"),
        ],
        read_roots=[allowed],
        write_roots=[allowed],
        directory=allowed,
    )
    result = subprocess.run(command, cwd=allowed, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (allowed / "marker").read_text() == "ok"


def test_unpadded_key_encodings_are_scrubbed(temp_repo):
    from pilot.reporting import collect_snapshot

    s = load_settings()
    s.state_dir.mkdir()
    key = b"\xfb\xff" * 16
    s.secret_path.write_bytes(key)
    forms = [
        base64.b64encode(key).decode().rstrip("="),
        base64.urlsafe_b64encode(key).decode().rstrip("="),
    ]
    (s.repo_root / "reports").mkdir()
    (s.repo_root / "reports/q1.md").write_text(" ".join(forms))
    text = str(collect_snapshot(s))
    assert all(form not in text for form in forms)


def test_privacy_read_failure_is_not_missing_key(temp_repo, monkeypatch):
    from pilot import reporting

    s = load_settings()
    monkeypatch.setattr(reporting, "_read_capped", lambda *args: (None, "permission denied"))
    with pytest.raises(OSError, match="privacy key"):
        reporting.secret_markers(s)
