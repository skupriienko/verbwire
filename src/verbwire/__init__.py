"""verbwire: Typed CPDLC Control Directive Stdio Wrapper & SHA-256 CAS Spill/Slice Engine."""

from __future__ import annotations

from .cas import VerbWireCasStore
from .frames import (
    CPDLC_OPCODES,
    SCALAR_SCHEMA,
    SENTINEL,
    decode_frame,
    encode_frame,
    extract_stream_frames,
    verify_dialogue,
)
from .runner import ExecutionReport, run_command, screen_argv, summarize_tool_output

__version__ = "0.1.0"

PROTOCOL_PROVENANCE: dict[str, dict[str, str]] = {
    "verbwire": {
        "name": "verbwire",
        "version": __version__,
        "heritage": "ICAO Doc 4444 CPDLC & Shannon Control/Payload Channel Separation",
        "role": (
            "Separation-in-time aviation CPDLC uppercase wire framing over Unix stdio "
            "paired with atomic SHA-256 CAS SPILL/SLICE and #![forbid(unsafe_code)] Rust worker"
        ),
    },
    "frames": {
        "module": "verbwire.frames",
        "role": "Column-zero @@TOKEN uppercase wire grammar, 8-type scalar schema, and reply FSM",
    },
    "cas": {
        "module": "verbwire.cas",
        "role": "Atomic POSIX os.replace() SHA-256 content-addressed SPILL/SLICE log store",
    },
    "runner": {
        "module": "verbwire.runner",
        "role": "Fail-closed shell=False subprocess runner with pre-flight argv screening",
    },
}

__all__ = [
    "CPDLC_OPCODES",
    "PROTOCOL_PROVENANCE",
    "SCALAR_SCHEMA",
    "SENTINEL",
    "ExecutionReport",
    "VerbWireCasStore",
    "__version__",
    "decode_frame",
    "encode_frame",
    "extract_stream_frames",
    "run_command",
    "screen_argv",
    "summarize_tool_output",
    "verify_dialogue",
]
