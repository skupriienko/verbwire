#!/usr/bin/env python3
"""Real-world pipeline example: spill verbose ANSI log and slice exact failure window."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT_SRC = Path(__file__).resolve().parents[1] / "src"
if str(ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(ROOT_SRC))

from verbwire import VerbWireCasStore, run_command, verify_dialogue  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="vw-ex-") as td:
        store = VerbWireCasStore(td)
        res = run_command(
            [sys.executable, "-c", "for i in range(1, 65): print(f'\\x1b[33mstep {i}: ok\\x1b[0m')"],
            cas_store=store,
            max_inline_lines=8,
        )
        sliced = store.slice(res.sha256, start=40, end=44)
        dialogue = verify_dialogue(
            [
                "@@TEST target=suite",
                res.frames[0],
                "@@SLICE sha256=" + res.sha256 + " start=40 end=44",
                sliced["frame"],
            ]
        )
        print(
            json.dumps(
                {
                    "wire_text": res.wire_text,
                    "savings_pct": res.savings_pct,
                    "slice_frame": sliced["frame"],
                    "slice_preview": sliced["content"],
                    "dialogue_valid": dialogue["valid"],
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0 if res.ok and sliced["found"] and dialogue["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
