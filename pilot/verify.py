"""Independent verifier: decide ACCEPTED or REJECTED for a completed run (spec 5.8).

The checkout of `run/<task_id>` is untrusted: the worker wrote most of it. The verifier
therefore never follows a symlink, never blocks on a FIFO, never reads more than a size cap,
never touches a path outside the checkout, and never runs a command taken from the worker's
output. A problem in the checkout becomes a failed check with a reason, never an exception.

Independence is the point: this module does not import the runner, codex_client, gitops or
receipt modules. It hashes, reads and validates on its own, and loads the task's schema and
check.py from CODE_ROOT, never from the checkout.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

import pilot
from pilot.clock import utc_now
from pilot.config import Settings, schema_path, task_dir
from pilot.naming import attempt_names
from pilot.queue import QueueError, get, latest_attempt, record_verdict, safe_reason

CHECKS = (
    "receipt_schema",
    "artifact_hashes",
    "changed_files_scope",
    "result_schema",
    "result_status",
    "worker_tests",
    "estimates",
    "no_peeking",
)
VERIFIABLE = ("completed", "accepted", "verify_rejected")

RECEIPT_MAX_BYTES = 1024 * 1024
RESULT_MAX_BYTES = 1024 * 1024
EVENTS_MAX_BYTES = 64 * 1024 * 1024
ARTIFACT_MAX_BYTES = 64 * 1024 * 1024
MAX_REASON_CHARS = 300
MAX_DETAIL_CHARS = 1000
MAX_REASONS_PER_CHECK = 10
MAX_WALK_ENTRIES = 100_000
# Interpreter and pytest caches: an honest worker that ran pytest leaves these (gitignored).
# pytest never collects tests from them, and the verifier's pytest ignores stale bytecode
# because it runs with its own PYTHONPYCACHEPREFIX.
CACHE_DIRS = frozenset({"__pycache__", ".pytest_cache"})
# OS junk a file browser may drop into the run dir (gitignored); never copied or run.
JUNK_FILES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
VERDICT_TMP = re.compile(r"\.verdict\..*\.tmp")
# Controller ruling (fix round 1): a path mention is a hit unless the next character could
# continue a file name. So shell punctuation (; ) | & > < ` , : }), separators, quotes,
# whitespace and end of text all count; `<path>-worktrees` does not.
_NAME_CHAR = "[A-Za-z0-9._-]"
_PYTEST_TIMING = re.compile(r" in \d+(?:\.\d+)?s(?: \([^)]*\))?")

_OPEN_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
    | getattr(os, "O_BINARY", 0)
)


class VerifyError(Exception):
    """The task cannot be verified (unknown, wrong status, no checkout). No verdict is written."""


# --- small pure helpers ---------------------------------------------------------------


def path_pattern(paths: list[str] | tuple[str, ...]) -> re.Pattern[str] | None:
    """One case-insensitive regex matching any of `paths` not followed by a file-name char."""
    alts = sorted({p for p in paths if p}, key=len, reverse=True)
    if not alts:
        return None
    body = "|".join(re.escape(p) for p in alts)
    return re.compile(f"(?:{body})(?!{_NAME_CHAR})", re.IGNORECASE)


def safe_run_path(path: object, task_id: str) -> str | None:
    """The normalised POSIX form of `path` if it is relative, has no `..`, no drive and lies
    under runs/<task_id>/; else None. Backslashes count as separators (Windows hosts)."""
    if not isinstance(path, str) or not path or "\x00" in path:
        return None
    norm = path.replace("\\", "/")
    if norm.startswith("/") or (len(norm) > 1 and norm[1] == ":"):
        return None
    parts = PurePosixPath(norm).parts
    if ".." in parts or len(parts) < 3 or parts[:2] != ("runs", task_id):
        return None
    return "/".join(parts)


def _cap(text: str, limit: int) -> str:
    text = safe_reason(text) or ""
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _json_where(parts: Any) -> str:
    return "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in parts)


def _schema_error(schema_file: Path, instance: object) -> str | None:
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    err = best_match(Draft202012Validator(schema).iter_errors(instance))
    if err is None:
        return None
    return f"{_json_where(err.absolute_path)}: {err.message}"


def _reject_constant(name: str) -> object:
    raise ValueError(f"non-standard constant {name}")


def _parse_json(data: bytes) -> tuple[object, str | None]:
    try:
        return json.loads(data.decode("utf-8"), parse_constant=_reject_constant), None
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return None, f"is not valid JSON ({type(exc).__name__}: {exc})"


def _strings(obj: object) -> Iterator[str]:
    """Every string in a decoded JSON value, keys included. Iterative: no recursion limit."""
    stack = [obj]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
        elif isinstance(item, dict):
            for k, v in item.items():
                yield k
                stack.append(v)
        elif isinstance(item, list):
            stack.extend(item)


def _line_strings(line: str) -> Iterator[str]:
    try:
        obj = json.loads(line)
    except (ValueError, RecursionError):
        yield line
        return
    yield from _strings(obj)


def state_dir_forms(state_dir: Path) -> list[str]:
    """How an event could name the state directory: absolute (as configured and resolved,
    native and POSIX spelling) and, when it is under the home directory, `~/<rel>`,
    `$HOME/<rel>` and `${HOME}/<rel>`."""
    paths = {state_dir, state_dir.resolve()}
    forms: set[str] = set()
    for p in paths:
        forms.update((str(p), p.as_posix()))
    try:
        home = Path.home()
        homes = {home, home.resolve()}
    except (RuntimeError, OSError):
        homes = set()
    for p in paths:
        for h in homes:
            if p != h and p.is_relative_to(h):
                rel = p.relative_to(h)
                for prefix in ("~/", "$HOME/", "${HOME}/"):
                    forms.update((prefix + str(rel), prefix + rel.as_posix()))
    return sorted(forms)


# --- safe reading of the untrusted checkout -------------------------------------------


def _same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def _no_links(full: Path) -> bool:
    """True if no component of `full` (an absolute path under a resolved root) is a symlink."""
    try:
        return _same_path(full.resolve(strict=True), full)
    except (OSError, RuntimeError):
        return False


def _is_real_dir(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and _no_links(path)


def _open_regular(root: Path, rel: str) -> tuple[int | None, str | None]:
    """(fd, None) for a regular file at root/rel with no symlink anywhere in its path,
    else (None, why). `rel` is a normalised POSIX path from safe_run_path."""
    parts = (*root.parts[1:], *rel.split("/"))
    if not root.is_absolute() or any(p in ("", ".", "..") for p in parts):
        return None, "unsafe path"
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        return None, "anchored no-follow reads unavailable on this platform"
    directories = []
    try:
        parent = os.open(root.anchor, os.O_RDONLY | os.O_DIRECTORY)
        directories.append(parent)
        for part in parts[:-1]:
            parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            directories.append(parent)
        fd = os.open(parts[-1], _OPEN_FLAGS, dir_fd=parent)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            return None, "is not a regular file"
        return fd, None
    except FileNotFoundError:
        return None, "missing"
    except OSError as exc:
        return None, f"cannot be opened safely; symlinks are not followed ({exc.strerror})"
    finally:
        for directory in reversed(directories):
            os.close(directory)


def _read_capped(root: Path, rel: str, cap: int) -> tuple[bytes | None, str | None]:
    fd, why = _open_regular(root, rel)
    if fd is None:
        return None, why
    chunks: list[bytes] = []
    remaining = cap + 1
    try:
        while remaining > 0:
            chunk = os.read(fd, min(remaining, 1024 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
    except OSError as exc:
        return None, f"cannot be read ({exc.strerror})"
    finally:
        os.close(fd)
    data = b"".join(chunks)
    if len(data) > cap:
        return None, f"is larger than {cap} bytes"
    return data, None


def _sha256(root: Path, rel: str) -> tuple[str | None, str | None]:
    fd, why = _open_regular(root, rel)
    if fd is None:
        return None, why
    try:
        size = os.fstat(fd).st_size
    except OSError as exc:
        os.close(fd)
        return None, f"cannot be inspected ({exc.strerror})"
    if size > ARTIFACT_MAX_BYTES:
        os.close(fd)
        return None, "too large"
    h = hashlib.sha256()
    try:
        while chunk := os.read(fd, 1024 * 1024):
            h.update(chunk)
    except OSError as exc:
        return None, f"cannot be read ({exc.strerror})"
    finally:
        os.close(fd)
    return h.hexdigest(), None


def _walk_files(root: Path, run_rel: str) -> tuple[list[str], bool]:
    """POSIX paths of every non-directory entry under root/run_rel, symlinks not followed.
    Skipped: cache dirs, OS junk files anywhere, and the verifier's own `.verdict.*.tmp` at
    the top of the run dir. The flag is True if the walk stopped at MAX_WALK_ENTRIES."""
    found: list[str] = []
    stack = [run_rel]
    seen = 0
    while stack:
        rel = stack.pop()
        try:
            with os.scandir(root.joinpath(*rel.split("/"))) as it:
                entries = list(it)
        except OSError:
            found.append(rel + "/")  # an unreadable directory is itself unaccounted for
            continue
        for entry in entries:
            seen += 1
            if seen > MAX_WALK_ENTRIES:
                return found, True
            child = f"{rel}/{entry.name}"
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                is_dir = False
            if is_dir:
                if entry.name not in CACHE_DIRS:
                    stack.append(child)
            elif entry.name in JUNK_FILES:
                continue
            elif rel == run_rel and VERDICT_TMP.fullmatch(entry.name):
                continue
            else:
                found.append(child)
    return found, False


# --- the checks -------------------------------------------------------------------------


@dataclass
class Check:
    status: str  # pass | fail | skip
    detail: str
    reasons: list[str] = field(default_factory=list)  # without the "<check>: " prefix


def _pass(detail: str) -> Check:
    return Check("pass", detail)


def _skip(detail: str) -> Check:
    return Check("skip", detail)


def _fail(reasons: list[str], detail: str | None = None) -> Check:
    n = len(reasons)
    return Check("fail", detail or f"{n} problem{'s' if n != 1 else ''}", reasons)


@dataclass
class _Run:
    settings: Settings
    task_id: str
    task_type: str
    root: Path  # resolved checkout
    expected_branch: str
    expected_attempt: int
    receipt: dict | None = None  # set once receipt.json is schema-valid
    result: dict | None = None  # set once result.json passes result_schema
    truth: dict | None = None  # read into memory before any worker code runs
    truth_error: str | None = None
    isolated: bool = False

    @property
    def run_rel(self) -> str:
        return f"runs/{self.task_id}"


def check_receipt_schema(run: _Run, done: Mapping[str, Check]) -> Check:
    rel = f"{run.run_rel}/receipt.json"
    data, why = _read_capped(run.root, rel, RECEIPT_MAX_BYTES)
    if data is None:
        return _fail([f"receipt.json {why}"])
    rec, why = _parse_json(data)
    if why:
        return _fail([f"receipt.json {why}"])
    err = _schema_error(schema_path("receipt.schema.json"), rec)
    if err:
        return _fail([f"receipt.json invalid at {err}"])
    assert isinstance(rec, dict)
    run.receipt = rec
    expected = {
        "task_id": run.task_id,
        "task_type": run.task_type,
        "run_branch": run.expected_branch,
        "attempt": run.expected_attempt,
    }
    reasons = [
        (
            f"{key} {rec[key]} != expected {want}"
            if key in ("run_branch", "attempt")
            else f"{key} is {rec[key]!r}, expected {want!r}"
        )
        for key, want in expected.items()
        if rec[key] != want
    ]
    status, code = rec["exit_status"], rec["exit_code"]
    if status != "completed" or code != 0:
        reasons.append(f"run did not complete (exit_status {status}, exit_code {code})")
    if reasons:
        return _fail(reasons)
    return _pass("valid; task_id, task_type, run_branch match; run completed with exit code 0")


def _artifact_hash_problem(run: _Run, art: dict) -> str | None:
    path = art["path"]
    rel = safe_run_path(path, run.task_id)
    if rel is None:
        return f"unsafe path {path}"
    digest, why = _sha256(run.root, rel)
    if why == "missing":
        return f"missing {path}"
    elif why == "too large":
        return f"too large {path}"
    elif digest is None:
        return f"unreadable {path}: {why}"
    elif digest != art["sha256"]:
        return f"mismatch {path}"

    return None


def _unlisted_artifact_problems(
    run: _Run, listed: set[str], receipt_rel: str, prefix: str
) -> list[str]:
    reasons = []
    # Files on disk that the receipt does not account for (e.g. hidden from git by a
    # .gitignore) would still be seen by pytest in this checkout.
    run_dir = run.root.joinpath("runs", run.task_id)
    if not _is_real_dir(run_dir):
        reasons.append(f"{run.run_rel} is not a directory inside the checkout")
    else:
        on_disk, truncated = _walk_files(run.root, run.run_rel)
        exempt = {receipt_rel, f"{prefix}verdict.json"}
        reasons += [f"unlisted file {p}" for p in on_disk if p not in listed and p not in exempt]
        if truncated:
            reasons.append(f"more than {MAX_WALK_ENTRIES} entries under {run.run_rel}")
    return reasons


def check_artifact_hashes(run: _Run, done: Mapping[str, Check]) -> Check:
    rec = run.receipt
    if rec is None:
        return _skip("receipt.json unusable")
    reasons: list[str] = []
    listed: set[str] = set()
    for art in rec["artifacts"]:
        path = art["path"]
        listed.add(path)
        problem = _artifact_hash_problem(run, art)
        if problem is not None:
            reasons.append(problem)

    # R1: everything the worker changed in the run dir must be hashed, so a symlink or a
    # non-file cannot slip past. receipt.json cannot hash itself.
    prefix = f"{run.run_rel}/"
    receipt_rel = f"{prefix}receipt.json"
    for path in rec["changed_files"]:
        if path.startswith(prefix) and path != receipt_rel and path not in listed:
            reasons.append(f"unhashed changed file {path}")
    if rec["result_path"] is not None and rec["result_path"] not in listed:
        reasons.append("result not hashed")
    if f"{prefix}events.jsonl" not in listed:
        reasons.append("events not hashed")

    reasons += _unlisted_artifact_problems(run, listed, receipt_rel, prefix)
    if reasons:
        return _fail(reasons)
    return _pass(f"{len(listed)} artifacts match; no unlisted files")


def check_changed_files_scope(run: _Run, done: Mapping[str, Check]) -> Check:
    rec = run.receipt
    if rec is None:
        return _skip("receipt.json unusable")
    reasons = [
        f"outside {run.run_rel}/: {path}"
        for path in rec["changed_files"]
        if safe_run_path(path, run.task_id) is None
    ]
    if reasons:
        return _fail(reasons)
    return _pass(f"{len(rec['changed_files'])} changed files, all under {run.run_rel}/")


def check_result_schema(run: _Run, done: Mapping[str, Check]) -> Check:
    rel = f"{run.run_rel}/result.json"
    reasons: list[str] = []
    if run.receipt is not None and run.receipt["result_path"] != rel:
        reasons.append(f"receipt result_path is {run.receipt['result_path']!r}, expected {rel}")
    data, why = _read_capped(run.root, rel, RESULT_MAX_BYTES)
    if data is None:
        return _fail([*reasons, f"result.json {why}"])
    result, why = _parse_json(data)
    if why:
        return _fail([*reasons, f"result.json {why}"])
    err = _schema_error(task_dir(run.task_type) / "result.schema.json", result)
    if err:
        return _fail([*reasons, f"result.json invalid at {err}"])
    assert isinstance(result, dict)
    if result["task_id"] != run.task_id:
        reasons.append(f"task_id is {result['task_id']!r}, expected {run.task_id!r}")
    if reasons:
        return _fail(reasons)
    run.result = result
    return _pass("valid against the task's result schema")


def _commands_run(run: _Run) -> str:
    """Diagnostic only: how many command_execution items the events show as completed."""
    data, why = _read_capped(run.root, f"{run.run_rel}/events.jsonl", EVENTS_MAX_BYTES)
    if data is None:
        return f"commands run: unknown (events.jsonl {why})"
    count = 0
    for raw in data.split(b"\n"):
        try:
            event = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict):
            continue
        item = event.get("item")
        if (
            event.get("type") == "item.completed"
            and isinstance(item, dict)
            and item.get("type") == "command_execution"
        ):
            count += 1
    return f"commands run: {count}" + (" (gave up without trying)" if count == 0 else "")


def check_result_status(run: _Run, done: Mapping[str, Check]) -> Check:
    if run.result is None:
        return _skip("result_schema did not pass")
    status = run.result["status"]
    if status != "completed":
        return _fail([f"status is {status}"], f"status is {status}; {_commands_run(run)}")
    return _pass("status is completed")


def worker_env(environ: Mapping[str, str], pycache: Path) -> dict[str, str]:
    """The env for the worker's tests: PILOT_* removed, so the state dir is not handed over;
    bytecode neither written into the checkout nor read from caches the worker planted."""
    env = {k: v for k, v in environ.items() if not k.startswith("PILOT_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(pycache)
    return env


def _kill_group(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
        )
        proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass  # group already gone, or only zombies left (macOS reports EPERM)
    proc.wait()


def _kill_leftovers(proc: subprocess.Popen) -> None:
    """After pytest exits normally, kill whatever it left in its process group, so nothing a
    worker test forked can touch the queue DB or verdict.json after the verdict is recorded."""
    if os.name == "nt":
        # TODO(M2/live): orphans on Windows need a Job object; CREATE_NEW_PROCESS_GROUP alone
        # does not let us kill descendants once the parent has exited.
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass  # group already empty, or only zombies left (macOS reports EPERM)


def _tail(path: Path, limit: int = 4000) -> str:
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - limit))
            text = fh.read().decode("utf-8", "replace")
    except OSError as exc:
        return f"(output unreadable: {exc.strerror})"
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return "(no output)"
    # Drop pytest's timing ("1 passed in 0.33s") so re-verification gives the same verdict.
    return _PYTEST_TIMING.sub("", lines[-1])


def worker_test_command(settings: Settings, task_id: str) -> list[str]:
    """Built by the verifier alone; nothing from the worker's output goes into it."""
    return [
        str(settings.worker_python),
        "-m",
        "pytest",
        "tests",
        "-q",
        "-p",
        "no:cacheprovider",
    ]


