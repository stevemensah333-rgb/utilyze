"""Receipt model: hashing, artifact listing, schema validation, writing."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path, PurePosixPath

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from pilot import config


class ReceiptError(Exception):
    """A receipt or artifact path is invalid; the message is the reason."""


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = json.loads(config.schema_path("receipt.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def list_artifacts(root: Path, rel_paths: Iterable[str]) -> list[dict]:
    out: dict[str, str] = {}
    for rel in rel_paths:
        norm = rel.replace("\\", "/")
        p = PurePosixPath(norm)
        if p.is_absolute() or (len(norm) > 1 and norm[1] == ":") or ".." in p.parts:
            raise ReceiptError(f"artifact path not allowed: {rel!r}")
        posix = p.as_posix()
        full = Path(root) / posix
        if not full.is_file():
            raise ReceiptError(f"artifact not found: {rel}")
        if not full.resolve().is_relative_to(Path(root).resolve()):
            raise ReceiptError(f"artifact resolves outside root: {rel}")
        out[posix] = sha256_file(full)
    return [{"path": k, "sha256": out[k]} for k in sorted(out)]


def _json_path(parts: Iterable[object]) -> str:
    s = "$"
    for part in parts:
        s += f"[{part}]" if isinstance(part, int) else f".{part}"
    return s


def validate_receipt(data: dict) -> None:
    errors = list(_validator().iter_errors(data))
    if not errors:
        return
    shortest = min(len(e.absolute_path) for e in errors)
    candidates = [e for e in errors if len(e.absolute_path) == shortest]
    err = best_match(candidates) or candidates[0]
    raise ReceiptError(f"receipt invalid at {_json_path(err.absolute_path)}: {err.message}")


def write_receipt(path: Path, data: dict) -> None:
    validate_receipt(data)
    try:
        text = json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
    except ValueError as exc:
        raise ReceiptError(f"receipt not serialisable: {exc}") from exc
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
