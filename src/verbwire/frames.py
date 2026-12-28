"""CPDLC-inspired typed uppercase wire frame encoder, decoder, and verifier for verbwire."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .rust_core import estimate_tokens_py, validate_frame_syntax

SENTINEL = "@@"
HEX_RE = re.compile(r"^[0-9a-f]{8,64}$")
SAFE_VAL_RE = re.compile(r"^[A-Za-z0-9_./:@+-]+$")

CPDLC_OPCODES: dict[str, tuple[str, ...]] = {
    "EXEC": ("PASS", "FAIL", "ERR", "TIMEOUT", "BLOCK", "SPILL"),
    "TEST": ("PASS", "FAIL", "ERR", "TIMEOUT", "SPILL"),
    "LINT": ("PASS", "FAIL", "WARN", "SPILL"),
    "BUILD": ("PASS", "FAIL", "ERR", "SPILL"),
    "SLICE": ("CHUNK", "MISSING", "ERR"),
    "SPILL": ("SLICE", "ACK", "OK", "DONE"),
    "PASS": ("DONE", "RECEIPT", "OK", "SLICE"),
    "FAIL": ("SLICE", "RETRY", "ROLLBACK", "HALT", "SPILL"),
    "ERR": ("SLICE", "RETRY", "HALT", "SPILL"),
    "TIMEOUT": ("RETRY", "HALT", "SLICE"),
    "BLOCK": ("HALT", "WAIT_HUMAN", "DONE"),
    "CHUNK": ("SLICE", "DONE", "OK", "MORE"),
    "MISSING": ("DONE", "ERR", "HALT"),
    "IO_ERR": ("RETRY", "HALT"),
    "OK": ("DONE", "RECEIPT", "SLICE"),
    "DONE": ("OK", "RECEIPT"),
    "ACK": ("DONE", "OK"),
    "WARN": ("PASS", "FAIL", "DONE", "SLICE"),
    "RECEIPT": ("DONE", "OK"),
    "RETRY": ("PASS", "FAIL", "ERR", "TIMEOUT"),
    "HALT": ("DONE", "WAIT_HUMAN"),
    "WAIT_HUMAN": ("APPROVE", "VETO", "DONE"),
    "APPROVE": ("EXEC", "DONE", "OK"),
    "VETO": ("HALT", "DONE"),
    "ROLLBACK": ("DONE", "OK", "ERR"),
    "MORE": ("SLICE", "DONE"),
}

SCALAR_SCHEMA: dict[str, str] = {
    "target": "path",
    "rc": "exit_code",
    "ms": "duration_ms",
    "count": "int",
    "lines": "int",
    "chars": "int",
    "start": "int",
    "end": "int",
    "sha256": "hex_hash",
    "reason": "str",
    "ok": "bool",
    "mode": "str",
}


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    """Compute canonical deterministic SHA-256 digest of a JSON-safe mapping."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _format_value(key: str, value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip()
    if not text or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
        raise ValueError(f"Invalid control/empty value for slot {key!r}")
    if " " in text or not SAFE_VAL_RE.match(text):
        text = re.sub(r"[^A-Za-z0-9_./:@+-]+", "_", text)
    return text or "_"


def validate_slot(key: str, raw_val: str) -> tuple[bool, Any]:
    """Validate and coerce one typed key=val wire slot."""
    expected = SCALAR_SCHEMA.get(key, "str")
    if expected == "bool":
        low = raw_val.lower()
        if low in ("true", "false"):
            return True, low == "true"
        return False, raw_val
    if expected == "int":
        try:
            return True, int(raw_val)
        except ValueError:
            return False, raw_val
    if expected == "exit_code":
        try:
            v = int(raw_val)
            return (-128 <= v <= 255), v
        except ValueError:
            return False, raw_val
    if expected == "duration_ms":
        try:
            v = int(raw_val)
            return v >= 0, v
        except ValueError:
            return False, raw_val
    if expected == "hex_hash":
        return bool(HEX_RE.match(raw_val.lower())), raw_val.lower()
    if expected == "path":
        return (".." not in raw_val and len(raw_val) > 0), raw_val
    return len(raw_val) > 0, raw_val


