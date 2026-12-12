from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable

from pilot.config import CODE_ROOT, Settings

UV_HINT = "https://docs.astral.sh/uv/getting-started/installation/"


def _run(cmd: list[str]) -> int:
    """Run cmd with output on the terminal. A missing binary is exit 127."""
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL).returncode
    except FileNotFoundError:
        return 127


def build_setup_commands(settings: Settings, uv: str) -> list[list[str]]:
    return [
        [uv, "venv", "--python", "3.12", str(settings.worker_venv)],
        [
            uv,
            "pip",
            "install",
            "--python",
            str(settings.worker_python),
            "-r",
            str(CODE_ROOT / "worker-requirements.txt"),
        ],
    ]


def smoke_command(settings: Settings) -> list[str]:
    return [str(settings.worker_python), "-c", "import numpy, scipy, pytest"]


def _err(message: str) -> None:
    print(message, file=sys.stderr)


def setup_worker_env(
    settings: Settings,
    run: Callable[[list[str]], int] = _run,
    which: Callable[[str], str | None] = shutil.which,
) -> int:
    smoke = smoke_command(settings)
    ready = f"worker env ready: {settings.worker_python}"
    if run(smoke) == 0:
        print(ready)
        return 0
    uv = which("uv")
    if uv is None:
        _err(f"setup-worker-env: uv not found; install it: {UV_HINT}")
        return 1
    for cmd in build_setup_commands(settings, uv):
        code = run(cmd)
        if code != 0:
            _err(f"setup-worker-env: {' '.join(cmd[1:3])} failed (exit {code})")
            return 1
    code = run(smoke)
    if code != 0:
        _err(f"setup-worker-env: smoke check failed (exit {code}): {' '.join(smoke)}")
        return 1
    print(ready)
    return 0
