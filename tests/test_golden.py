"""The golden harness removes volatility without hiding meaningful differences."""

from scripts.golden import MODES, Normalizer, digest


def test_normalized_artifact_hash_preserves_content_changes(tmp_path):
    normalize = Normalizer(tmp_path)
    first = b'{"thread_id":"12345678-1234-1234-1234-123456789abc","value":1}'
    repeated = b'{"thread_id":"abcdefab-abcd-abcd-abcd-abcdefabcdef","value":1}'
    changed = b'{"thread_id":"abcdefab-abcd-abcd-abcd-abcdefabcdef","value":2}'
    assert digest(normalize.content(first)) == digest(normalize.content(repeated))
    assert digest(normalize.content(first)) != digest(normalize.content(changed))


def test_normalization_keeps_status_exit_codes_and_nulls(tmp_path):
    normalize = Normalizer(tmp_path)
    data = {"pid": 123, "exit_code": 1, "status": "failed", "session_id": None}
    assert normalize.value(data) == {
        "pid": "<PID>",
        "exit_code": 1,
        "status": "failed",
        "session_id": None,
    }


def test_all_documented_fake_modes_are_captured():
    from tests.fakes import fake_codex

    modes = fake_codex.__doc__.split("Modes: ")[1].split(".\n")[0]
    assert set(MODES) == {name.strip() for name in modes.replace("\n", " ").split(",")}
