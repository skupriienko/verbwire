"""Pure-Python 1:1 fallback parity implementations matching verbwire-worker."""

from __future__ import annotations

import re

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_TOKEN_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_SLOT_KEY_RE = re.compile(r"^[a-z0-9_]+$")


def strip_ansi_py(text: str) -> str:
    """Strip ANSI CSI escape sequences deterministically."""
    return ANSI_ESCAPE_RE.sub("", text)


def fnv1a_hex_py(text: str) -> str:
    """Deterministic 64-bit FNV-1a hex fingerprint matching Rust fnv1a_hex()."""
    h = 0xCBF29CE484222325
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x00000100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def estimate_tokens_py(text: str) -> int:
    """Estimate BPE token count matching Rust estimate_tokens()."""
    if not text:
        return 0
    by_chars = (len(text) + 3) // 4
    words = len(text.split())
    return max(1, by_chars, words)


def validate_frame_syntax_py(frame: str) -> tuple[bool, str]:
    """Validate column-zero @@TOKEN key=val syntax matching Rust validate_frame_syntax()."""
    if not frame.startswith("@@"):
        return False, "MISSING_SENTINEL"
    for b in frame.encode("utf-8"):
        if b < 0x20 or b == 0x7F:
            return False, "CONTROL_BYTE_FORBIDDEN"
    parts = frame[2:].split()
    if not parts:
        return False, "EMPTY_TOKEN"
    token = parts[0]
    if not _TOKEN_RE.match(token):
        return False, "INVALID_TOKEN_SYNTAX"
    for kv in parts[1:]:
        if "=" not in kv:
            return False, "MALFORMED_SLOT"
        key, val = kv.split("=", 1)
        if not key or not val or not _SLOT_KEY_RE.match(key):
            return False, "INVALID_SLOT_KEY_OR_VALUE"
    return True, token


def slice_lines_py(raw: str, start: int = 1, end: int = 40) -> tuple[int, int, int, str]:
    """Lossless 1-indexed line slicing matching Rust slice_lines()."""
    lines = raw.splitlines()
    total = len(lines)
    if total == 0:
        return 1, 0, 0, ""
    s = max(1, int(start))
    e = min(total, max(s, int(end)))
    if s > total:
        return s, e, total, ""
    return s, e, total, "\n".join(lines[s - 1 : e])
