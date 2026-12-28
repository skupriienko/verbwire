"""Content-addressed SHA-256 SPILL/SLICE blob store with atomic POSIX writes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .frames import canonical_sha256, encode_frame
from .rust_core import estimate_tokens_py, slice_lines, strip_ansi_and_index

SHA256_PREFIX_RE = re.compile(r"^[0-9a-f]{8,64}$")


class VerbWireCasStore:
    """Lossless SHA-256 content-addressed store for SPILL/SLICE separation in time."""

    def __init__(self, root_dir: Path | str | None = None) -> None:
        self._root_dir: Path | None = Path(root_dir).resolve() if root_dir is not None else None
        self._blobs: dict[str, str] = {}
        self._meta: dict[str, dict[str, Any]] = {}
        if self._root_dir is not None:
            self._root_dir.mkdir(parents=True, exist_ok=True)

    def _atomic_write(self, target: Path, text: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".vw-", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def spill(
        self,
        raw_output: str,
        *,
        verdict_token: str = "OK",
        target: str = "stdio",
        exit_code: int = 0,
        duration_ms: int = 0,
        max_inline_lines: int = 12,
        use_rust: bool = True,
    ) -> dict[str, Any]:
        """Strip ANSI escapes, store raw text by SHA-256, and emit compact @@SPILL frame."""
        indexed = strip_ansi_and_index(raw_output, use_rust=use_rust)
        cleaned = str(indexed["cleaned"])
        full_sha = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
        short_sha = full_sha[:12]
        line_count = int(indexed["lines"])
        char_count = int(indexed["chars"])
        raw_tokens = int(indexed["tokens_est"])

        self._blobs[full_sha] = cleaned
        self._blobs[short_sha] = cleaned

        v_tok = verdict_token.strip().lstrip("@").upper()
        v_params: dict[str, Any] = {"target": target, "ms": max(0, int(duration_ms))}
        if v_tok in ("FAIL", "ERR"):
            v_params["rc"] = int(exit_code)
        verdict_frame = encode_frame(v_tok, v_params)
        spill_frame = encode_frame(
            "SPILL",
            {"target": target, "sha256": short_sha, "lines": line_count, "chars": char_count},
        )
        wire_text = f"{verdict_frame}\n{spill_frame}"
        wire_tokens = estimate_tokens_py(wire_text)
        savings_pct = (
            round((1.0 - (wire_tokens / raw_tokens)) * 100.0, 2)
            if raw_tokens > 0 and wire_tokens < raw_tokens
            else 0.0
        )

        meta: dict[str, Any] = {
            "sha256": full_sha,
            "short_sha256": short_sha,
            "fnv1a": str(indexed["fnv1a"]),
            "backend": str(indexed["backend"]),
            "target": target,
            "verdict_token": v_tok,
            "exit_code": int(exit_code),
            "duration_ms": int(duration_ms),
            "lines": line_count,
            "chars": char_count,
            "spilled": line_count > max_inline_lines,
        }
        self._meta[full_sha] = meta
        self._meta[short_sha] = meta

        if self._root_dir is not None:
            self._atomic_write(self._root_dir / f"{short_sha}.log", cleaned)
            self._atomic_write(
                self._root_dir / f"{short_sha}.meta.json",
                json.dumps(meta, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
            )

        out: dict[str, Any] = {
            **meta,
            "verdict_frame": verdict_frame,
            "spill_frame": spill_frame,
            "wire_text": wire_text,
            "raw_tokens_est": raw_tokens,
            "wire_tokens_est": wire_tokens,
            "token_savings_pct": savings_pct,
            "persisted": self._root_dir is not None,
        }
        out["receipt_sha256"] = canonical_sha256(
            {"sha256": full_sha, "wire_text": wire_text, "lines": line_count}
        )
        return out

    def _resolve(self, sha256_prefix: str) -> tuple[str, str] | None:
        key = sha256_prefix.strip().lower()
        if not SHA256_PREFIX_RE.match(key):
            raise ValueError(f"Invalid SHA-256 prefix: {sha256_prefix!r}")
        if key in self._blobs:
            return key[:12], self._blobs[key]
        for stored, content in self._blobs.items():
            if stored.startswith(key):
                return stored[:12], content
        if self._root_dir is not None:
            direct = self._root_dir / f"{key[:12]}.log"
            if direct.is_file():
                return key[:12], direct.read_text(encoding="utf-8")
            for candidate in sorted(self._root_dir.glob("*.log")):
                if candidate.stem.startswith(key):
                    return candidate.stem, candidate.read_text(encoding="utf-8")
        return None

    def slice(
        self,
        sha256_prefix: str,
        *,
        start: int = 1,
        end: int = 40,
        use_rust: bool = True,
    ) -> dict[str, Any]:
        """Retrieve an exact 1-indexed lossless line window framed with @@CHUNK."""
        found = self._resolve(sha256_prefix)
        if found is None:
            return {
                "found": False,
                "sha256": sha256_prefix[:12],
                "frame": encode_frame("MISSING", {"target": sha256_prefix[:12]}),
                "content": "",
            }
        short_sha, raw_text = found
        s, e, total, content = slice_lines(raw_text, start=start, end=end, use_rust=use_rust)
        frame = encode_frame("CHUNK", {"start": s, "end": e, "chars": len(content)})
        return {
            "found": True,
            "sha256": short_sha,
            "start": s,
            "end": e,
            "total_lines": total,
            "has_more": e < total,
            "frame": frame,
            "content": content,
        }

    def status(self) -> dict[str, Any]:
        """Return bounded store counts without exposing host paths."""
        disk_blobs = (
            len(list(self._root_dir.glob("*.log")))
            if self._root_dir is not None and self._root_dir.is_dir()
            else 0
        )
        return {
            "ok": True,
            "persistent": self._root_dir is not None,
            "memory_blobs": len({k[:12] for k in self._blobs}),
            "disk_blobs": disk_blobs,
        }