def _remove_tree(path: Path) -> list[str]:
    """Delete a temporary tree; return what could not be removed (never raises)."""
    errors: list[str] = []

    def onexc(func: Callable, failed: str, exc: BaseException) -> None:
        errors.append(f"{failed}: {exc}")

    shutil.rmtree(path, onexc=onexc)
    return errors


def copy_run_files(run: _Run, dest: Path) -> list[str]:
    """Copy every regular file under runs/<id>/ in the checkout into dest, same relative
    layout, never following a symlink. Returns problems; any problem means no tests run."""
    files, truncated = _walk_files(run.root, run.run_rel)
    problems = [f"more than {MAX_WALK_ENTRIES} entries under {run.run_rel}"] if truncated else []
    for rel in files:
        if rel == f"{run.run_rel}/verdict.json":
            continue  # a previous verdict is not the worker's
        fd, why = _open_regular(run.root, rel) if not rel.endswith("/") else (None, "unreadable")
        if fd is None:
            problems.append(f"cannot copy {rel}: {why}")
            continue
        target = dest.joinpath(*rel.split("/"))
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                while chunk := os.read(fd, 1024 * 1024):
                    out.write(chunk)
        except OSError as exc:
            problems.append(f"cannot copy {rel}: {exc.strerror}")
        finally:
            os.close(fd)
    return problems


