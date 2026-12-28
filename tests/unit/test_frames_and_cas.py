"""Unit tests for verbwire frames, CAS SPILL/SLICE store, and fail-closed runner."""

from __future__ import annotations

import sys
from pathlib import Path

from verbwire import (
    VerbWireCasStore,
    decode_frame,
    encode_frame,
    extract_stream_frames,
    run_command,
    screen_argv,
    verify_dialogue,
)


def test_frame_encode_decode_and_extract() -> None:
    frame = encode_frame("PASS", {"target": "tests/", "count": 12, "ms": 45})
    assert frame == "@@PASS count=12 ms=45 target=tests/"
    dec = decode_frame(frame)
    assert dec["valid"] is True
    assert dec["token"] == "PASS"
    assert dec["params"]["count"] == 12

    stream = "noisy log\n  indented @@FAIL\n@@PASS target=tests/ count=12\nmore noise"
    extracted = extract_stream_frames(stream)
    assert extracted["frame_count"] == 1
    assert extracted["ignored_lines"] == 3


def test_cas_spill_and_lossless_slice(tmp_path: Path) -> None:
    store = VerbWireCasStore(tmp_path)
    raw = "\n".join(f"\x1b[32mline {i}\x1b[0m" for i in range(1, 51))
    spilled = store.spill(raw, verdict_token="FAIL", target="pytest", exit_code=1)
    assert spilled["persisted"] is True
    assert spilled["lines"] == 50
    assert spilled["token_savings_pct"] > 50.0

    # Reload from fresh store instance backed by same disk CAS directory.
    reloaded = VerbWireCasStore(tmp_path)
    sliced = reloaded.slice(spilled["short_sha256"], start=20, end=22)
    assert sliced["found"] is True
    assert sliced["content"] == "line 20\nline 21\nline 22"
    assert sliced["frame"].startswith("@@CHUNK ")


def test_runner_and_preflight_argv_screen(tmp_path: Path) -> None:
    ok, reason = screen_argv(["sh", "-c", "id"])
    assert ok is False
    assert reason == "SHELL_C_INJECTION_BLOCKED"

    store = VerbWireCasStore(tmp_path)
    rep = run_command(
        [sys.executable, "-c", "for i in range(30): print(f'row {i}')"],
        cas_store=store,
        max_inline_lines=5,
    )
    assert rep.ok is True
    assert rep.spilled is True
    assert "@@SPILL" in rep.wire_text
    assert verify_dialogue(["@@TEST target=suite", rep.frames[0], "@@DONE"])["valid"] is True
