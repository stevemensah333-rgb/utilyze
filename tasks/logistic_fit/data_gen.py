"""Generate logistic growth data for the logistic_fit task.

Standalone: needs only numpy. Parameters and noise derive from
HMAC-SHA256(secret, "<task_type>:<seed>"), never from the seed alone.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
from pathlib import Path

import numpy as np

SECRET_LEN = 32


def generate(
    seed: int, secret: bytes, task_type: str = "logistic_fit"
) -> tuple[np.ndarray, np.ndarray, dict]:
    h = hmac.new(secret, f"{task_type}:{seed}".encode(), hashlib.sha256).digest()

    def u(i: int) -> float:
        return int.from_bytes(h[8 * i : 8 * i + 8], "big") / 2**64

    K = 50 + 450 * u(0)
    r = 0.8 + 1.2 * u(1)
    t0 = 3 + 3 * u(2)
    rng = np.random.default_rng(int.from_bytes(h[24:32], "big"))
    t = np.linspace(0, 12, 60)
    N = K / (1 + np.exp(-r * (t - t0))) + rng.normal(0, 0.01 * K, 60)
    return t, N, {"seed": seed, "K": float(K), "r": float(r), "t0": float(t0)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--truth", type=Path, required=True)
    p.add_argument("--secret-file", type=Path, required=True)
    args = p.parse_args(argv)

    try:
        secret = Path(args.secret_file).read_bytes()
    except OSError as exc:
        print(f"cannot read secret file: {exc}", file=sys.stderr)
        return 2
    if len(secret) != SECRET_LEN:
        print(
            f"secret file must be exactly {SECRET_LEN} bytes, got {len(secret)}",
            file=sys.stderr,
        )
        return 2

    t, N, truth = generate(args.seed, secret)
    args.out.mkdir(parents=True, exist_ok=True)
    lines = ["t,N"] + [f"{a:.10g},{b:.10g}" for a, b in zip(t, N, strict=True)]
    (args.out / "data.csv").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    args.truth.parent.mkdir(parents=True, exist_ok=True)
    args.truth.write_bytes(json.dumps(truth).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
