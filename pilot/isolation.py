"""Fail-closed native filesystem isolation for fresh verification, including descendants."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path


def sandbox_command(
    argv: list[str],
    *,
    read_roots: list[Path],
    write_roots: list[Path],
    directory: Path,
    deny_roots: list[Path] | None = None,
) -> list[str]:
    if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
        raise OSError("fresh verification requires native macOS isolation; unsupported host")
    runtime = [
        Path(p)
        for p in (
            "/System",
            "/usr",
            "/bin",
            "/sbin",
            "/private/etc",
            "/etc",
            "/private/var/db",
            "/Library/Apple",
            "/Library/Frameworks",
            "/opt/homebrew",
        )
    ]
    lines = [
        "(version 1)",
        "(allow default)",
        "(deny network*)",
        "(deny file-read*)",
        "(deny file-write*)",
        "(allow file-read-metadata)",
        '(allow file-read* (literal "/"))',
        '(allow file-read-data file-write-data (subpath "/dev/fd"))',
        '(allow file-read* file-write-data file-ioctl (literal "/dev/dtracehelper"))',
    ]
    roots = runtime + read_roots
    ancestors = {parent for root in roots for parent in root.resolve().parents}
    lines.append(
        "(allow file-read* "
        + " ".join("(literal " + json.dumps(str(parent)) + ")" for parent in sorted(ancestors))
        + ")"
    )
    lines.append(
        "(allow file-read* "
        + " ".join("(subpath " + json.dumps(str(p.resolve())) + ")" for p in roots)
        + ")"
    )
    lines.append(
        '(allow file-read* (literal "/dev/null") (literal "/dev/random") (literal "/dev/urandom"))'
    )
    lines.append(
        '(allow file-write* (literal "/dev/null") '
        + " ".join("(subpath " + json.dumps(str(p.resolve())) + ")" for p in write_roots)
        + ")"
    )
    if deny_roots:
        lines.append(
            "(deny file-read-data "
            + " ".join("(subpath " + json.dumps(str(p.resolve())) + ")" for p in deny_roots)
            + ")"
        )
    profile = directory / "isolation.sb"
    profile.write_text("\n".join(lines), encoding="utf-8")
    return [shutil.which("sandbox-exec"), "-f", str(profile), *argv]
