"""Property-based Hypothesis tests for verbwire lossless CAS and wire round-trips."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from verbwire import VerbWireCasStore, decode_frame, encode_frame
from verbwire.rust_core import (
    estimate_tokens_py,
    fnv1a_hex_py,
    slice_lines,
    slice_lines_py,
    strip_ansi_and_index,
)


@settings(max_examples=50)
@given(
    lines=st.lists(
        st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), min_size=1, max_size=40),
        min_size=1,
        max_size=25,
    )
)
def test_spill_then_slice_full_is_lossless(lines: list[str]) -> None:
    raw = "\n".join(lines)
    store = VerbWireCasStore()
    sp = store.spill(raw, verdict_token="OK", target="prop", use_rust=False)
    sl = store.slice(sp["short_sha256"], start=1, end=len(lines), use_rust=False)
    assert sl["found"] is True
    assert sl["content"] == raw


@settings(max_examples=40)
@given(count=st.integers(min_value=0, max_value=10000), ms=st.integers(min_value=0, max_value=60000))
def test_frame_roundtrip_preserves_ints(count: int, ms: int) -> None:
    frame = encode_frame("PASS", {"count": count, "ms": ms, "target": "suite"})
    dec = decode_frame(frame, use_rust=False)
    assert dec["valid"] is True
    assert dec["params"]["count"] == count
    assert dec["params"]["ms"] == ms


@settings(max_examples=25)
@given(text=st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), min_size=0, max_size=120))
def test_rust_python_parity_on_ascii_streams(text: str) -> None:
    rs = strip_ansi_and_index(text, use_rust=True)
    assert rs["fnv1a"] == fnv1a_hex_py(rs["cleaned"])
    assert rs["tokens_est"] == estimate_tokens_py(rs["cleaned"])
    assert slice_lines(text, 1, 5, use_rust=True) == slice_lines_py(text, 1, 5)
