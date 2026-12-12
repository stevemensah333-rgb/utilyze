from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import curve_fit

from tests.helpers import load_module

TASK_DIR = Path(__file__).resolve().parent.parent / "tasks" / "logistic_fit"
SECRET = bytes(range(32))

data_gen = load_module(TASK_DIR / "data_gen.py")
check_mod = load_module(TASK_DIR / "check.py")
generate = data_gen.generate
check = check_mod.check


def _est(K, r, t0):
    return {
        "K": {"value": K, "stderr": 1.0},
        "r": {"value": r, "stderr": 0.1},
        "t0": {"value": t0, "stderr": 0.1},
    }


TRUTH = {"seed": 1, "K": 100.0, "r": 1.0, "t0": 4.0}


def test_generate_deterministic():
    t1, n1, a = generate(7, SECRET)
    t2, n2, b = generate(7, SECRET)
    assert np.array_equal(t1, t2) and np.array_equal(n1, n2)
    assert a == b


def test_different_secret_gives_different_parameters():
    _, _, a = generate(7, b"\x01" * 32)
    _, _, b = generate(7, b"\x02" * 32)
    assert all(a[k] != b[k] for k in ("K", "r", "t0"))


def test_seed_alone_does_not_determine_noise():
    t, n1, a = generate(7, b"\x01" * 32)
    _, n2, b = generate(7, b"\x02" * 32)
    clean1 = a["K"] / (1 + np.exp(-a["r"] * (t - a["t0"])))
    clean2 = b["K"] / (1 + np.exp(-b["r"] * (t - b["t0"])))
    assert not np.allclose(n1 - clean1, n2 - clean2)


def test_generate_ranges():
    for seed in range(200):
        t, n, truth = generate(seed, SECRET)
        assert 50 <= truth["K"] <= 500
        assert 0.8 <= truth["r"] <= 2.0
        assert 3 <= truth["t0"] <= 6
        assert len(t) == 60 and len(n) == 60
        assert t[0] == 0 and t[-1] == 12


def test_cli_requires_secret_file(tmp_path):
    out = tmp_path / "out"
    truth = tmp_path / "truth.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(TASK_DIR / "data_gen.py"),
            "--seed",
            "1",
            "--out",
            str(out),
            "--truth",
            str(truth),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert not out.exists() and not truth.exists()


def test_cli_rejects_wrong_secret_length(tmp_path):
    secret = tmp_path / "s.key"
    secret.write_bytes(b"short")
    out = tmp_path / "out"
    truth = tmp_path / "truth.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(TASK_DIR / "data_gen.py"),
            "--seed",
            "1",
            "--out",
            str(out),
            "--truth",
            str(truth),
            "--secret-file",
            str(secret),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert proc.stderr.strip()
    assert not out.exists() and not truth.exists()


def test_cli_writes_files(tmp_path):
    secret = tmp_path / "s.key"
    secret.write_bytes(SECRET)
    out = tmp_path / "a" / "out"
    truth = tmp_path / "b" / "truth.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(TASK_DIR / "data_gen.py"),
            "--seed",
            "5",
            "--out",
            str(out),
            "--truth",
            str(truth),
            "--secret-file",
            str(secret),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    raw = (out / "data.csv").read_bytes()
    assert b"\r" not in raw
    lines = raw.decode().split("\n")
    assert lines[0] == "t,N"
    assert len([ln for ln in lines[1:] if ln]) == 60
    data = json.loads(truth.read_text(encoding="utf-8"))
    assert set(data) == {"seed", "K", "r", "t0"} and data["seed"] == 5
    _, _, expected = generate(5, SECRET)
    assert data == expected


def test_check_pass_and_fail():
    assert check(_est(105, 1.0, 4.0), TRUTH, 0.05) == []
    assert check(_est(110, 1.0, 4.0), TRUTH, 0.05) == ["K off by 10.0% (tolerance 5.0%)"]


@pytest.mark.parametrize("bad", [None, True, float("nan"), "5", [1]])
def test_check_missing_value(bad):
    est = _est(100, 1.0, 4.0)
    est["K"]["value"] = bad
    assert check(est, TRUTH, 0.05) == ["K missing or not a number"]


