"""Fail-closed shell=False subprocess runner emitting typed VerbWire CPDLC frames."""

from __future__ import annotations

import re
import subprocess  # nosec B404
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cas import VerbWireCasStore
from .frames import canonical_sha256, encode_frame
from .rust_core import estimate_tokens_py, strip_ansi_py

CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_FORBIDDEN_EXES: frozenset[str] = frozenset({"eval", "exec"})
_SHELL_EXES: frozenset[str] = frozenset({"sh", "bash", "zsh", "dash", "fish", "cmd", "powershell", "pwsh"})
_PYTEST_PASS_RE = re.compile(r"(\d+)\s+passed", re.IGNORECASE)
_PYTEST_FAIL_RE = re.compile(r"(\d+)\s+failed", re.IGNORECASE)
_FOUND_ERR_RE = re.compile(r"Found\s+(\d+)\s+error", re.IGNORECASE)


def screen_argv(argv: Sequence[str]) -> tuple[bool, str]:
    """Fail-closed pre-flight screening of an explicit command argument vector."""
    if not argv:
        return False, "EMPTY_ARGV"
    items = [str(p) for p in argv]
    if not items[0].strip():
        return False, "EMPTY_EXECUTABLE"
    for part in items:
        if CONTROL_CHAR_RE.search(part):
            return False, "CONTROL_BYTE_IN_ARGV"
    exe = Path(items[0]).name.lower()
    if exe in _FORBIDDEN_EXES:
        return False, "FORBIDDEN_EVAL_EXECUTABLE"
    if exe in _SHELL_EXES and any(f in ("-c", "-lc", "/c", "-Command") for f in items[1:]):
        return False, "SHELL_C_INJECTION_BLOCKED"
    if exe == "rm" and any(a in ("-rf", "-fr") for a in items[1:]) and "/" in items[1:]:
        return False, "DESTRUCTIVE_RM_ROOT_BLOCKED"
    return True, "ALLOW"


