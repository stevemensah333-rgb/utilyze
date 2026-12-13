"""Instance-bound process ownership; these tests never invoke real Codex."""

import json
import os
import signal
import subprocess
import sys
import time
from unittest.mock import patch

import pytest

from pilot.supervision import (
    Control,
    OwnershipError,
    launch,
    read_completion,
    request_stop,
)


def command(tmp_path, body):
    path = tmp_path / "owned_child.py"
    path.write_text(body)
    return [sys.executable, str(path)]


def start(tmp_path, args, **callbacks):
    return launch(
        args,
        cwd=tmp_path,
        stdout_path=tmp_path / "events",
        stderr_path=tmp_path / "errors",
        timeout_s=5,
        env=dict(os.environ),
        **callbacks,
    )


def test_ownership_saved_before_child_can_start(tmp_path):
    marker = tmp_path / "started"
    controls = []
    order = []

    def owned(control):
        assert isinstance(control, Control)
        assert not marker.exists()
        controls.append(control)
        order.append("owned")

    def started(pid):
        order.append("started")
        assert controls and pid > 0

    result = start(
        tmp_path,
        command(tmp_path, f'from pathlib import Path\nPath({str(marker)!r}).write_text("yes")'),
        on_owned=owned,
        on_start=started,
    )
    assert result.exit_code == 0 and result.stopped
    assert marker.read_text() == "yes"
    assert order == ["owned", "started"]
    assert read_completion(controls[0]).stopped


def test_callback_failure_before_activation_never_starts_child(tmp_path):
    marker = tmp_path / "started"

    def owned(control):
        raise RuntimeError("ownership database unavailable")

    with pytest.raises(RuntimeError, match="ownership database unavailable"):
        start(
            tmp_path,
            command(tmp_path, f'from pathlib import Path\nPath({str(marker)!r}).write_text("bad")'),
            on_owned=owned,
        )
    assert not marker.exists()


def test_wrong_instance_cannot_stop_owned_process(tmp_path):
    import concurrent.futures
    import threading
    from dataclasses import replace

    controls = []
    started = threading.Event()

    def owned(control):
        controls.append(control)

    with concurrent.futures.ThreadPoolExecutor() as pool:
        future = pool.submit(
            start,
            tmp_path,
            command(tmp_path, "import time\ntime.sleep(20)"),
            on_owned=owned,
            on_start=lambda pid: started.set(),
        )
        assert started.wait(5)
        wrong = replace(controls[0], token="0" * 64)
        try:
            with pytest.raises(OwnershipError):
                request_stop(wrong)
        finally:
            request_stop(controls[0])
        assert future.result(timeout=5).stopped


def test_stale_control_does_not_signal_any_numeric_pid(tmp_path):
    control = Control(port=1, token="1" * 64, completion_path=tmp_path / "missing.json")
    with patch("os.killpg") as signal_group:
        with patch("os.kill") as signal_process:
            with pytest.raises(OwnershipError):
                request_stop(control)
    signal_group.assert_not_called()
    signal_process.assert_not_called()


def test_completion_is_bound_to_instance_and_cannot_be_forged(tmp_path):
    from dataclasses import replace

    controls = []
    start(tmp_path, command(tmp_path, "pass"), on_owned=controls.append)
    control = controls[0]
    with pytest.raises(OwnershipError):
        read_completion(replace(control, token="0" * 64))
    data = json.loads(control.completion_path.read_text())
    data["payload"]["exit_code"] = 123
    control.completion_path.write_text(json.dumps(data))
    with pytest.raises(OwnershipError):
        read_completion(control)


@pytest.mark.skipif(os.name == "nt", reason="POSIX controlled runner crash")
def test_hard_crash_during_ownership_callback_cannot_launch_child(tmp_path):
    marker = tmp_path / "child-started"
    script = tmp_path / "runner.py"
    script.write_text(
        """import os, signal, sys
from pathlib import Path
from pilot.supervision import launch
root = Path(sys.argv[1])
def die(control):
    os.kill(os.getpid(), signal.SIGKILL)
body = 'import sys; from pathlib import Path; Path(sys.argv[1]).write_text("bad")'
launch([sys.executable, '-c', body, str(root / 'child-started')],
       cwd=root, stdout_path=root/'events', stderr_path=root/'errors', timeout_s=10,
       env=dict(os.environ), on_owned=die)
""".replace("'-c', 'from pathlib", "'-c', 'import sys; from pathlib")
    )
    p = subprocess.Popen([sys.executable, str(script), str(tmp_path)], stdin=subprocess.DEVNULL)
    assert p.wait(timeout=10) == -signal.SIGKILL
    time.sleep(0.2)
    assert not marker.exists()


