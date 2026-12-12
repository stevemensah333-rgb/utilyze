"""Explicit preparation of a trusted verifier snapshot; never copies worker data or keys."""

from __future__ import annotations

import hashlib
import importlib.metadata
import shutil
import sqlite3
from pathlib import Path

from pilot.config import CODE_ROOT, Settings


def prepare_runtime(settings: Settings, conn: sqlite3.Connection) -> Path:
    target = settings.state_dir / "q4-runtime"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, mode=0o700)
    for name in ("pilot", "schemas", "tasks"):
        shutil.copytree(
            CODE_ROOT / name, target / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
    for name in (
        "jsonschema",
        "attrs",
        "referencing",
        "rpds-py",
        "jsonschema-specifications",
        "typing-extensions",
        "pyyaml",
    ):
        distribution = importlib.metadata.distribution(name)
        for rel in distribution.files or []:
            if ".." in rel.parts or "__pycache__" in rel.parts or rel.suffix == ".pyc":
                continue
            source = Path(distribution.locate_file(rel))
            if source.is_file():
                destination = target / str(rel)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
    digest = runtime_digest(target)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS verifier_runtime "
        "(id INTEGER PRIMARY KEY, path TEXT, digest TEXT)"
    )
    conn.execute("INSERT OR REPLACE INTO verifier_runtime VALUES (1,?,?)", (str(target), digest))
    return target


def runtime_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise OSError("verifier runtime contains a symlink")
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()
