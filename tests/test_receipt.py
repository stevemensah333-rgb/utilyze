import copy
import json

import pytest

from pilot.receipt import (
    ReceiptError,
    list_artifacts,
    sha256_file,
    validate_receipt,
    write_receipt,
)

REQUIRED_FIELDS = [
    "task_id", "goal_id", "task_type", "attempt", "host", "codex_version",
    "model", "reasoning_effort", "codex_command", "session_id", "started_at",
    "finished_at", "duration_s", "exit_code", "exit_status", "usage",
    "changed_files", "artifacts", "result_path", "base_commit", "run_branch",
]  # fmt: skip


def sample() -> dict:
    return {
        "task_id": "t1",
        "goal_id": "g1",
        "task_type": "logistic_fit",
        "attempt": 1,
        "host": "box",
        "codex_version": "codex-cli 0.146.1",
        "model": "m",
        "reasoning_effort": "low",
        "codex_command": ["codex", "exec", "ab" * 32],
        "session_id": None,
        "started_at": "2026-12-12T10:00:00Z",
        "finished_at": "2026-12-12T10:01:00Z",
        "duration_s": 60.0,
        "exit_code": 0,
        "exit_status": "completed",
        "usage": {"input_tokens": 1, "output_tokens": 2, "raw": None},
        "changed_files": ["runs/t1/result.json"],
        "artifacts": [{"path": "runs/t1/result.json", "sha256": "a" * 64}],
        "result_path": "runs/t1/result.json",
        "base_commit": "b" * 40,
        "run_branch": "run/t1",
    }


def test_required_fields_count():
    assert len(REQUIRED_FIELDS) == 21
    assert set(sample()) == set(REQUIRED_FIELDS)


def test_valid_receipt_passes():
    validate_receipt(sample())


@pytest.mark.parametrize("field", REQUIRED_FIELDS)
def test_missing_field_fails(field):
    d = sample()
    del d[field]
    with pytest.raises(ReceiptError, match="receipt invalid at"):
        validate_receipt(d)


def test_extra_field_fails():
    d = sample()
    d["extra"] = 1
    with pytest.raises(ReceiptError):
        validate_receipt(d)


def test_nested_extra_field_fails():
    d = sample()
    d["usage"]["bogus"] = 1
    with pytest.raises(ReceiptError, match=r"\$\.usage"):
        validate_receipt(d)


def test_bad_exit_status_fails():
    d = sample()
    d["exit_status"] = "weird"
    with pytest.raises(ReceiptError, match=r"\$\.exit_status"):
        validate_receipt(d)


def test_bad_timestamp_and_sha_fail():
    d = sample()
    d["started_at"] = "2026-12-12T10:00:00"
    with pytest.raises(ReceiptError):
        validate_receipt(d)
    d = sample()
    d["artifacts"][0]["sha256"] = "xyz"
    with pytest.raises(ReceiptError):
        validate_receipt(d)


def test_null_exit_code_ok():
    d = sample()
    d["exit_code"] = None
    d["exit_status"] = "interrupted"
    validate_receipt(d)


def test_sha256_file_known_value(tmp_path):
    (tmp_path / "a").write_bytes(b"abc")
    assert (
        sha256_file(tmp_path / "a")
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_list_artifacts_sorted_posix(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "b.txt").write_bytes(b"abc")
    (tmp_path / "a.txt").write_bytes(b"abc")
    out = list_artifacts(tmp_path, ["d\\b.txt", "a.txt"])
    assert [x["path"] for x in out] == ["a.txt", "d/b.txt"]
    assert all(len(x["sha256"]) == 64 for x in out)


@pytest.mark.parametrize("bad", ["/etc/passwd", "../x", "a/../../x"])
def test_list_artifacts_rejects_escape(tmp_path, bad):
    with pytest.raises(ReceiptError):
        list_artifacts(tmp_path, [bad])


def test_write_receipt_refuses_invalid(tmp_path):
    d = sample()
    del d["task_id"]
    p = tmp_path / "sub" / "receipt.json"
    with pytest.raises(ReceiptError):
        write_receipt(p, d)
    assert not p.exists()


def test_write_receipt_writes_canonical(tmp_path):
    d = sample()
    p = tmp_path / "sub" / "receipt.json"
    write_receipt(p, d)
    raw = p.read_bytes()
    assert raw == (json.dumps(d, indent=2, sort_keys=True) + "\n").encode()
    assert b"\r" not in raw
    assert json.loads(raw) == copy.deepcopy(d)


def test_schema_required_equals_required_fields():
    from pilot import config

    schema = json.loads(config.schema_path("receipt.schema.json").read_text("utf-8"))
    assert len(schema["required"]) == len(REQUIRED_FIELDS)
    assert set(schema["required"]) == set(REQUIRED_FIELDS)


@pytest.mark.parametrize(
    "path",
    [
        ("model",),
        ("reasoning_effort",),
        ("session_id",),
        ("result_path",),
        ("exit_code",),
        ("usage", "input_tokens"),
        ("usage", "output_tokens"),
        ("usage", "raw"),
    ],
)
def test_nullable_fields_accept_null(path):
    d = sample()
    target = d
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = None
    validate_receipt(d)


@pytest.mark.parametrize(
    ("setter", "label"),
    [
        (lambda d: d.__setitem__("base_commit", "b" * 40 + "\n"), "base_commit"),
        (lambda d: d["artifacts"][0].__setitem__("sha256", "a" * 64 + "\n"), "sha256"),
        (lambda d: d.__setitem__("started_at", "2026-12-12T10:00:00Z\n"), "started_at"),
        (lambda d: d.__setitem__("finished_at", "2026-12-12T10:00:00Z\n"), "finished_at"),
    ],
)
def test_trailing_newline_rejected(setter, label):
    d = sample()
    setter(d)
    with pytest.raises(ReceiptError):
        validate_receipt(d)


@pytest.mark.parametrize("bad", ["C:\\x", "..\\x"])
def test_list_artifacts_rejects_windows_escape(tmp_path, bad):
    with pytest.raises(ReceiptError):
        list_artifacts(tmp_path, [bad])


def test_list_artifacts_missing_file(tmp_path):
    with pytest.raises(ReceiptError, match="artifact not found: nope.txt"):
        list_artifacts(tmp_path, ["nope.txt"])


def test_list_artifacts_directory_not_file(tmp_path):
    (tmp_path / "d").mkdir()
    with pytest.raises(ReceiptError, match="artifact not found: d"):
        list_artifacts(tmp_path, ["d"])


def test_list_artifacts_symlink_escape(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret.txt").write_bytes(b"x")
    try:
        (root / "link.txt").symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ReceiptError, match="outside"):
        list_artifacts(root, ["link.txt"])


def test_write_receipt_nan_raises_no_file(tmp_path):
    d = sample()
    d["duration_s"] = float("nan")
    p = tmp_path / "receipt.json"
    with pytest.raises(ReceiptError):
        write_receipt(p, d)
    assert not p.exists()
    assert list(tmp_path.iterdir()) == []