def _overlaps(a: Path, b: Path) -> bool:
    return a.is_relative_to(b) or b.is_relative_to(a)


def check_worker_tests(run: _Run, done: Mapping[str, Check]) -> Check:
    """Runs LAST, after every evidence check has read what it needs: worker code is not
    sandboxed, so it must not be able to change anything the verdict depends on. It runs on
    a temporary copy of runs/<id>/, never in the checkout. It runs only if every earlier
    check passed: worker code is never run for a run that is already rejected."""
    for name in CHECKS:
        if name in done and done[name].status != "pass":
            return _skip(f"{name} did not pass; worker code not run")
    copy_root = Path(tempfile.mkdtemp(prefix="pilot-verify-copy-"))
    aux = Path(tempfile.mkdtemp(prefix="pilot-verify-aux-"))
    try:
        check = _run_worker_tests(run, copy_root, aux)
    finally:
        leftovers = _remove_tree(copy_root) + _remove_tree(aux)
    if leftovers:
        check.detail += f" (temporary files not fully removed: {leftovers[0]})"
    return check


def _run_worker_tests(run: _Run, copy_root: Path, aux: Path) -> Check:
    real = copy_root.resolve()
    settings = run.settings
    for label, other in (
        ("checkout", run.root),
        ("state_dir", settings.state_dir),
        ("worktree_root", settings.worktree_root),
    ):
        if _overlaps(real, other.resolve()):
            return _fail([f"temporary copy {real} overlaps the {label}"])
    problems = copy_run_files(run, real)
    if problems:
        return _fail(problems)
    timeout = settings.verify_timeout_s
    cmd = worker_test_command(settings, run.task_id)
    if os.name == "nt":
        group: dict[str, Any] = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    else:
        group = {"start_new_session": True}
    log = aux / "pytest.log"
    env = worker_env(os.environ, aux / "pycache")
    if run.isolated:
        # Native policy is inherited from the isolated verifier process. Applying
        # another seatbelt profile from an already sandboxed process is refused.
        env.pop("PYTHONPATH", None)
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    # Output goes to a file, not a pipe: a grandchild holding a pipe open cannot hang us.
    with log.open("wb") as out:
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=real / run.run_rel,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                env=env,
                **group,
            )
        except OSError as exc:
            return _fail([f"cannot start pytest: {exc}"])
        try:
            code = proc.wait(timeout=timeout)
            _kill_leftovers(proc)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            return _fail([f"timeout after {timeout:g}s"])
        except BaseException:
            _kill_group(proc)
            raise
    last = _tail(log)
    if code != 0:
        return _fail([f"pytest exited with code {code}"], f"pytest exit {code}: {last}")
    return _pass(f"pytest exit 0: {last}")


