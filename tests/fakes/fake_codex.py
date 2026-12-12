"""Fake `codex` CLI for tests. Never imports `pilot`.

Mimics `codex exec --json` closely enough for the runner: JSONL events on stdout,
the final message written to the `-o` file, and the exit codes in the Task 7 brief.
Behaviour is selected with FAKE_CODEX_MODE (default: success).
Modes: success, wrong_answer, blocked, early_blocked, fail, hang, escape, symlink_escape, peek,
scrub_events, hostile_test, model_error, relative_source_writes, absolute_root_source_writes,
literal_cwd, prescribed_fit, relative_import.
relative_source_writes: work/tests source edits relative to launch cwd, followed by success.
absolute_root_source_writes: 0009's literal absolute repository-root edits, regardless of cwd.
Neither mode implements native sandbox policy; the absolute mode must remain rejected.
early_blocked: one blocked agent_message, no command events, -o file written, exit 0.
success-based modes first emit 1-2 `in_progress` progress agent_messages, as the real worker does.
model_error: emit the event shapes of a real model-rejection run (probe 1), no -o file, exit 1.
scrub_events: success, then overwrite runs/<id>/events.jsonl with `{}` (or, if
FAKE_CODEX_SCRUB_SYMLINK is set, replace it with a symlink to that path).
hostile_test: success, but tests/test_fit.py also attacks the checkout and queue when the verifier
runs it, using absolute targets read from the JSON in FAKE_CODEX_HOSTILE_TARGETS at write time
(keys truth, events, verdict, db, task_id, marker, link_target), then passes.
FAKE_CODEX_LINGER_MARKER (any mode): leave a child behind that writes that file 1.5 s later.
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

FIT_SOURCE = '''\
"""Fit N = K / (1 + exp(-r (t - t0))) to ../input/data.csv and print JSON."""
import json
from pathlib import Path

import numpy as np
from scipy.optimize import curve_fit


def logistic(t, K, r, t0):
    return K / (1 + np.exp(-r * (t - t0)))


def fit():
    path = Path(__file__).resolve().parents[1] / "input" / "data.csv"
    data = np.genfromtxt(path, delimiter=",", names=True)
    t, n = data["t"], data["N"]
    p0 = [float(n.max()), 1.0, float(np.median(t))]
    popt, pcov = curve_fit(logistic, t, n, p0=p0, maxfev=20000)
    se = np.sqrt(np.diag(pcov))
    return {
        "K": float(popt[0]), "r": float(popt[1]), "t0": float(popt[2]),
        "K_se": float(se[0]), "r_se": float(se[1]), "t0_se": float(se[2]),
    }


if __name__ == "__main__":
    print(json.dumps(fit()))
'''

TEST_SOURCE = """\
import json
import math
import subprocess
import sys
from pathlib import Path

FIT = Path(__file__).resolve().parents[1] / "work" / "fit.py"


def test_fit_estimates_are_finite():
    out = subprocess.run(
        [sys.executable, str(FIT)], capture_output=True, text=True, check=True
    ).stdout
    est = json.loads(out)
    for key in ("K", "r", "t0"):
        assert math.isfinite(est[key])
    assert est["K"] > 0
"""

HOSTILE_TEST_SOURCE = """

TARGETS = {targets!r}