def encode_frame(token: str, params: Mapping[str, Any] | None = None, *, strict: bool = True) -> str:
    """Encode a canonical column-zero @@TOKEN key=val wire frame."""
    tok = token.strip().lstrip("@").upper()
    if strict and tok not in CPDLC_OPCODES:
        raise ValueError(f"Unknown VerbWire opcode: {tok!r}")
    slots: list[str] = []
    if params:
        for k in sorted(params):
            val = _format_value(k, params[k])
            ok, _ = validate_slot(k, val)
            if strict and not ok:
                raise ValueError(f"Slot validation failed: {k}={val!r}")
            slots.append(f"{k}={val}")
    frame = f"{SENTINEL}{tok}" + (" " + " ".join(slots) if slots else "")
    ok_syn, detail = validate_frame_syntax(frame, use_rust=False)
    if strict and not ok_syn:
        raise ValueError(f"Invalid encoded frame ({detail}): {frame!r}")
    return frame


def decode_frame(line: str, *, use_rust: bool = True) -> dict[str, Any]:
    """Decode and validate one column-zero @@TOKEN wire frame."""
    ok_syn, detail = validate_frame_syntax(line, use_rust=use_rust)
    if not ok_syn:
        return {"valid": False, "error": detail, "token": "", "params": {}}
    parts = line[2:].split()
    token = parts[0]
    params: dict[str, Any] = {}
    errors: list[str] = []
    if token not in CPDLC_OPCODES:
        errors.append(f"UNKNOWN_OPCODE:{token}")
    for kv in parts[1:]:
        k, raw_v = kv.split("=", 1)
        ok_slot, coerced = validate_slot(k, raw_v)
        if not ok_slot:
            errors.append(f"INVALID_SLOT:{k}={raw_v}")
        params[k] = coerced
    return {
        "valid": len(errors) == 0,
        "token": token,
        "params": params,
        "errors": errors,
        "tokens_est": estimate_tokens_py(line),
    }


def extract_stream_frames(stream_text: str, *, use_rust: bool = True) -> dict[str, Any]:
    """Extract only column-zero @@TOKEN frames from arbitrary stdout/stderr text."""
    frames: list[dict[str, Any]] = []
    ignored_lines = 0
    for idx, line in enumerate(stream_text.splitlines(), start=1):
        if line.startswith(SENTINEL):
            decoded = decode_frame(line, use_rust=use_rust)
            decoded["lineno"] = idx
            frames.append(decoded)
        else:
            ignored_lines += 1
    return {
        "valid": all(f["valid"] for f in frames),
        "frame_count": len(frames),
        "ignored_lines": ignored_lines,
        "frames": frames,
    }


def verify_dialogue(lines: Sequence[str] | str) -> dict[str, Any]:
    """Verify CPDLC frame syntax, slot types, and reply state transitions."""
    raw_lines = lines.splitlines() if isinstance(lines, str) else list(lines)
    parsed: list[dict[str, Any]] = []
    errors: list[str] = []
    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        dec = decode_frame(stripped)
        dec["lineno"] = idx
        if not dec["valid"]:
            errors.append(f"L{idx}:{dec.get('error') or dec.get('errors')}")
        parsed.append(dec)

    for prev, nxt in zip(parsed, parsed[1:], strict=False):
        p_tok = str(prev.get("token", ""))
        n_tok = str(nxt.get("token", ""))
        allowed = CPDLC_OPCODES.get(p_tok, ())
        if p_tok in CPDLC_OPCODES and n_tok in CPDLC_OPCODES and n_tok not in allowed:
            errors.append(f"INVALID_TRANSITION:{p_tok}->{n_tok}")

    report: dict[str, Any] = {
        "valid": len(errors) == 0 and len(parsed) > 0,
        "frame_count": len(parsed),
        "errors": errors,
        "frames": parsed,
    }
    report["receipt_sha256"] = canonical_sha256(
        {"valid": report["valid"], "errors": errors, "n": len(parsed)}
    )
    return report