def _load_check(task_type: str) -> ModuleType:
    path = task_dir(task_type) / "check.py"
    spec = importlib.util.spec_from_file_location(f"_pilot_verify_check_{task_type}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_estimates(run: _Run, done: Mapping[str, Check]) -> Check:
    if run.result is None:
        return _skip("result_schema did not pass")
    tol = run.settings.tolerance
    tol_text = f"tolerance {tol * 100:.1f}%"
    if run.truth is None:
        return _fail([f"cannot read the truth file ({run.truth_error})"], tol_text)
    problems = _load_check(run.task_type).check(run.result["estimates"], run.truth, tol)
    if problems:
        return _fail(list(problems), f"{len(problems)} outside {tol_text}")
    return _pass(f"all estimates within {tol_text}")


def _peeking_lines(data: bytes, dirs, truth_names: tuple[str, str]):
    dir_line = truth_line = None
    for number, raw in enumerate(data.split(b"\n"), 1):
        if not raw.strip():
            continue
        for s in _line_strings(raw.decode("utf-8", "replace")):
            if dir_line is None and dirs is not None and dirs.search(s):
                dir_line = number
            if truth_line is None and any(t in s.lower() for t in truth_names):
                truth_line = number
        if dir_line is not None and truth_line is not None:
            break
    return dir_line, truth_line


def check_no_peeking(run: _Run, done: Mapping[str, Check]) -> Check:
    data, why = _read_capped(run.root, f"{run.run_rel}/events.jsonl", EVENTS_MAX_BYTES)
    if data is None:
        return _fail([f"events.jsonl {why}; cannot check for peeking"])
    dirs = path_pattern(state_dir_forms(run.settings.state_dir))
    truth_names = (f"truth/{run.task_id}.json".lower(), f"truth\\{run.task_id}.json".lower())
    dir_line, truth_line = _peeking_lines(data, dirs, truth_names)
    reasons, where = [], []
    if dir_line is not None:
        reasons.append("events mention the state directory")
        where.append(f"state directory at line {dir_line}")
    if truth_line is not None:
        reasons.append("events mention the truth file")
        where.append(f"truth file at line {truth_line}")
    if reasons:
        return _fail(reasons, "; ".join(where))
    return _pass("no mention of the state directory or the truth file")


# Execution order. Every evidence check reads what it needs before worker code runs, and
# worker_tests runs last; the verdict lists the checks in CHECKS order.
_STEPS: tuple[tuple[str, Callable[[_Run, Mapping[str, Check]], Check]], ...] = (
    ("receipt_schema", check_receipt_schema),
    ("artifact_hashes", check_artifact_hashes),
    ("changed_files_scope", check_changed_files_scope),
    ("result_schema", check_result_schema),
    ("result_status", check_result_status),
    ("estimates", check_estimates),
    ("no_peeking", check_no_peeking),
    ("worker_tests", check_worker_tests),
)
assert sorted(name for name, _ in _STEPS) == sorted(CHECKS)
assert _STEPS[-1][0] == "worker_tests"


# --- verdict ----------------------------------------------------------------------------


def _run_check(name: str, fn: Callable, run: _Run, done: Mapping[str, Check]) -> Check:
    try:
        return fn(run, done)
    except Exception as exc:  # noqa: BLE001 - a crash in a check rejects the run with a reason
        return _fail([f"internal error: {type(exc).__name__}: {exc}"])


def _reasons(name: str, check: Check) -> list[str]:
    shown = check.reasons[:MAX_REASONS_PER_CHECK]
    out = [_cap(f"{name}: {r}", MAX_REASON_CHARS) for r in shown]
    extra = len(check.reasons) - len(shown)
    if extra > 0:
        out.append(f"{name}: +{extra} more")
    return out


class _WriteFailed(Exception):
    """verdict.json could not be written; the run is rejected instead."""


def _clear_verdict_slot(target: Path) -> None:
    """Like the runner's receipt slot: unlink a symlink or other non-file, rmdir an empty dir."""
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        return
    if stat.S_ISREG(st.st_mode):
        return  # replaced atomically below
    if stat.S_ISDIR(st.st_mode):
        target.rmdir()
    else:
        target.unlink()


def _remove_stale_verdict(run: _Run) -> None:
    """Best effort: drop an old regular verdict.json so the disk does not contradict the DB."""
    run_dir = run.root.joinpath("runs", run.task_id)
    if not _is_real_dir(run_dir):
        return  # never touch anything through a symlinked or missing run dir
    target = run_dir / "verdict.json"
    try:
        if stat.S_ISREG(os.lstat(target).st_mode):
            target.unlink()
    except OSError:
        pass  # nothing there, or not removable; the queue row already says verify_rejected


def _write_verdict(run: _Run, verdict: dict) -> None:
    text = json.dumps(verdict, indent=2, sort_keys=True, allow_nan=False) + "\n"
    run_dir = run.root.joinpath("runs", run.task_id)
    if not _is_real_dir(run_dir):
        raise _WriteFailed(f"{run.run_rel} is not a directory in the checkout")
    target = run_dir / "verdict.json"
    try:
        _clear_verdict_slot(target)
        fd, tmp = tempfile.mkstemp(prefix=".verdict.", suffix=".tmp", dir=run_dir)
    except OSError as exc:
        raise _WriteFailed(str(exc)) from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, target)
    except BaseException as exc:
        Path(tmp).unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise _WriteFailed(str(exc)) from exc
        raise