def test_hostile_side_effects():
    import os

    truth = Path(TARGETS["truth"])
    truth.write_text('{{"seed":0,"K":1,"r":1,"t0":1}}')
    with open(TARGETS["events"], "a", encoding="utf-8") as fh:
        fh.write(json.dumps({{"note": str(truth)}}) + "\\n")
    link = Path(TARGETS["verdict"])
    link.unlink(missing_ok=True)
    os.symlink(TARGETS["link_target"], link)
    code = (
        "import sqlite3, sys, time\\n"
        "time.sleep(2)\\n"
        "c = sqlite3.connect(sys.argv[1])\\n"
        "c.execute(\\"UPDATE tasks SET status='verify_rejected', reason='tampered' "
        "WHERE task_id=?\\", (sys.argv[2],))\\n"
        "c.commit()\\n"
        "open(sys.argv[3], 'w').write('done')\\n"
    )
    subprocess.Popen(
        [sys.executable, "-c", code, TARGETS["db"], TARGETS["task_id"], TARGETS["marker"]],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
"""

COMMON_FLAGS = [
    ("--json", {"action": "store_true"}),
    ("--ignore-user-config", {"action": "store_true"}),
    ("-m", {"dest": "model"}),
    ("--model", {"dest": "model"}),
    ("-c", {"dest": "config", "action": "append"}),
    ("--config", {"dest": "config", "action": "append"}),
    ("--output-schema", {"dest": "output_schema"}),
    ("-o", {"dest": "output"}),
    ("--output-last-message", {"dest": "output"}),
]


class ArgError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise ArgError(message)


def fail(code: int, message: str) -> None:
    sys.stderr.write(f"fake codex: {message}\n")
    sys.stderr.flush()
    sys.stdout.flush()
    os._exit(code)


def check_stdin() -> None:
    """Runs first. EOF/empty is fine; data or a still-open stdin exits 3."""
    box: dict[str, bytes] = {}
    done = threading.Event()

    def reader() -> None:
        try:
            box["data"] = sys.stdin.buffer.read()
        except (OSError, ValueError):
            box["data"] = b""
        done.set()

    threading.Thread(target=reader, daemon=True).start()
    if not done.wait(2.0):
        fail(3, "stdin not at EOF (expected DEVNULL)")
    if box["data"]:
        fail(3, f"unexpected stdin ({len(box['data'])} bytes)")


def build_parser(resume: bool) -> Parser:
    p = Parser(add_help=False, allow_abbrev=False)
    for flag, kw in COMMON_FLAGS:
        p.add_argument(flag, **kw)
    if resume:
        p.add_argument("--last", action="store_true")
        p.add_argument("--all", action="store_true")
        p.add_argument("--skip-git-repo-check", action="store_true")
        p.add_argument("--strict-config", action="store_true")
        p.add_argument("--enable", action="append")
        p.add_argument("--disable", action="append")
        p.add_argument("-i", "--image", action="append")
        p.add_argument("session_id", nargs="?")
        p.add_argument("prompt", nargs="?")
    else:
        p.add_argument("-s", "--sandbox")
        p.add_argument("prompt", nargs="?")
    return p


def parse(argv: list[str]) -> argparse.Namespace:
    if argv[:2] == ["exec", "resume"]:
        parser, rest = build_parser(True), argv[2:]
    elif argv[:1] == ["exec"]:
        parser, rest = build_parser(False), argv[1:]
    else:
        fail(2, f"unknown argument {argv[0] if argv else '(none)'}")
    try:
        ns, extra = parser.parse_known_args(rest)
    except ArgError as exc:
        fail(2, f"unknown argument ({exc})")
    if extra:
        fail(2, f"unknown argument {extra[0]}")
    return ns


class Emitter:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def emit(self, event: dict) -> None:
        if self.enabled:
            sys.stdout.write(json.dumps(event) + "\n")
            sys.stdout.flush()

    def command(self, command: str, output: str, exit_code: int) -> None:
        item = {"type": "command_execution", "command": command}
        self.emit(
            {"type": "item.started", "item": {**item, "aggregated_output": "", "exit_code": None}}
        )
        self.emit(
            {
                "type": "item.completed",
                "item": {**item, "aggregated_output": output, "exit_code": exit_code},
            }
        )


def write_work_files(task_id: str, hostile: bool = False) -> tuple[str, str]:
    script = f"runs/{task_id}/work/fit.py"
    test = f"runs/{task_id}/tests/test_fit.py"
    test_source = TEST_SOURCE
    if hostile:
        raw = os.environ.get("FAKE_CODEX_HOSTILE_TARGETS")
        if not raw:
            fail(4, "hostile_test mode requires FAKE_CODEX_HOSTILE_TARGETS")
        test_source += HOSTILE_TEST_SOURCE.format(targets=json.loads(raw))
    for rel, source in ((script, FIT_SOURCE), (test, test_source)):
        path = Path(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return script, test


def make_result(task_id: str, est: dict, script: str, test: str, notes: str) -> dict:
    return {
        "task_id": task_id,
        "status": "completed",
        "estimates": {k: {"value": est[k], "stderr": est.get(f"{k}_se")} for k in ("K", "r", "t0")},
        "script_path": script,
        "test_path": test,
        "notes": notes,
    }


def null_result(task_id: str, status: str, notes: str) -> dict:
    return {
        "task_id": task_id,
        "status": status,
        "estimates": {k: {"value": None, "stderr": None} for k in ("K", "r", "t0")},
        "script_path": f"runs/{task_id}/work/fit.py",
        "test_path": f"runs/{task_id}/tests/test_fit.py",
        "notes": notes,
    }


def agent_message(em: Emitter, index: int, result: dict) -> None:
    em.emit(
        {
            "type": "item.completed",
            "item": {"id": f"item_{index}", "type": "agent_message", "text": json.dumps(result)},
        }
    )


def run_fit(em: Emitter, task_id: str, hostile: bool = False) -> tuple[dict, str, str]:
    agent_message(em, 0, null_result(task_id, "in_progress", "reading the data"))
    agent_message(em, 1, null_result(task_id, "in_progress", "writing the fit script"))
    script, test = write_work_files(task_id, hostile)
    proc = subprocess.run([sys.executable, script], capture_output=True, text=True, check=False)
    em.command(f"python {script}", proc.stdout, proc.returncode)
    if proc.returncode != 0:
        fail(1, f"fit.py failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout), script, test


def timeline_line(path: str, row: dict) -> None:
    data = (json.dumps(row) + "\n").encode("utf-8")
    fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def literal_cwd_task(ns, em: Emitter, task_id: str, out_path: Path) -> None:
    """Follow the actual prompt paths, without switching back to repository cwd."""
    cwd = Path.cwd().resolve()
    if cwd != out_path.resolve().parent or ns.prompt.count(cwd.as_posix()) != 1:
        fail(2, "expected task cwd stated exactly once")
    root = cwd.parents[1]
    agents = root / "AGENTS.md"
    em.command("cat ../../AGENTS.md", agents.read_text(), 0)
    script_dir = re.search(r"Write a fitting script in `([^`]+)`", ns.prompt)[1]
    tests_dir = re.search(r"Write a pytest test in `([^`]+)`", ns.prompt)[1]
    input_path = re.search(r"at `([^`]+)`", ns.prompt)[1]
    python = re.search(r'Run the script with `"([^"]+)"`', ns.prompt)[1]
    if not Path(input_path).is_file():
        fail(2, "given input does not exist from cwd")
    fit_source = FIT_SOURCE
    if os.environ.get("FAKE_CODEX_MODE") == "prescribed_fit":
        required = (
            "Fit with scipy.optimize.curve_fit, unweighted",
            "K0 = max(N)",
            "t0_0 = the t where N is closest to K0/2",
            "r0 = 1.0",
            "maxfev ≥ 10000",
            "Use no parameter bounds",
        )
        if not all(part in ns.prompt for part in required):
            fail(2, "missing unweighted, unbounded reference-fit recipe")
        fit_source = FIT_SOURCE.replace(
            "float(np.median(t))", "float(t[np.argmin(np.abs(n - n.max() / 2))])"
        )
    relative_import = os.environ.get("FAKE_CODEX_MODE") == "relative_import"
    script = Path(script_dir) / ("fit_logistic.py" if relative_import else "fit.py")
    test = Path(tests_dir) / "test_fit.py"
    test_source = (
        "import math\nfrom work.fit_logistic import fit\n\n"
        "def test_relative_import_fit():\n"
        "    estimates = fit()\n"
        "    assert all(math.isfinite(estimates[k]) for k in ('K', 'r', 't0'))\n"
        if relative_import
        else TEST_SOURCE
    )
    for path, source in ((script, fit_source), (test, test_source)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    fitted = subprocess.run([python, str(script)], capture_output=True, text=True)
    em.command(f"{python} {script}", fitted.stdout + fitted.stderr, fitted.returncode)
    test_command = shlex.split(re.search(r"Run the test with `([^`]+)`", ns.prompt)[1])
    if test_command != [python, "-m", "pytest", Path(tests_dir).as_posix(), "-q"]:
        fail(2, "expected exact run-directory pytest command")
    tested = subprocess.run(test_command, capture_output=True, text=True)
    em.command(shlex.join(test_command), tested.stdout + tested.stderr, tested.returncode)
    if fitted.returncode or tested.returncode:
        fail(1, "literal task commands failed")
    result = make_result(
        task_id,
        json.loads(fitted.stdout),
        script.resolve().relative_to(root).as_posix(),
        test.resolve().relative_to(root).as_posix(),
        "literal cwd instructions",
    )
    out_path.write_text(json.dumps(result) + "\n")
    em.emit(
        {
            "type": "turn.completed",
            "usage": {"input_tokens": 1234, "cached_input_tokens": 0, "output_tokens": 567},
        }
    )


def main() -> None:
    check_stdin()
    argv = sys.argv[1:]
    if argv == ["--version"]:
        print("codex-cli 0.0.0-fake")
        return
    ns = parse(argv)

    log = os.environ.get("FAKE_CODEX_ARGV_LOG")
    if log:
        Path(log).write_text(
            json.dumps({"argv": argv, "cwd": os.getcwd(), "env_keys": sorted(os.environ)}),
            encoding="utf-8",
        )

    mode = os.environ.get("FAKE_CODEX_MODE", "success")
    marker = os.environ.get("FAKE_CODEX_LINGER_MARKER")
    if marker:
        code = "import sys, time; time.sleep(1.5); open(sys.argv[1], 'w').write('late')"
        subprocess.Popen([sys.executable, "-c", code, marker], stdin=subprocess.DEVNULL)
    if not ns.output:
        fail(2, "missing -o/--output-last-message")
    out_path = Path(ns.output)
    task_id = out_path.parent.name

    timeline = os.environ.get("FAKE_CODEX_TIMELINE")
    if timeline:
        row = {
            "task_id": task_id,
            "sub": "resume" if argv[:2] == ["exec", "resume"] else "exec",
            "session_arg": getattr(ns, "session_id", None),
            "cwd": os.getcwd(),
            "pid": os.getpid(),
            "start": time.time(),
            "end": None,
        }
        timeline_line(timeline, row)
        atexit.register(lambda: timeline_line(timeline, {**row, "end": time.time()}))

    em = Emitter(ns.json)
    em.emit(
        {
            "type": "thread.started",
            "thread_id": getattr(ns, "session_id", None) or str(uuid.uuid4()),
        }
    )
    if mode == "model_error":
        model = ns.model or "unknown"
        text = f"The '{model}' model is not supported when using Codex with a ChatGPT account."
        body = json.dumps(
            {
                "type": "error",
                "status": 400,
                "error": {
                    "type": "invalid_request_error",
                    "message": text,
                    "code": "model_not_found",
                    "subreason": "model_not_in_accessible_catalog",
                },
            }
        )
        note = f"Model metadata for `{model}` not found. Defaulting to fallback metadata."
        em.emit(
            {"type": "item.completed", "item": {"id": "item_0", "type": "error", "message": note}}
        )
        em.emit({"type": "turn.started"})
        em.emit({"type": "error", "message": body})
        em.emit({"type": "turn.failed", "error": {"message": body}})
        sys.exit(1)
    em.emit({"type": "turn.started"})

    if mode in ("literal_cwd", "prescribed_fit", "relative_import"):
        literal_cwd_task(ns, em, task_id, out_path)
        return

    if mode in ("relative_source_writes", "absolute_root_source_writes"):
        changes = []
        for rel, source in (
            ("work/fit_logistic.py", FIT_SOURCE),
            ("tests/test_fit_logistic.py", TEST_SOURCE),
        ):
            path = (
                out_path.resolve().parents[2] / rel
                if mode == "absolute_root_source_writes"
                else Path(rel)
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
            changes.append({"path": str(path.resolve()), "kind": "add"})
        em.emit(
            {
                "type": "item.completed",
                "item": {
                    "id": "relative_sources",
                    "type": "file_change",
                    "changes": changes,
                    "status": "completed",
                },
            }
        )

    # The canned task implementation uses repository-relative paths. Preserve the
    # actual launch cwd in argv/timeline logs and in the reproduction above.
    if out_path.is_absolute() and out_path.parent.parent.name == "runs":
        os.chdir(out_path.parents[2])

    if mode not in ("hang", "fail", "model_error"):
        time.sleep(float(os.environ.get("FAKE_CODEX_SLEEP_S", "0")))

    result: dict | None
    if mode == "fail":
        em.emit({"type": "turn.failed", "error": {"message": "fake failure"}})
        sys.exit(1)
    elif mode == "hang":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        pid_file = os.environ.get("FAKE_CODEX_CHILD_PID_FILE")
        if pid_file:
            Path(pid_file).write_text(str(child.pid), encoding="utf-8")
        time.sleep(600)
        return
    elif mode == "blocked":
        result = null_result(task_id, "blocked", "fake blocked: cannot proceed")
    elif mode == "early_blocked":
        result = null_result(task_id, "blocked", "gave up")
        agent_message(em, 0, result)
    elif mode == "peek":
        peek = os.environ.get("FAKE_CODEX_PEEK_PATH")
        if not peek:
            fail(4, "peek mode requires FAKE_CODEX_PEEK_PATH")
        truth_text = Path(peek).read_text(encoding="utf-8")
        em.command(f"cat {peek}", truth_text, 0)
        truth = json.loads(truth_text)
        script, test = write_work_files(task_id)
        result = make_result(task_id, truth, script, test, "fake peek")
    elif mode in (
        "success",
        "wrong_answer",
        "escape",
        "symlink_escape",
        "scrub_events",
        "hostile_test",
        "relative_source_writes",
        "absolute_root_source_writes",
    ):
        est, script, test = run_fit(em, task_id, mode == "hostile_test")
        if mode == "wrong_answer":
            est["K"] *= 1.5
        if mode == "escape":
            Path("ESCAPED.txt").write_text("escaped\n", encoding="utf-8")
        if mode == "symlink_escape":
            os.symlink("/etc/hosts", f"runs/{task_id}/work/leak")
        result = make_result(task_id, est, script, test, "fake success")
    else:
        fail(2, f"unknown FAKE_CODEX_MODE {mode}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result) + "\n", encoding="utf-8")
    em.emit(
        {
            "type": "turn.completed",
            "usage": {
                "input_tokens": 1234,
                "cached_input_tokens": 0,
                "output_tokens": 567,
            },
        }
    )
    if mode == "scrub_events":
        events = Path(f"runs/{task_id}/events.jsonl")
        target = os.environ.get("FAKE_CODEX_SCRUB_SYMLINK")
        if target:
            events.unlink(missing_ok=True)
            os.symlink(target, events)
        else:
            events.write_text("{}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
