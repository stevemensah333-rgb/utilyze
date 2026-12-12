import os
import subprocess
import sys

from pilot.procs import pid_alive


def test_pid_alive_self():
    assert pid_alive(os.getpid())


def test_pid_alive_dead_child():
    p = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL)
    p.wait(timeout=10)
    assert not pid_alive(p.pid)


def test_pid_alive_nonpositive():
    assert not pid_alive(0) and not pid_alive(-1)