@dataclass(frozen=True, slots=True)
class ExecutionReport:
    """Structured VerbWire subprocess report with typed frames and CAS pointer."""

    ok: bool
    blocked: bool
    exit_code: int
    elapsed_ms: int
    verdict_token: str
    frames: tuple[str, ...]
    wire_text: str
    spilled: bool
    sha256: str
    total_lines: int
    total_chars: int
    raw_tokens_est: int
    wire_tokens_est: int
    savings_pct: float
    inline_preview: str
    receipt_sha256: str
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize execution report into a JSON-safe dict."""
        return {
            "ok": self.ok,
            "blocked": self.blocked,
            "exit_code": self.exit_code,
            "elapsed_ms": self.elapsed_ms,
            "verdict_token": self.verdict_token,
            "frames": list(self.frames),
            "wire_text": self.wire_text,
            "spilled": self.spilled,
            "sha256": self.sha256,
            "total_lines": self.total_lines,
            "total_chars": self.total_chars,
            "raw_tokens_est": self.raw_tokens_est,
            "wire_tokens_est": self.wire_tokens_est,
            "savings_pct": self.savings_pct,
            "inline_preview": self.inline_preview,
            "receipt_sha256": self.receipt_sha256,
            "reason": self.reason,
        }


def summarize_tool_output(
    argv: Sequence[str],
    returncode: int,
    stdout: str,
    stderr: str,
    elapsed_ms: int,
) -> tuple[str, dict[str, Any]]:
    """Map CLI output and return code to a canonical verdict opcode and typed slots."""
    exe = Path(argv[0]).name.lower() if argv else "cmd"
    combined = strip_ansi_py(f"{stdout}\n{stderr}").strip()
    ms = max(0, int(elapsed_ms))

    if exe in ("pytest", "py.test") or "pytest" in argv[:3]:
        if returncode == 0:
            m = _PYTEST_PASS_RE.search(combined)
            params: dict[str, Any] = {"target": "pytest", "ms": ms}
            if m:
                params["count"] = int(m.group(1))
            return "PASS", params
        m = _PYTEST_FAIL_RE.search(combined)
        params = {"target": "pytest", "rc": returncode, "ms": ms}
        if m:
            params["count"] = int(m.group(1))
        return "FAIL", params

    if exe in ("ruff", "mypy"):
        if returncode == 0:
            return "PASS", {"target": exe, "count": 0, "ms": ms}
        m = _FOUND_ERR_RE.search(combined)
        params = {"target": exe, "rc": returncode, "ms": ms}
        if m:
            params["count"] = int(m.group(1))
        return "FAIL", params

    safe_target = re.sub(r"[^A-Za-z0-9._/-]+", "_", exe)[:48] or "cmd"
    if returncode == 0:
        return "PASS", {"target": safe_target, "ms": ms}
    if returncode == 124:
        return "TIMEOUT", {"target": safe_target, "ms": ms}
    return "FAIL", {"target": safe_target, "rc": returncode, "ms": ms}


def run_command(
    argv: Sequence[str],
    *,
    cas_store: VerbWireCasStore | None = None,
    cwd: Path | str | None = None,
    timeout_sec: float = 30.0,
    max_inline_lines: int = 12,
    use_rust: bool = True,
) -> ExecutionReport:
    """Wrap one explicit subprocess with shell=False and emit VerbWire frames."""
    allowed, reason = screen_argv(argv)
    if not allowed:
        frame = encode_frame("BLOCK", {"target": "argv", "reason": reason})
        return ExecutionReport(
            ok=False,
            blocked=True,
            exit_code=126,
            elapsed_ms=0,
            verdict_token="BLOCK",
            frames=(frame,),
            wire_text=frame,
            spilled=False,
            sha256="",
            total_lines=0,
            total_chars=0,
            raw_tokens_est=0,
            wire_tokens_est=estimate_tokens_py(frame),
            savings_pct=0.0,
            inline_preview="",
            receipt_sha256=canonical_sha256({"blocked": True, "reason": reason, "frame": frame}),
            reason=reason,
        )

    store = cas_store if cas_store is not None else VerbWireCasStore()
    started = time.monotonic()
    cmd_list = [str(x) for x in argv]
    try:
        proc = subprocess.run(  # nosec B603
            cmd_list,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=max(0.5, float(timeout_sec)),
            shell=False,
            check=False,
        )
        rc = int(proc.returncode)
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        rc = 124
        stdout = str(exc.stdout or "")
        stderr = str(exc.stderr or "Command timed out")
    except OSError as exc:
        elapsed = int((time.monotonic() - started) * 1000)
        err_frame = encode_frame("IO_ERR", {"target": Path(cmd_list[0]).name, "reason": type(exc).__name__})
        return ExecutionReport(
            ok=False,
            blocked=False,
            exit_code=127,
            elapsed_ms=elapsed,
            verdict_token="IO_ERR",
            frames=(err_frame,),
            wire_text=err_frame,
            spilled=False,
            sha256="",
            total_lines=0,
            total_chars=0,
            raw_tokens_est=0,
            wire_tokens_est=estimate_tokens_py(err_frame),
            savings_pct=0.0,
            inline_preview="",
            receipt_sha256=canonical_sha256({"io_err": type(exc).__name__, "frame": err_frame}),
            reason=str(exc),
        )

    elapsed_ms = int((time.monotonic() - started) * 1000)
    combined = (stdout + ("\n" + stderr if stderr else "")).strip("\n")
    verdict_token, verdict_params = summarize_tool_output(cmd_list, rc, stdout, stderr, elapsed_ms)
    primary_frame = encode_frame(verdict_token, verdict_params)

    spill_res = store.spill(
        combined,
        verdict_token=verdict_token,
        target=str(verdict_params.get("target", "stdio")),
        exit_code=rc,
        duration_ms=elapsed_ms,
        max_inline_lines=max_inline_lines,
        use_rust=use_rust,
    )
    total_lines = int(spill_res["lines"])
    total_chars = int(spill_res["chars"])
    raw_tokens = int(spill_res["raw_tokens_est"])
    short_sha = str(spill_res["short_sha256"])
    spilled = total_lines > max_inline_lines

    frames: list[str] = [primary_frame]
    if spilled:
        frames.append(str(spill_res["spill_frame"]))
        inline_preview = ""
    else:
        inline_preview = strip_ansi_py(combined)

    wire_text = "\n".join(frames)
    wire_tokens = estimate_tokens_py(wire_text)
    savings_pct = (
        round((1.0 - (wire_tokens / raw_tokens)) * 100.0, 2)
        if raw_tokens > 0 and wire_tokens < raw_tokens
        else 0.0
    )
    receipt = canonical_sha256(
        {"exit_code": rc, "frames": frames, "sha256": short_sha, "total_lines": total_lines}
    )
    return ExecutionReport(
        ok=(rc == 0),
        blocked=False,
        exit_code=rc,
        elapsed_ms=elapsed_ms,
        verdict_token=verdict_token,
        frames=tuple(frames),
        wire_text=wire_text,
        spilled=spilled,
        sha256=short_sha,
        total_lines=total_lines,
        total_chars=total_chars,
        raw_tokens_est=raw_tokens,
        wire_tokens_est=wire_tokens,
        savings_pct=savings_pct,
        inline_preview=inline_preview,
        receipt_sha256=receipt,
    )
