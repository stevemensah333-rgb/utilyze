from __future__ import annotations

import multiprocessing
from pathlib import Path

import pytest

from pilot.admit import Decision, TaskRequest
from pilot.queue import (
    QueueError,
    claim,
    complete,
    connect,
    fail,
    get,
    interrupt,
    list_tasks,
    next_task_id,
    record_verdict,
    set_session,
    submit,
)

NOW = "2026-12-12T10:00:00.000Z"
OK = Decision(True, ())


def req(seed: int = 1) -> TaskRequest:
    return TaskRequest("G1", "logistic_fit", {"seed": seed}, 0.0)


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "sub" / "q.db")
    yield c
    c.close()


def add(conn, n: int, created: str | None = None):
    tid = f"logistic_fit-{n:04d}"
    submit(conn, tid, req(n), OK, created or f"2026-12-12T10:00:0{n}.000Z")
    return tid


def test_submit_admitted_and_rejected(conn):
    t = submit(conn, "logistic_fit-0001", req(), OK, NOW)
    assert t.status == "admitted"
    assert t.params == {"seed": 1, "incremental_cost_usd": 0.0}
    assert t.attempts == 0 and t.reason is None and t.created_at == NOW
    bad = Decision(False, ("a", "b"))
    r = submit(conn, "logistic_fit-0002", req(), bad, NOW)
    assert (r.status, r.reason) == ("rejected", "a; b")
    assert get(conn, "logistic_fit-0002") == r


def test_submit_duplicate_raises(conn):
    add(conn, 1)
    with pytest.raises(QueueError):
        add(conn, 1)


def test_next_task_id_increments(conn):
    ids = []
    for _ in range(2):
        tid = next_task_id(conn, "logistic_fit")
        ids.append(tid)
        submit(conn, tid, req(), OK, NOW)
    assert ids == ["logistic_fit-0001", "logistic_fit-0002"]


def test_claim_oldest_first(conn):
    add(conn, 2, "2026-12-12T10:00:02.000Z")
    add(conn, 1, "2026-12-12T10:00:01.000Z")
    assert claim(conn, pid=1, ceiling=2, now=NOW).task_id == "logistic_fit-0001"


def test_claim_sets_slot_pid_attempts(conn):
    add(conn, 1)
    t = claim(conn, pid=42, ceiling=2, now=NOW)
    assert (t.slot, t.attempts, t.status) == (1, 1, "running")
    assert (t.pid, t.claimed_at) == (42, NOW)


def test_claim_respects_ceiling(conn):
    for n in (1, 2, 3):
        add(conn, n)
    assert claim(conn, pid=1, ceiling=2, now=NOW)
    assert claim(conn, pid=2, ceiling=2, now=NOW)
    assert claim(conn, pid=3, ceiling=2, now=NOW) is None


def test_second_claim_gets_slot_2(conn):
    add(conn, 1)
    add(conn, 2)
    a = claim(conn, pid=1, ceiling=2, now=NOW)
    b = claim(conn, pid=2, ceiling=2, now=NOW)
    assert (a.slot, b.slot) == (1, 2)


def test_freed_slot_is_reused(conn):
    for n in (1, 2, 3):
        add(conn, n)
    a = claim(conn, pid=1, ceiling=2, now=NOW)
    claim(conn, pid=2, ceiling=2, now=NOW)
    complete(conn, a.task_id, NOW)
    assert claim(conn, pid=3, ceiling=2, now=NOW).slot == 1


def test_claim_none_when_empty(conn):
    assert claim(conn, pid=1, ceiling=2, now=NOW) is None


def test_claim_custom_claimable(conn):
    add(conn, 1)
    t = claim(conn, pid=1, ceiling=2, now=NOW)
    interrupt(conn, t.task_id, "died", NOW)
    assert claim(conn, pid=1, ceiling=2, now=NOW) is None
    again = claim(conn, pid=1, ceiling=2, now=NOW, claimable=("interrupted",))
    assert (again.task_id, again.attempts) == (t.task_id, 2)
    assert (again.reason, again.finished_at) == (None, None)


def _worker(db: str, out: str) -> None:
    c = connect(Path(db))
    got = []
    for _ in range(10):
        t = claim(c, pid=1, ceiling=2, now=NOW)
        if t is not None:
            got.append(t.task_id)
            complete(c, t.task_id, NOW)
    Path(out).write_text("\n".join(got))


