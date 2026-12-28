"""6-tool zero-dependency Stdio JSON-RPC 2.0 MCP server for verbwire."""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from typing import Any

from . import PROTOCOL_PROVENANCE, __version__
from .cas import VerbWireCasStore
from .frames import decode_frame, extract_stream_frames, verify_dialogue
from .runner import run_command
from .rust_core import find_worker_binary, strip_ansi_and_index, worker_ping

MAX_MCP_CHARS = 8000
_SHARED_CAS = VerbWireCasStore()

MCP_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "verbwire_run",
        "description": (
            "Wrap an explicit subprocess argv (shell=False) into typed @@TOKEN "
            "CPDLC frames with SHA-256 CAS spill."
        ),
    },
    {
        "name": "verbwire_spill",
        "description": (
            "Strip ANSI escapes and spill raw log output into a SHA-256 CAS store "
            "returning @@SPILL."
        ),
    },
    {
        "name": "verbwire_slice",
        "description": (
            "Retrieve a lossless 1-indexed line window framed with @@CHUNK from "
            "the SHA-256 CAS store."
        ),
    },
    {
        "name": "verbwire_transduce",
        "description": (
            "Decode a @@TOKEN frame, extract stream frames, or verify a multi-line "
            "CPDLC dialogue."
        ),
    },
    {
        "name": "verbwire_lineage",
        "description": (
            "Return protocol provenance, ICAO CPDLC heritage, and subsystem "
            "architecture metadata."
        ),
    },
    {
        "name": "verbwire_doctor",
        "description": "Report Python runtime, Pure Safe Rust worker availability, and parity status.",
    },
)


def _bound_output(payload: Any) -> str:
    text = json.dumps(payload, indent=2, ensure_ascii=True)
    if len(text) <= MAX_MCP_CHARS:
        return text
    return text[: MAX_MCP_CHARS - 20] + "\n... [TRUNCATED]"


def _resolve_store(cas_dir: Any) -> VerbWireCasStore:
    if isinstance(cas_dir, str) and cas_dir.strip():
        return VerbWireCasStore(cas_dir.strip())
    return _SHARED_CAS


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch one verbwire MCP tool call deterministically."""
    if name == "verbwire_run":
        raw_argv = arguments.get("argv") or []
        argv = [str(item) for item in raw_argv] if isinstance(raw_argv, list) else []
        store = _resolve_store(arguments.get("cas_dir"))
        return run_command(
            argv,
            cas_store=store,
            timeout_sec=float(arguments.get("timeout_sec", 30.0)),
            max_inline_lines=int(arguments.get("max_inline_lines", 12)),
        ).to_dict()

    if name == "verbwire_spill":
        store = _resolve_store(arguments.get("cas_dir"))
        return store.spill(
            str(arguments.get("text") or ""),
            verdict_token=str(arguments.get("token") or "OK"),
            target=str(arguments.get("target") or "stdio"),
            exit_code=int(arguments.get("exit_code", 0)),
            duration_ms=int(arguments.get("duration_ms", 0)),
            max_inline_lines=int(arguments.get("max_inline_lines", 12)),
        )

    if name == "verbwire_slice":
        store = _resolve_store(arguments.get("cas_dir"))
        return store.slice(
            str(arguments.get("sha256") or ""),
            start=int(arguments.get("start", 1)),
            end=int(arguments.get("end", 40)),
        )

    if name == "verbwire_transduce":
        mode = str(arguments.get("mode") or "verify").strip().lower()
        text = str(arguments.get("text") or "")
        if mode == "decode":
            return decode_frame(text)
        if mode == "extract":
            return extract_stream_frames(text)
        return verify_dialogue(text)

    if name == "verbwire_lineage":
        return {"version": __version__, "provenance": PROTOCOL_PROVENANCE}

    if name == "verbwire_doctor":
        pong = worker_ping()
        sample = "\x1b[31mERR\x1b[0m\nok"
        py_res = strip_ansi_and_index(sample, use_rust=False)
        rs_res = strip_ansi_and_index(sample, use_rust=True)
        parity = py_res["cleaned"] == rs_res["cleaned"] and py_res["fnv1a"] == rs_res["fnv1a"]
        return {
            "ok": parity,
            "version": __version__,
            "rust_worker_available": pong is not None,
            "rust_worker_path": str(find_worker_binary()) if find_worker_binary() else None,
            "parity_ok": parity,
        }

    raise ValueError(f"Unknown MCP tool: {name!r}")


def handle_jsonrpc(req: dict[str, Any]) -> dict[str, Any]:
    """Handle one JSON-RPC 2.0 MCP message."""
    req_id = req.get("id")
    method = str(req.get("method") or "")
    params = req.get("params") or {}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "verbwire-mcp", "version": __version__},
            },
        }
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": t["name"],
                        "description": t["description"],
                        "inputSchema": {"type": "object", "additionalProperties": True},
                    }
                    for t in MCP_TOOLS
                ]
            },
        }
    if method == "tools/call":
        try:
            out = call_tool(str(params.get("name") or ""), dict(params.get("arguments") or {}))
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": False,
                    "structuredContent": out,
                    "content": [{"type": "text", "text": _bound_output(out)}],
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run Stdio JSON-RPC 2.0 MCP server loop."""
    _ = argv
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(req, dict):
            resp = handle_jsonrpc(req)
            sys.stdout.write(json.dumps(resp, ensure_ascii=True) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
