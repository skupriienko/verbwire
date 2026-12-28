"""Pure Safe Rust worker bridge and 1:1 Python fallback for verbwire."""

from __future__ import annotations

from .bridge import (
    call_worker,
    slice_lines,
    strip_ansi_and_index,
    validate_frame_syntax,
    worker_ping,
)
from .fallback import (
    estimate_tokens_py,
    fnv1a_hex_py,
    slice_lines_py,
    strip_ansi_py,
    validate_frame_syntax_py,
)
from .worker import find_worker_binary

__all__ = [
    "call_worker",
    "estimate_tokens_py",
    "find_worker_binary",
    "fnv1a_hex_py",
    "slice_lines",
    "slice_lines_py",
    "strip_ansi_and_index",
    "strip_ansi_py",
    "validate_frame_syntax",
    "validate_frame_syntax_py",
    "worker_ping",
]
