"""Instance-authenticated containment for a subprocess, independent of stale numeric PIDs.

This file is also launched by absolute trusted path. It imports no code from the child's
worktree. Only the supervisor signals its own unreaped child/group or its Windows Job handle.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import queue as thread_queue
import secrets
import select
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


class OwnershipError(Exception):
    """Process ownership or cleanup cannot be proved; its reservation must be retained."""


class CleanupPendingError(OwnershipError):
    """A possibly activated invocation lacks a valid cleanup proof."""


@dataclass(frozen=True)
class Control:
    port: int
    token: str
    completion_path: Path
    supervisor_pid: int | None = None

    def __post_init__(self):
        if not isinstance(self.port, int) or not 1 <= self.port <= 65535:
            raise OwnershipError("invalid supervision port")
        if len(self.token) != 64 or any(c not in "0123456789abcdef" for c in self.token):
            raise OwnershipError("invalid supervision identity")


@dataclass(frozen=True)
class Completion:
    stopped: bool
    codex_pid: int | None
    exit_code: int | None
    timed_out: bool
    started_at: str
    finished_at: str
    duration_s: float
    error: str | None


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _signed(payload: dict, token: str) -> dict:
    mac = hmac.new(bytes.fromhex(token), canonical(payload), hashlib.sha256).hexdigest()
    return {"payload": payload, "mac": mac}


def _verified(data: dict, token: str) -> dict:
    if not isinstance(data, dict) or set(data) != {"payload", "mac"}:
        raise OwnershipError("invalid supervision envelope")
    payload, mac = data["payload"], data["mac"]
    if not isinstance(payload, dict) or not isinstance(mac, str):
        raise OwnershipError("invalid supervision envelope")
    expected = _signed(payload, token)["mac"]
    if not hmac.compare_digest(mac, expected):
        raise OwnershipError("supervision identity mismatch")
    return payload


def _validate_completion(data: dict) -> None:
    from jsonschema import Draft202012Validator

    schema = json.loads(
        (Path(__file__).resolve().parents[1] / "schemas/process.schema.json").read_text()
    )
    try:
        Draft202012Validator(schema).validate(data)
    except Exception as exc:
        raise OwnershipError(f"invalid completion proof: {exc}") from exc


def read_completion(control: Control) -> Completion | None:
    path = control.completion_path
    try:
        fd = os.open(
            path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        )
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise OwnershipError(f"cannot read completion proof: {exc}") from exc
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OwnershipError("completion proof is not a regular file")
        data = os.read(fd, 65537)
        if len(data) > 65536:
            raise OwnershipError("completion proof too large")
    finally:
        os.close(fd)
    try:
        envelope = json.loads(data)
        payload = _verified(envelope, control.token)
        _validate_completion(envelope)
        if payload["instance"] != hashlib.sha256(bytes.fromhex(control.token)).hexdigest():
            raise OwnershipError("completion proof belongs to another instance")
        return Completion(**{k: payload[k] for k in Completion.__dataclass_fields__})
    except (ValueError, TypeError, KeyError) as exc:
        raise OwnershipError(f"invalid completion proof: {exc}") from exc


def _read_line(stream) -> bytes:
    line = stream.readline(65537)
    if not line or len(line) > 65536 or not line.endswith(b"\n"):
        raise OwnershipError("missing or oversized supervision reply")
    return line


def _request(control: Control, operation: str) -> dict:
    nonce = secrets.token_hex(16)
    message = _signed({"op": operation, "nonce": nonce}, control.token)
    try:
        with socket.create_connection(("127.0.0.1", control.port), timeout=3) as conn:
            conn.settimeout(8)
            with conn.makefile("rwb", buffering=0) as stream:
                stream.write(canonical(message) + b"\n")
                reply = _verified(json.loads(_read_line(stream)), control.token)
        if reply.get("nonce") != nonce:
            raise OwnershipError("supervision reply is from another request")
        return reply
    except (OSError, ValueError, TypeError) as exc:
        raise OwnershipError(f"supervisor unavailable or unauthenticated: {exc}") from exc


def request_stop(control: Control) -> Completion:
    """No OS signaling here: ask the authenticated lifetime owner, or verify its proof."""
    done = read_completion(control)
    if done is not None:
        return done
    try:
        reply = _request(control, "stop")
    except OwnershipError:
        done = read_completion(control)  # supervisor may have completed between checks
        if done is not None:
            return done
        raise
    done = read_completion(control)
    if done is None or reply.get("state") != "stopped":
        raise OwnershipError(reply.get("error") or "process cleanup unconfirmed")
    return done


def _test_tripwire(args: list[str], *, has_prompt: bool = False) -> None:
    if "PYTEST_CURRENT_TEST" not in os.environ:
        return
    checked = args[:-1] if has_prompt else args
    executable = shutil.which(args[0])
    if any(Path(arg).stem.lower() == "codex" for arg in checked) or (
        executable and Path(executable).resolve().name.lower().startswith("codex")
    ):
        raise OwnershipError("real codex called under pytest")


def _group_has_live_members(pgid: int) -> bool:
    result = subprocess.run(
        ["ps", "-axo", "pid=,pgid=,stat="],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=3,
        env={**os.environ, "PATH": os.defpath},
    )
    if result.returncode:
        raise OwnershipError("cannot confirm process-group termination")
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) != 3:
            raise OwnershipError("unrecognized process-group status")
        if int(fields[1]) == pgid and not fields[2].startswith("Z"):
            return True
    return False


class _ExitMonitor:
    """Observe child exit WITHOUT poll/wait, retaining its PID until group cleanup."""

    def __init__(self, pid: int):
        self.pid, self.ended, self.kq = pid, False, None
        if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
            return
        if not hasattr(select, "kqueue"):
            raise OwnershipError("no safe unreaped-child monitor on this platform")
        self.kq = select.kqueue()
        try:
            self.kq.control(
                [
                    select.kevent(
                        pid,
                        filter=select.KQ_FILTER_PROC,
                        flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                        fflags=select.KQ_NOTE_EXIT,
                    )
                ],
                0,
                0,
            )
        except ProcessLookupError:
            self.ended = True  # already exited; still our unreaped child

    def exited(self) -> bool:
        if self.ended:
            return True
        if self.kq is not None:
            self.ended = bool(self.kq.control(None, 1, 0))
        else:
            self.ended = (
                os.waitid(os.P_PID, self.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
            )
        return self.ended

    def close(self):
        if self.kq is not None:
            self.kq.close()


class _WindowsChild:
    """Create suspended, assign to a kill-on-close Job, then resume using owned handles."""

    def __init__(self):
        import _winapi
        import ctypes
        from ctypes import wintypes as w

        self.ctypes, self.winapi = ctypes, _winapi
        k = self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)

        class Limits(ctypes.Structure):
            _fields_ = [
                ("process_time", ctypes.c_int64),
                ("job_time", ctypes.c_int64),
                ("flags", w.DWORD),
                ("min_ws", ctypes.c_size_t),
                ("max_ws", ctypes.c_size_t),
                ("active_limit", w.DWORD),
                ("affinity", ctypes.c_size_t),
                ("priority", w.DWORD),
                ("scheduling", w.DWORD),
            ]

        class IO(ctypes.Structure):
            _fields_ = [
                (n, ctypes.c_uint64)
                for n in (
                    "read_ops",
                    "write_ops",
                    "other_ops",
                    "read_bytes",
                    "write_bytes",
                    "other_bytes",
                )
            ]

        class Extended(ctypes.Structure):
            _fields_ = [
                ("limits", Limits),
                ("io", IO),
                ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t),
                ("peak_job", ctypes.c_size_t),
            ]

        class Accounting(ctypes.Structure):
            _fields_ = [
                (n, ctypes.c_int64) for n in ("user", "kernel", "period_user", "period_kernel")
            ] + [(n, w.DWORD) for n in ("faults", "total", "active", "terminated")]

        self.Accounting = Accounting
        for name, argspec, result in [
            ("CreateJobObjectW", [ctypes.c_void_p, w.LPCWSTR], w.HANDLE),
            ("SetInformationJobObject", [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD], w.BOOL),
            ("AssignProcessToJobObject", [w.HANDLE, w.HANDLE], w.BOOL),
            ("TerminateJobObject", [w.HANDLE, w.UINT], w.BOOL),
            (
                "QueryInformationJobObject",
                [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p],
                w.BOOL,
            ),
            ("ResumeThread", [w.HANDLE], w.DWORD),
            ("CloseHandle", [w.HANDLE], w.BOOL),
            ("WaitForSingleObject", [w.HANDLE, w.DWORD], w.DWORD),
            ("GetExitCodeProcess", [w.HANDLE, ctypes.POINTER(w.DWORD)], w.BOOL),
        ]:
            fn = getattr(k, name)
            fn.argtypes = argspec
            fn.restype = result
        self.job = k.CreateJobObjectW(None, None)
        if not self.job:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Extended()
        limits.limits.flags = 0x2000
        if not k.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            k.CloseHandle(self.job)
            raise ctypes.WinError(ctypes.get_last_error())
        self.handle, self.pid, self.returncode = None, None, None
        self.assigned = False

    def start(self, args, cwd, out, err, env):
        import msvcrt

        ctypes, _winapi, k = self.ctypes, self.winapi, self.kernel
        with open(os.devnull, "rb") as inp:
            handles = [msvcrt.get_osfhandle(f.fileno()) for f in (inp, out, err)]
            previous = [os.get_handle_inheritable(h) for h in handles]
            try:
                for h in handles:
                    os.set_handle_inheritable(h, True)
                si = subprocess.STARTUPINFO()
                si.dwFlags = subprocess.STARTF_USESTDHANDLES
                si.hStdInput, si.hStdOutput, si.hStdError = handles
                si.lpAttributeList = {"handle_list": handles}
                hp, ht, pid, _ = _winapi.CreateProcess(
                    args[0],
                    subprocess.list2cmdline(args),
                    None,
                    None,
                    True,
                    0x4 | 0x200 | 0x400 | 0x80000,
                    dict(env),
                    str(cwd),
                    si,
                )
                self.handle, self.pid = hp, pid
            finally:
                for h, inheritable in zip(handles, previous, strict=True):
                    os.set_handle_inheritable(h, inheritable)
        try:
            if not k.AssignProcessToJobObject(self.job, hp):
                raise ctypes.WinError(ctypes.get_last_error())
            self.assigned = True
            if k.ResumeThread(ht) == 0xFFFFFFFF:
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _winapi.CloseHandle(ht)

    def exited(self):
        return self.kernel.WaitForSingleObject(self.handle, 0) == 0

    def stop(self):
        c, k = self.ctypes, self.kernel
        if self.handle is None:
            k.CloseHandle(self.job)
            return None
        if not self.assigned:
            self.winapi.TerminateProcess(self.handle, 1)
        if not k.TerminateJobObject(self.job, 1):
            raise c.WinError(c.get_last_error())
        deadline = time.monotonic() + 5
        while True:
            info = self.Accounting()
            if not k.QueryInformationJobObject(self.job, 1, c.byref(info), c.sizeof(info), None):
                raise c.WinError(c.get_last_error())
            if info.active == 0:
                break
            if time.monotonic() > deadline:
                raise OwnershipError("Windows job still has active processes")
            time.sleep(0.01)
        if k.WaitForSingleObject(self.handle, 5000) != 0:
            raise OwnershipError("Windows child termination unconfirmed")
        code = self.ctypes.c_ulong()
        if not k.GetExitCodeProcess(self.handle, c.byref(code)):
            raise c.WinError(c.get_last_error())
        self.returncode = code.value
        self.winapi.CloseHandle(self.handle)
        k.CloseHandle(self.job)
        return self.returncode


class _ContainedChild:
    def __init__(self, args, *, cwd, out, err, env):
        self.args, self.cwd, self.out, self.err, self.env = args, cwd, out, err, env
        self.proc, self.monitor, self.stopped = None, None, False

    def start(self):
        if os.name == "nt":
            self.proc = _WindowsChild()
            self.proc.start(self.args, self.cwd, self.out, self.err, self.env)
        else:
            if not hasattr(os, "waitid") and not hasattr(select, "kqueue"):
                raise OwnershipError("safe process containment is unavailable")
            self.proc = subprocess.Popen(
                self.args,
                cwd=self.cwd,
                stdin=subprocess.DEVNULL,
                stdout=self.out,
                stderr=self.err,
                env=dict(self.env),
                start_new_session=True,
            )
            self.monitor = _ExitMonitor(self.proc.pid)

    def exited(self):
        if self.proc is None:
            return True
        return self.proc.exited() if os.name == "nt" else self.monitor.exited()

    def stop(self) -> int | None:
        if self.stopped:
            return self.proc.returncode if self.proc else None
        if self.proc is None:
            self.stopped = True
            return None
        if os.name == "nt":
            code = self.proc.stop()
        else:
            # No poll/wait before this signal: our unreaped child reserves this group ID.
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError:
                if _group_has_live_members(self.proc.pid):
                    raise
            deadline = time.monotonic() + 5
            while _group_has_live_members(self.proc.pid):
                if time.monotonic() > deadline:
                    raise OwnershipError("owned group still has live processes")
                time.sleep(0.01)
            code = self.proc.wait(timeout=5)
            if self.monitor is not None:
                self.monitor.close()
        self.stopped = True
        return code


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _write_completion(control: Control, payload: dict) -> None:
    data = _signed(payload, control.token)
    _validate_completion(data)
    path = control.completion_path
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".process.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(canonical(data) + b"\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _supervise() -> None:
    if os.name != "nt":
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    config = json.loads(_read_line(sys.stdin.buffer))
    token = config["token"]
    started_at, mono, wall = _now(), time.monotonic(), time.time()
    child, done = None, False
    timed_out, error = False, None
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(4)
        server.settimeout(0.05)
        control = Control(server.getsockname()[1], token, Path(config["completion"]), os.getpid())
        print(json.dumps({"port": control.port, "supervisor_pid": os.getpid()}), flush=True)
        activated = sys.stdin.buffer.readline(16) == b"GO\n"
        if activated:
            started_at, mono, wall = _now(), time.monotonic(), time.time()
            try:
                with open(config["stdout"], "wb") as out, open(config["stderr"], "wb") as err:
                    child = _ContainedChild(
                        config["args"], cwd=Path(config["cwd"]), out=out, err=err, env=config["env"]
                    )
                    _test_tripwire(config["args"], has_prompt=config["has_prompt"])
                    child.start()
            except Exception as exc:
                error = f"process failed to start: {type(exc).__name__}: {exc}"

        def finish():
            nonlocal done
            code = child.stop() if child else None
            if error and code is None:
                code = 1
            payload = {
                "version": 1,
                "instance": hashlib.sha256(bytes.fromhex(token)).hexdigest(),
                "stopped": True,
                "codex_pid": child.proc.pid if child and child.proc else None,
                "exit_code": None if timed_out else code,
                "timed_out": timed_out,
                "started_at": started_at,
                "finished_at": _now(),
                "duration_s": time.monotonic() - mono,
                "error": error,
            }
            _write_completion(control, payload)
            done = True

        if child is None:
            finish()
            return
        cleanup_error = None
        while not done:
            if time.time() - wall >= config["timeout_s"]:
                timed_out = True
            if error is not None or child.exited() or timed_out:
                try:
                    finish()
                    break
                except Exception as exc:
                    cleanup_error = f"{type(exc).__name__}: {exc}"
            try:
                conn, _ = server.accept()
            except TimeoutError:
                continue
            with conn:
                conn.settimeout(3)
                try:
                    with conn.makefile("rwb", buffering=0) as stream:
                        request = _verified(json.loads(_read_line(stream)), token)
                        if set(request) != {"op", "nonce"} or request["op"] not in (
                            "status",
                            "stop",
                        ):
                            raise OwnershipError("invalid supervision request")
                        if request["op"] == "stop":
                            try:
                                finish()
                            except Exception as exc:
                                cleanup_error = f"{type(exc).__name__}: {exc}"
                        reply = {
                            "nonce": request["nonce"],
                            "state": "stopped"
                            if done
                            else ("pending" if cleanup_error else "running"),
                            "codex_pid": child.proc.pid if child.proc else None,
                            "error": cleanup_error,
                        }
                        stream.write(canonical(_signed(reply, token)) + b"\n")
                except (OwnershipError, OSError, ValueError, TypeError):
                    pass  # unauthenticated clients never affect this child or its reservation


def launch(
    args: list[str],
    *,
    cwd: Path,
    stdout_path: Path,
    stderr_path: Path,
    timeout_s: float,
    env: Mapping[str, str],
    on_owned: Callable[[Control], None] | None = None,
    on_start: Callable[[int], None] | None = None,
    on_stopped: Callable[[], None] | None = None,
    has_prompt: bool = False,
) -> Completion:
    """Persist ownership in on_owned BEFORE GO; crash before it cannot start the child."""
    _test_tripwire(args, has_prompt=has_prompt)
    token = secrets.token_hex(32)
    instance = hashlib.sha256(bytes.fromhex(token)).hexdigest()
    completion_path = stdout_path.parent / f".process-{instance}.json"
    if completion_path.exists() or completion_path.is_symlink():
        raise OwnershipError("supervision instance already has a completion path")
    config = {
        "token": token,
        "args": args,
        "cwd": str(cwd),
        "stdout": str(stdout_path),
        "stderr": str(stderr_path),
        "timeout_s": timeout_s,
        "env": dict(env),
        "completion": str(completion_path),
        "has_prompt": has_prompt,
    }
    # The trusted absolute source path prevents a worker-edited module from becoming supervisor.
    with tempfile.TemporaryFile() as diagnostic:
        try:
            proc = subprocess.Popen(
                [sys.executable, "-I", str(Path(__file__).resolve()), "--supervise"],
                cwd=cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=diagnostic,
                env=dict(env),
                **(
                    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                    if os.name == "nt"
                    else {"start_new_session": True}
                ),
            )
        except OSError as exc:
            raise OSError(f"process failed to start: {exc}") from exc
        control = None
        activated = False
        try:
            proc.stdin.write(canonical(config) + b"\n")
            proc.stdin.flush()
            box = thread_queue.Queue()

            def ready():
                try:
                    box.put(_read_line(proc.stdout))
                except BaseException as exc:
                    box.put(exc)

            threading.Thread(target=ready, daemon=True).start()
            first = box.get(timeout=10)
            if isinstance(first, BaseException):
                diagnostic.seek(0)
                raise OwnershipError(
                    f"supervisor failed to start: {diagnostic.read().decode(errors='replace')}"
                )
            data = json.loads(first)
            control = Control(data["port"], token, completion_path, data["supervisor_pid"])
            if on_owned:
                on_owned(control)
            activated = True  # from here, any uncertainty must retain ownership
            proc.stdin.write(b"GO\n")
            proc.stdin.flush()
            proc.stdin.close()
            announced = False
            while True:
                done = read_completion(control)
                if done is not None:
                    if not announced and done.codex_pid is not None and on_start:
                        on_start(done.codex_pid)
                    if on_stopped:
                        on_stopped()
                    proc.wait(timeout=5)
                    if done.error:
                        raise OSError(done.error)
                    return done
                try:
                    status = _request(control, "status")
                except OwnershipError:
                    done = read_completion(control)
                    if done is not None:
                        continue
                    raise
                if status.get("state") == "pending":
                    raise OwnershipError(status.get("error") or "cleanup pending")
                if not announced and status.get("codex_pid"):
                    announced = True
                    if on_start:
                        on_start(status["codex_pid"])
                time.sleep(0.02)
        except BaseException as exc:
            if not activated:
                if proc.stdin and not proc.stdin.closed:
                    proc.stdin.close()  # EOF before GO guarantees no child was launched
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            elif control is not None:
                if proc.stdin and not proc.stdin.closed:
                    proc.stdin.close()
                try:
                    request_stop(control)
                    if on_stopped:
                        on_stopped()
                    proc.wait(timeout=5)
                except Exception as cleanup:
                    raise CleanupPendingError(f"{exc}; cleanup unconfirmed: {cleanup}") from exc
            raise
        finally:
            if proc.stdout:
                proc.stdout.close()


if __name__ == "__main__":
    if sys.argv[1:] != ["--supervise"]:
        raise SystemExit("internal process supervisor")
    _supervise()
