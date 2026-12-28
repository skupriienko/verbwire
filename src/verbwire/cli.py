"""Zero-dependency CLI entrypoint for verbwire."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from . import PROTOCOL_PROVENANCE, __version__
from .cas import VerbWireCasStore
from .frames import decode_frame, verify_dialogue
from .runner import run_command
from .rust_core import find_worker_binary, strip_ansi_and_index, worker_ping


def build_parser() -> argparse.ArgumentParser:
    """Build top-level CLI parser for verbwire."""
    parser = argparse.ArgumentParser(
        prog="verbwire",
        description="Typed uppercase CPDLC control directive stdio wrapper with SHA-256 CAS SPILL/SLICE.",
    )
    parser.add_argument("--version", action="version", version=f"verbwire {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Wrap subprocess stdout/stderr into typed @@TOKEN frames.")
    p_run.add_argument("--cas-dir", default=None)
    p_run.add_argument("--max-inline-lines", type=int, default=12)
    p_run.add_argument("--timeout-sec", type=float, default=30.0)
    p_run.add_argument("--json", action="store_true")
    p_run.add_argument("cmd_args", nargs=argparse.REMAINDER)

    p_sp = sub.add_parser("spill", help="Spill verbose text into SHA-256 CAS.")
    p_sp.add_argument("--cas-dir", default=None)
    p_sp.add_argument("--target", default="stdio")
    p_sp.add_argument("--token", default="OK")
    p_sp.add_argument("--exit-code", type=int, default=0)
    p_sp.add_argument("--text", required=True)
    p_sp.add_argument("--json", action="store_true")

    p_sl = sub.add_parser("slice", help="Slice a 1-indexed line window from SHA-256 CAS.")
    p_sl.add_argument("--cas-dir", required=True)
    p_sl.add_argument("--sha256", required=True)
    p_sl.add_argument("--start", type=int, default=1)
    p_sl.add_argument("--end", type=int, default=40)
    p_sl.add_argument("--json", action="store_true")

    p_dec = sub.add_parser("decode", help="Decode and validate a single @@TOKEN frame.")
    p_dec.add_argument("frame")
    p_dec.add_argument("--json", action="store_true")

    p_ver = sub.add_parser("verify", help="Verify a multi-line directive dialogue.")
    p_ver.add_argument("--text", required=True)
    p_ver.add_argument("--json", action="store_true")

    p_doc = sub.add_parser("doctor", help="Check Python runtime, Pure Safe Rust worker, and parity.")
    p_doc.add_argument("--json", action="store_true")
    return parser


def _emit(payload: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(payload.get("wire_text") or json.dumps(payload, sort_keys=True, ensure_ascii=True))


def main(argv: Sequence[str] | None = None) -> int:
    """Execute verbwire CLI subcommand."""
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    as_json = bool(getattr(args, "json", False))

    if args.command == "run":
        raw_cmd = list(args.cmd_args or [])
        if raw_cmd and raw_cmd[0] == "--":
            raw_cmd = raw_cmd[1:]
        store = VerbWireCasStore(args.cas_dir) if args.cas_dir else VerbWireCasStore()
        res = run_command(
            raw_cmd,
            cas_store=store,
            timeout_sec=args.timeout_sec,
            max_inline_lines=args.max_inline_lines,
        )
        _emit(res.to_dict(), as_json=as_json)
        return 0 if res.ok else (res.exit_code or 1)

    if args.command == "spill":
        store = VerbWireCasStore(args.cas_dir) if args.cas_dir else VerbWireCasStore()
        res_d = store.spill(args.text, verdict_token=args.token, target=args.target, exit_code=args.exit_code)
        _emit(res_d, as_json=as_json)
        return 0

    if args.command == "slice":
        store = VerbWireCasStore(args.cas_dir)
        res_d = store.slice(args.sha256, start=args.start, end=args.end)
        _emit(res_d, as_json=as_json)
        return 0 if res_d.get("found") else 1

    if args.command == "decode":
        res_d = decode_frame(args.frame)
        _emit(res_d, as_json=as_json)
        return 0 if res_d.get("valid") else 1

    if args.command == "verify":
        res_d = verify_dialogue(args.text)
        _emit(res_d, as_json=as_json)
        return 0 if res_d.get("valid") else 1

    # doctor
    worker_path = find_worker_binary()
    pong = worker_ping()
    sample = "\x1b[32mPASS\x1b[0m line 1\nline 2"
    py_idx = strip_ansi_and_index(sample, use_rust=False)
    rs_idx = strip_ansi_and_index(sample, use_rust=True)
    parity_ok = (
        py_idx["cleaned"] == rs_idx["cleaned"]
        and py_idx["fnv1a"] == rs_idx["fnv1a"]
        and py_idx["tokens_est"] == rs_idx["tokens_est"]
    )
    report: dict[str, Any] = {
        "ok": parity_ok,
        "version": __version__,
        "python": sys.version.split()[0],
        "rust_worker_available": pong is not None,
        "rust_worker_path": str(worker_path) if worker_path else None,
        "parity_ok": parity_ok,
        "provenance": PROTOCOL_PROVENANCE,
    }
    _emit(report, as_json=as_json)
    return 0 if parity_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
