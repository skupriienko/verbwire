#!/usr/bin/env python3
"""Edge cases & Rust-vs-Python parity benchmark for verbwire."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT_SRC = Path(__file__).resolve().parents[1] / "src"
if str(ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(ROOT_SRC))

from verbwire import run_command  # noqa: E402
from verbwire.rust_core import strip_ansi_and_index, worker_ping  # noqa: E402


def main() -> int:
    blocked = run_command(["bash", "-c", "echo blocked"])
    big_log = "\n".join(f"\x1b[31mERROR line {i}\x1b[0m payload=0x{i:04x}" for i in range(500))
    t0 = time.perf_counter()
    py_res = strip_ansi_and_index(big_log, use_rust=False)
    t1 = time.perf_counter()
    rs_res = strip_ansi_and_index(big_log, use_rust=True)
    t2 = time.perf_counter()
    parity = py_res["fnv1a"] == rs_res["fnv1a"] and py_res["lines"] == rs_res["lines"]
    print(
        json.dumps(
            {
                "blocked_wire": blocked.wire_text,
                "rust_available": worker_ping() is not None,
                "parity_ok": parity,
                "py_ms": round((t1 - t0) * 1000, 3),
                "rs_ms": round((t2 - t1) * 1000, 3),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if blocked.blocked and parity else 1


if __name__ == "__main__":
    raise SystemExit(main())
