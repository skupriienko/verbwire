"""Subprocess JSON-over-stdio bridge to verbwire-worker with 1:1 Python fallback."""

from __future__ import annotations

import json
import subprocess  # nosec B404
from typing import Any

from .fallback import (
    estimate_tokens_py,
    fnv1a_hex_py,
    slice_lines_py,
    strip_ansi_py,
    validate_frame_syntax_py,
)
from .worker import find_worker_binary


def call_worker(payload: dict[str, Any], *, timeout: float = 5.0) -> dict[str, Any] | None:
    """Send a single JSON-over-stdio request to verbwire-worker with shell=False."""
    binary = find_worker_binary()
    if binary is None:
        return None
    try:
        proc = subprocess.run(  # nosec B603
            [str(binary)],
            input=json.dumps(payload, separators=(",", ":")) + "\n",
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    lines = proc.stdout.strip().splitlines()
    if not lines:
        return None
    try:
        parsed = json.loads(lines[0])
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or not parsed.get("ok"):
        return None
    return parsed


def worker_ping() -> dict[str, Any] | None:
    """Ping the Pure Safe Rust worker if compiled."""
    return call_worker({"op": "ping"})


def strip_ansi_and_index(text: str, *, use_rust: bool = True) -> dict[str, Any]:
    """Strip ANSI escapes, count lines/chars/tokens, and fingerprint via Rust or Python."""
    if use_rust:
        res = call_worker({"op": "strip_ansi_and_index", "text": text})
        if res is not None:
            return {
                "cleaned": str(res["cleaned"]),
                "lines": int(res["lines"]),
                "chars": int(res["chars"]),
                "tokens_est": int(res["tokens_est"]),
                "fnv1a": str(res["fnv1a"]),
                "backend": "rust",
            }
    cleaned = strip_ansi_py(text)
    return {
        "cleaned": cleaned,
        "lines": len(cleaned.splitlines()),
        "chars": len(cleaned),
        "tokens_est": estimate_tokens_py(cleaned),
        "fnv1a": fnv1a_hex_py(cleaned),
        "backend": "python",
    }


def validate_frame_syntax(frame: str, *, use_rust: bool = True) -> tuple[bool, str]:
    """Validate @@TOKEN frame syntax via Rust worker or Python fallback."""
    if use_rust:
        res = call_worker({"op": "validate_frame", "frame": frame})
        if res is not None:
            return bool(res["valid"]), str(res["detail"])
    return validate_frame_syntax_py(frame)


def slice_lines(
    raw: str,
    start: int = 1,
    end: int = 40,
    *,
    use_rust: bool = True,
) -> tuple[int, int, int, str]:
    """Slice 1-indexed lines via Rust worker or Python fallback."""
    if use_rust:
        res = call_worker({"op": "slice_lines", "text": raw, "start": int(start), "end": int(end)})
        if res is not None:
            return int(res["start"]), int(res["end"]), int(res["total_lines"]), str(res["content"])
    return slice_lines_py(raw, start=start, end=end)
