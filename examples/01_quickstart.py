#!/usr/bin/env python3
"""Quickstart example for verbwire."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_SRC = Path(__file__).resolve().parents[1] / "src"
if str(ROOT_SRC) not in sys.path:
    sys.path.insert(0, str(ROOT_SRC))

from verbwire import VerbWireCasStore, run_command  # noqa: E402


def main() -> int:
    store = VerbWireCasStore()
    report = run_command([sys.executable, "--version"], cas_store=store)
    print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