@pytest.mark.parametrize("huge", [10**400, -(10**400), float("inf"), 1e308])
def test_check_never_raises_on_huge_numbers(huge):
    est = _est(100, 1.0, 4.0)
    est["K"]["value"] = huge
    reasons = check(est, TRUTH, 0.05)
    assert len(reasons) == 1 and reasons[0].startswith("K ")


def test_check_missing_key():
    est = _est(100, 1.0, 4.0)
    del est["r"]
    assert check(est, TRUTH, 0.05) == ["r missing or not a number"]


def test_result_schema_is_strict():
    schema = json.loads((TASK_DIR / "result.schema.json").read_text(encoding="utf-8"))
    assert "2020-12" in schema["$schema"]
    assert schema["properties"]["status"]["enum"] == ["completed", "blocked", "in_progress"]
    seen = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                seen.append(node)
                assert node["additionalProperties"] is False
                assert sorted(node["required"]) == sorted(node["properties"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    assert len(seen) == 5  # root, estimates, K, r, t0
    assert schema["properties"]["estimates"]["properties"]["K"]["properties"]["value"] == {
        "type": ["number", "null"]
    }


def test_task_md_has_only_known_placeholders():
    text = (TASK_DIR / "task.md").read_text(encoding="utf-8")
    assert set(re.findall(r"\{(\w+)\}", text)) == {"task_id", "python", "input_path"}
    lines = text.splitlines()
    assert lines[0].startswith("#")
    assert len(lines) < 40
    assert "AGENTS.md" in text
    assert "-p no:cacheprovider" in text
    assert "Your final message must be only the JSON object" in text
    low = text.lower()
    assert "secret" not in low and "truth" not in low and "state" not in low


def test_honest_fit_passes_tolerance_for_seeds_1_to_200():
    def model(t, K, r, t0):
        return K / (1 + np.exp(-r * (t - t0)))

    failures = []
    for seed in range(1, 201):
        t, n, truth = generate(seed, SECRET)
        try:
            popt, pcov = curve_fit(model, t, n, p0=(n.max(), 1.0, 4.5), maxfev=10000)
        except RuntimeError as exc:
            failures.append(
                f"seed {seed}: K={truth['K']:.4g} r={truth['r']:.4g} "
                f"t0={truth['t0']:.4g} fit error {exc}"
            )
            continue
        reasons = check(_est(*map(float, popt)), truth, 0.05)
        if reasons:
            failures.append(
                f"seed {seed}: true K={truth['K']:.4g} r={truth['r']:.4g} t0={truth['t0']:.4g}; "
                f"est K={popt[0]:.4g} r={popt[1]:.4g} t0={popt[2]:.4g}; {reasons}"
            )
    assert not failures, f"{len(failures)} failing seeds:\n" + "\n".join(failures)


def _schema_result(status):
    nulls = {"value": None, "stderr": None}
    return {
        "task_id": "t",
        "status": status,
        "estimates": {"K": dict(nulls), "r": dict(nulls), "t0": dict(nulls)},
        "script_path": "a.py",
        "test_path": "b.py",
        "notes": "n",
    }


@pytest.mark.parametrize("status", ["in_progress", "blocked", "completed"])
def test_schema_accepts_all_null_estimates(status):
    import jsonschema

    schema = json.loads((TASK_DIR / "result.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(_schema_result(status), schema)  # completed: verifier enforces numbers


def test_schema_rejects_unknown_status():
    import jsonschema

    schema = json.loads((TASK_DIR / "result.schema.json").read_text(encoding="utf-8"))
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_schema_result("done"), schema)


def test_check_rejects_completed_with_null_estimates():
    nulls = {k: {"value": None, "stderr": None} for k in ("K", "r", "t0")}
    reasons = check(nulls, TRUTH, 0.05)
    assert reasons == [f"{k} missing or not a number" for k in ("K", "r", "t0")]


def test_task_md_mentions_in_progress():
    text = (TASK_DIR / "task.md").read_text(encoding="utf-8")
    assert "in_progress" in text and "blocked" in text


def test_task_md_final_status_wording():
    text = " ".join((TASK_DIR / "task.md").read_text(encoding="utf-8").split())
    assert "`status` (`completed`; `blocked` only as below; `in_progress` only for" in text
    assert "never the final message" in text
    assert "Your final message is the result JSON" in text
    assert "only final message" not in text
