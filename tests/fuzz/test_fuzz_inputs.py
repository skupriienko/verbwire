"""Deterministic 300-seed adversarial fuzz harness for verbwire parsers and screening."""

from __future__ import annotations

import random

from verbwire import decode_frame, extract_stream_frames, screen_argv
from verbwire.rust_core import strip_ansi_and_index


def test_fuzz_300_adversarial_inputs_never_crash() -> None:
    rng = random.Random(332001)
    alphabet = "abcXYZ0123456789@#=-/\\ \t\n\r\x1b[\x00\x7f"
    for _ in range(300):
        n = rng.randint(0, 120)
        sample = "".join(rng.choice(alphabet) for _ in range(n))
        _ = decode_frame(sample, use_rust=False)
        _ = extract_stream_frames(sample, use_rust=False)
        _ = strip_ansi_and_index(sample, use_rust=False)
        ok, _reason = screen_argv([sample])
        if "\x00" in sample or "\n" in sample or "\r" in sample or "\x1b" in sample:
            assert ok is False