@pytest.mark.skipif(os.name == "nt", reason="POSIX process-group permission failure")
def test_permission_error_with_live_members_is_not_cleanup_success(tmp_path):
    from pilot.supervision import _ContainedChild

    with (tmp_path / "o").open("wb") as out, (tmp_path / "e").open("wb") as err:
        child = _ContainedChild(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            cwd=tmp_path,
            out=out,
            err=err,
            env=dict(os.environ),
        )
        child.start()
        try:
            with patch("pilot.supervision.os.killpg", side_effect=PermissionError("denied")):
                with pytest.raises(PermissionError, match="denied"):
                    child.stop()
            assert child.proc.returncode is None  # retained, not reaped/reusable
        finally:
            child.stop()


def test_schema_validation_rejects_invalid_signed_completion(tmp_path):
    import hashlib
    import hmac

    from pilot.supervision import canonical

    token = "1" * 64
    control = Control(port=1, token=token, completion_path=tmp_path / "done.json")
    payload = {"stopped": True}  # authentic MAC cannot substitute for a valid completion
    mac = hmac.new(bytes.fromhex(token), canonical(payload), hashlib.sha256).hexdigest()
    control.completion_path.write_text(json.dumps({"payload": payload, "mac": mac}))
    with pytest.raises(OwnershipError):
        read_completion(control)


@pytest.mark.skipif(os.name == "nt", reason="POSIX monitor setup failure")
def test_monitor_failure_keeps_child_owned_until_cleanup(tmp_path):
    from pilot.supervision import _ContainedChild

    with (tmp_path / "o").open("wb") as out, (tmp_path / "e").open("wb") as err:
        child = _ContainedChild(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            cwd=tmp_path,
            out=out,
            err=err,
            env=dict(os.environ),
        )
        try:
            assert child.proc is None  # configuration cannot execute until explicit start
            with patch(
                "pilot.supervision._ExitMonitor", side_effect=OwnershipError("monitor unavailable")
            ):
                with pytest.raises(OwnershipError, match="monitor unavailable"):
                    child.start()
            assert child.proc is not None and child.proc.returncode is None
        finally:
            child.stop()


@pytest.mark.skipif(os.name == "nt", reason="POSIX unreaped child identity")
def test_group_owner_is_not_reaped_before_cleanup_and_never_resignaled(tmp_path):
    from pilot.supervision import _ContainedChild

    with (tmp_path / "o").open("wb") as out, (tmp_path / "e").open("wb") as err:
        child = _ContainedChild(
            [sys.executable, "-c", "pass"], cwd=tmp_path, out=out, err=err, env=dict(os.environ)
        )
        child.start()
        try:
            deadline = time.monotonic() + 5
            while not child.exited() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert child.exited() and child.proc.returncode is None
            real_kill = os.killpg
            signaled = []

            def owned_signal(pid, sig):
                assert child.proc.returncode is None  # original lifetime is still held
                assert pid == child.proc.pid
                signaled.append(pid)
                real_kill(pid, sig)

            with patch("pilot.supervision.os.killpg", side_effect=owned_signal):
                assert child.stop() == 0
            assert signaled == [child.proc.pid]
            with patch(
                "pilot.supervision.os.killpg", side_effect=AssertionError("stale ID signal")
            ):
                assert child.stop() == 0
        finally:
            child.stop()


def test_worktree_cannot_replace_supervisor_dependencies(tmp_path):
    marker = tmp_path / "untrusted-import"
    (tmp_path / "jsonschema.py").write_text(
        f'from pathlib import Path\nPath({str(marker)!r}).write_text("bad")\n'
        'raise RuntimeError("untrusted worktree dependency")\n'
    )
    result = launch(
        [sys.executable, "-c", "pass"],
        cwd=tmp_path,
        stdout_path=tmp_path / "events",
        stderr_path=tmp_path / "errors",
        timeout_s=5,
        env=dict(os.environ, PYTHONPATH=str(tmp_path)),
    )
    assert result.exit_code == 0 and not marker.exists()


def test_generic_supervisor_cannot_bypass_real_codex_test_tripwire(tmp_path):
    with patch("pilot.supervision.subprocess.Popen", side_effect=AssertionError("must not spawn")):
        with pytest.raises(OwnershipError, match="real codex called under pytest"):
            launch(
                ["codex", "exec", "prompt"],
                cwd=tmp_path,
                stdout_path=tmp_path / "o",
                stderr_path=tmp_path / "e",
                timeout_s=5,
                env=dict(os.environ),
            )


@pytest.mark.skipif(os.name == "nt", reason="POSIX foreground signal isolation")
def test_supervisor_survives_runner_foreground_signal_group(tmp_path):
    def owned(control):
        assert os.getpgid(control.supervisor_pid) != os.getpgrp()

    result = start(tmp_path, command(tmp_path, "pass"), on_owned=owned)
    assert result.stopped


def test_windows_supervision_is_unsupported(tmp_path):
    with patch("pilot.supervision.os") as operating_system:
        operating_system.name = "nt"
        with pytest.raises(OwnershipError, match="unsupported platform: Windows"):
            start(tmp_path, [sys.executable, "-c", "raise SystemExit('must not run')"])
