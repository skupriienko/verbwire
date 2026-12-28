"""Boundary and mutation-killing tests for verbwire invariants and Rust parity."""

from __future__ import annotations

import pytest

from verbwire import VerbWireCasStore, decode_frame, encode_frame, screen_argv
from verbwire.rust_core import (
    slice_lines,
    slice_lines_py,
    strip_ansi_and_index,
    validate_frame_syntax,
    validate_frame_syntax_py,
)


def test_kill_sentinel_and_control_byte_mutants() -> None:
    assert validate_frame_syntax_py("PASS target=x")[0] is False
    assert validate_frame_syntax_py("@@PASS target=x\n")[0] is False
    assert validate_frame_syntax_py("@@pass target=x")[0] is False
    assert validate_frame_syntax_py("@@PASS badslot")[0] is False
    assert validate_frame_syntax(
        "@@PASS target=x", use_rust=True
    ) == validate_frame_syntax_py("@@PASS target=x")


def test_kill_cas_prefix_and_argv_mutants() -> None:
    store = VerbWireCasStore()
    with pytest.raises(ValueError):
        store.slice("../etc/passwd")
    assert store.slice("deadbeef1234")["found"] is False

    assert screen_argv([]) == (False, "EMPTY_ARGV")
    assert screen_argv(["rm", "-rf", "/"]) == (False, "DESTRUCTIVE_RM_ROOT_BLOCKED")
    assert screen_argv(["eval", "true"]) == (False, "FORBIDDEN_EVAL_EXECUTABLE")
    assert screen_argv(["python3", "--version"]) == (True, "ALLOW")


def test_kill_ansi_and_slice_boundary_mutants() -> None:
    raw = "\x1b[31mA\x1b[0m\nB\nC"
    rs = strip_ansi_and_index(raw, use_rust=True)
    py = strip_ansi_and_index(raw, use_rust=False)
    assert rs["cleaned"] == py["cleaned"] == "A\nB\nC"
    assert rs["fnv1a"] == py["fnv1a"]
    assert slice_lines("a\nb\nc", 2, 2, use_rust=True) == slice_lines_py("a\nb\nc", 2, 2) == (2, 2, 3, "b")
    assert decode_frame(encode_frame("FAIL", {"rc": 1, "target": "t"}))["params"]["rc"] == 1