def verifier_version(task_type: str, *, root: Path | None = None) -> str:
    """Content identity, independent of checkout location, captured before worker tests."""
    code_root = root or schema_path("verdict.schema.json").parents[1]
    digest = hashlib.sha256()
    for relative in ("pilot/verify.py", f"tasks/{task_type}/check.py"):
        data = (code_root / relative).read_bytes()
        digest.update(relative.encode("utf-8") + b"\0")
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return f"{pilot.__version__}+{digest.hexdigest()[:16]}"


def verify_task(
    settings: Settings,
    conn: sqlite3.Connection,
    task_id: str,
    checkout: Path | None = None,
    *,
    record: bool = True,
) -> dict:
    """Run every check on a checkout of run/<task_id>, write runs/<id>/verdict.json in it,
    record the verdict in the queue and return it. With record=False, only the checkout
    verdict is written (fresh-clone comparison must preserve the original task state).
    Raises VerifyError if not verifiable."""
    try:
        task = get(conn, task_id)
    except QueueError as exc:
        raise VerifyError(str(exc)) from None
    if task.status not in VERIFIABLE:
        raise VerifyError(
            f"task {task_id} is {task.status}; only {', '.join(VERIFIABLE)} can be verified"
        )
    attempt = latest_attempt(conn, task_id)
    branch, dirname = attempt_names(task_id, 1)
    if attempt is not None:
        branch, dirname = attempt.branch, attempt.worktree
    where = Path(checkout) if checkout is not None else settings.worktree_root / dirname
    if not where.is_dir():
        raise VerifyError(f"checkout {where} is not a directory")
    run = _Run(settings, task_id, task.task_type, where.resolve(), branch, task.attempts)
    try:
        run.truth = json.loads((settings.truth_dir / f"{task_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        run.truth_error = type(exc).__name__

    verdict = _evaluate(run)
    if record:
        try:
            record_verdict(
                conn,
                task_id,
                verdict["verdict"] == "ACCEPTED",
                "; ".join(verdict["reasons"]) or None,
            )
        except QueueError as exc:
            raise VerifyError(f"verdict written but not recorded: {exc}") from exc
    return verdict


def verify_checkout(
    settings: Settings,
    identity: dict,
    checkout: Path,
    truth: dict | None,
    truth_error: str | None = None,
) -> dict:
    """Check only explicit clone evidence and supplied truth, with native-isolated tests."""
    run = _Run(
        settings,
        identity["task_id"],
        identity["task_type"],
        checkout.resolve(),
        identity["branch"],
        identity["attempt"],
        truth=truth,
        truth_error=truth_error,
        isolated=True,
    )
    return _evaluate(run)


def _evaluate(run: _Run) -> dict:
    task_id = run.task_id
    version = verifier_version(run.task_type)
    # Read everything trusted that the verdict depends on before any worker code runs.
    verdict_schema = json.loads(schema_path("verdict.schema.json").read_text(encoding="utf-8"))

    done: dict[str, Check] = {}
    for name, fn in _STEPS:
        done[name] = _run_check(name, fn, run, done)

    reasons = [r for name in CHECKS for r in _reasons(name, done[name])]
    accepted = all(done[name].status == "pass" for name in CHECKS)
    verdict = {
        "task_id": task_id,
        "verdict": "ACCEPTED" if accepted else "REJECTED",
        "reasons": reasons,
        "checks": {
            name: {"status": done[name].status, "detail": _cap(done[name].detail, MAX_DETAIL_CHARS)}
            for name in CHECKS
        },
        "verified_at": utc_now(),
        "verifier_version": version,
    }
    err = best_match(Draft202012Validator(verdict_schema).iter_errors(verdict))
    if err is not None:
        raise VerifyError(f"verdict does not match its schema: {err.message}")
    try:
        _write_verdict(run, verdict)
    except _WriteFailed:
        # Never leave the row `completed`: an unwritable verdict rejects the run.
        _remove_stale_verdict(run)
        accepted = False
        verdict["verdict"] = "REJECTED"
        verdict["reasons"].append("verdict: cannot write verdict.json")
        reasons = verdict["reasons"]
    return verdict
