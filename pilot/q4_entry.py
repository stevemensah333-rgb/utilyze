"""Isolated verifier entry point. This file executes only from the trusted clone snapshot."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilot.config import Settings  # noqa: E402
from pilot.verify import verify_checkout  # noqa: E402


def main() -> None:
    payload = json.load(sys.stdin)
    values = payload["settings"]
    for key in ("repo_root", "state_dir", "worktree_root", "worker_venv", "worker_python"):
        values[key] = Path(values[key])
    values["codex_cmd"] = tuple(values["codex_cmd"])
    result = verify_checkout(
        Settings(**values),
        payload["identity"],
        Path(payload["checkout"]),
        payload["truth"],
        payload.get("truth_error"),
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