def test_concurrent_claims_never_double_claim(tmp_path):
    db = tmp_path / "q.db"
    c = connect(db)
    for n in range(1, 6):
        add(c, n)
    c.close()
    ctx = multiprocessing.get_context("spawn")
    outs = [tmp_path / f"o{i}.txt" for i in range(2)]
    procs = [ctx.Process(target=_worker, args=(str(db), str(o))) for o in outs]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
        assert p.exitcode == 0
    claimed = [x for o in outs for x in o.read_text().split()]
    assert sorted(claimed) == [f"logistic_fit-{n:04d}" for n in range(1, 6)]


def test_illegal_transitions_raise(conn):
    tid = add(conn, 1)
    with pytest.raises(QueueError):
        complete(conn, tid, NOW)
    with pytest.raises(QueueError):
        fail(conn, tid, "x", NOW)
    with pytest.raises(QueueError):
        interrupt(conn, tid, "x", NOW)
    with pytest.raises(QueueError):
        record_verdict(conn, tid, True, None)
    with pytest.raises(QueueError):
        get(conn, "nope")


def test_record_verdict(conn):
    tid = add(conn, 1)
    claim(conn, pid=1, ceiling=2, now=NOW)
    complete(conn, tid, NOW)
    t = record_verdict(conn, tid, False, "bad fit")
    assert (t.status, t.reason) == ("verify_rejected", "bad fit")
    t = record_verdict(conn, tid, True, None)
    assert (t.status, t.reason) == ("accepted", None)


def test_finish_clears_pid_and_slot(conn):
    for n, fn in (
        (1, lambda c, i: complete(c, i, NOW)),
        (2, lambda c, i: fail(c, i, "boom", NOW)),
        (3, lambda c, i: interrupt(c, i, "died", NOW)),
    ):
        tid = add(conn, n)
        claim(conn, pid=7, ceiling=3, now=NOW)
        t = fn(conn, tid)
        assert (t.pid, t.slot, t.finished_at) == (None, None, NOW)


def test_fail_reason_and_session(conn):
    tid = add(conn, 1)
    claim(conn, pid=1, ceiling=2, now=NOW)
    set_session(conn, tid, "sess-1")
    t = fail(conn, tid, "boom", NOW)
    assert (t.status, t.reason, t.session_id) == ("failed", "boom", "sess-1")


def test_list_tasks_order_and_schema(conn):
    add(conn, 2, "2026-12-12T10:00:02.000Z")
    add(conn, 1, "2026-12-12T10:00:01.000Z")
    assert [t.task_id for t in list_tasks(conn)] == ["logistic_fit-0001", "logistic_fit-0002"]
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1


def test_claim_failure_inside_transaction_rolls_back_cleanly(conn):
    import sqlite3

    add(conn, 1)
    with pytest.raises(sqlite3.Error):
        claim(conn, pid=1, ceiling=2, now=NOW, claimable=(object(),))
    assert not conn.in_transaction
    assert claim(conn, pid=1, ceiling=2, now=NOW).task_id == "logistic_fit-0001"


def test_complete_with_reason_note(conn):
    tid = add(conn, 1)
    claim(conn, pid=1, ceiling=2, now=NOW)
    t = complete(conn, tid, NOW, reason="unhashable artifacts: x")
    assert (t.status, t.reason) == ("completed", "unhashable artifacts: x")
    tid2 = add(conn, 2)
    claim(conn, pid=1, ceiling=2, now=NOW)
    assert complete(conn, tid2, NOW).reason is None


BAD = b"runs/x/bad\xff".decode("utf-8", "surrogateescape")  # same as os.fsdecode on POSIX


def test_reasons_with_lone_surrogates_are_stored(conn):
    for n, fn in (
        (1, lambda c, i: complete(c, i, NOW, reason=f"unhashable artifacts: {BAD}")),
        (2, lambda c, i: fail(c, i, f"boom {BAD} \ud800", NOW)),
        (3, lambda c, i: interrupt(c, i, f"died {BAD}", NOW)),
    ):
        tid = add(conn, n)
        claim(conn, pid=1, ceiling=3, now=NOW)
        t = fn(conn, tid)
        t.reason.encode("utf-8")  # strict: no surrogates left
        assert "bad\\xff" in t.reason
    t = record_verdict(conn, "logistic_fit-0001", False, f"bad {BAD}")
    assert t.reason == "bad runs/x/bad\\xff"


def test_safe_reason():
    from pilot.queue import safe_reason

    assert safe_reason("plain é") == "plain é"
    assert safe_reason(BAD) == "runs/x/bad\\xff"
    assert safe_reason(None) is None
    safe_reason("\ud800").encode("utf-8")
