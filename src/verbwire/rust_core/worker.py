"""Worker binary locator for verbwire-worker."""

from __future__ import annotations

from pathlib import Path

BIN_NAME = "verbwire-worker"


def find_worker_binary() -> Path | None:
    """Locate compiled verbwire-worker binary (release preferred, then debug)."""
    repo_root = Path(__file__).resolve().parents[3]
    for profile in ("release", "debug"):
        candidate = repo_root / "rust" / "target" / profile / BIN_NAME
        if candidate.is_file():
            return candidate
    return None
