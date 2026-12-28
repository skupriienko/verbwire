# verbwire — Architecture

`verbwire` (`v0.1.0`) wraps verbose, non-interactive CLI `stdout`/`stderr` streams into 1–2 typed uppercase control frames (`@@PASS`, `@@FAIL`, `@@SPILL`) inspired by aviation Controller-Pilot Data Link Communications (CPDLC, ICAO Doc 4444), while persisting the complete ANSI-stripped log atomically in a local SHA-256 Content-Addressed Store (`VerbWireCasStore`) for lossless on-demand `@@SLICE` / `@@CHUNK` recovery.

## System Topology & Dataflow

```text
+-------------------------------------------------------------------------+
|                    Agent / CI Harness / CLI Caller                      |
|                    (explicit argv: list[str])                           |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|                 runner.py: screen_argv() [Fail-Closed]                  |
|   Rejects empty argv, control bytes, sh -c / bash -c / cmd /c,          |
|   eval / exec, and rm -rf / -> emits @@BLOCK (exit_code=126)            |
+------------------------------------+------------------------------------+
                                     | (shell=False, stdin=DEVNULL)
                                     v
+-------------------------------------------------------------------------+
|               Child Subprocess (stdout + stderr capture)                |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
|        rust/src/lib.rs (`verbwire-worker`, #![forbid(unsafe_code)])     |
|        & src/verbwire/rust_core/ (1:1 Pure-Python Parity Fallback)      |
|   - ANSI CSI sequence stripping                                         |
|   - 64-bit FNV-1a fingerprinting & BPE token estimation                 |
|   - Column-zero @@TOKEN frame syntax validation & 1-indexed slicing     |
+--------------------+---------------------------------+------------------+
                     |                                 |
      (t_0: <= 20 tokens on wire)            (atomic POSIX os.replace)
                     v                                 v
+----------------------------------+   +----------------------------------+
|  frames.py: CPDLC Control Plane  |   |  cas.py: VerbWireCasStore        |
|  - SENTINEL = "@@" at column 0   |   |  - Temp file + fsync +           |
|  - 26 closed CPDLC_OPCODES       |   |    os.replace() -> <sha12>.log   |
|  - Typed SCALAR_SCHEMA bounds    |   |  - Lossless store.slice(s, e)    |
|  - verify_dialogue() FSM receipt |   |    -> @@CHUNK exact lines        |
+----------------------------------+   +----------------------------------+
                     |                                 |
                     +----------------+----------------+
                                      |
                                      v
             +-----------------------------------------------+
             |  Surfaces: cli.py (`verbwire`)                |
             |            mcp_server.py (`verbwire-mcp`)     |
             |            6 tools, JSON-RPC 2.0 (2024-11-05) |
             +-----------------------------------------------+
```

## Module Breakdown

### 1. `src/verbwire/frames.py` — Control-Plane Frame Codec & CPDLC FSM
- Implements the column-zero `SENTINEL = "@@"` grammar (`[A-Z][A-Z0-9_]*`) and rejects control bytes (`CONTROL_CHAR_RE`: `< 0x20`, `0x7f`) fail-closed to defeat in-band log prompt injection.
- Enforces the closed 26-opcode aviation-style vocabulary (`CPDLC_OPCODES`) and typed scalar validation (`SCALAR_SCHEMA`: `rc` in `[-128, 255]`, non-negative `ms`, 8–64 hex `sha256`, traversal-free `path`, strict `bool`).
- Exposes `encode_frame()`, `decode_frame()`, `extract_stream_frames()`, and `verify_dialogue()` (which audits reply transitions and emits canonical sorted-key SHA-256 receipts via `canonical_sha256()`).

### 2. `src/verbwire/cas.py` — Atomic SHA-256 Content-Addressed Store
- Implements `VerbWireCasStore` with `_atomic_write()`: writes ANSI-stripped raw output to a temporary file, calls `fsync`, and atomically promotes it via POSIX `os.replace()` to `<sha12>.log`.
- Exposes `store.slice(sha256, start, end)` to retrieve any exact 1-indexed window losslessly as an `@@CHUNK` frame without re-running the upstream command.

### 3. `src/verbwire/runner.py` — Fail-Closed Subprocess Runner
- Screens every command vector via `screen_argv()` before process creation, returning `@@BLOCK` (`exit_code = 126`) for empty vectors, control characters, shell wrappers (`sh -c`, `bash -c`, `cmd /c`), `eval`/`exec`, or destructive root deletes (`rm -rf /`).
- Spawns processes strictly with `shell=False` and `stdin=DEVNULL`.
- Summarizes common developer tools (`summarize_tool_output()`) such as `pytest`, `ruff`, `mypy`, and exit counts into canonical scalar slots; spills verbose streams exceeding `max_inline_lines` to `VerbWireCasStore`.

### 4. `rust/src/lib.rs`, `rust/src/main.rs`, and `src/verbwire/rust_core/`
- Zero-external-crate `#![forbid(unsafe_code)]` Rust worker (`verbwire-worker`) handling ANSI CSI stripping, 64-bit FNV-1a fingerprinting, BPE token estimation, frame validation, and 1-indexed line slicing over JSON-over-stdio.
- Automatic bit-identical fallback in `verbwire.rust_core.fallback` whenever the compiled binary is absent.

### 5. `src/verbwire/cli.py` and `src/verbwire/mcp_server.py`
- `verbwire`: CLI supporting `doctor`, `run`, `spill`, `slice`, `decode`, and `verify` with `--json` output.
- `verbwire-mcp`: Zero-dependency Stdio JSON-RPC 2.0 MCP server (`2024-11-05`) exposing 6 tools: `verbwire_run`, `verbwire_spill`, `verbwire_slice`, `verbwire_transduce`, `verbwire_lineage`, and `verbwire_doctor`.

## Conformance Profiles (A–D)

| Profile | Name | Required Guarantees |
| :--- | :--- | :--- |
| **Profile A** | Frame Codec | Column-zero `@@TOKEN` syntax, control-byte rejection, 8-type `SCALAR_SCHEMA`, `extract_stream_frames()` |
| **Profile B** | CAS Spill & Slice | Profile A + ANSI CSI stripping, SHA-256 addressing, atomic `os.replace()`, lossless `@@CHUNK` slicing |
| **Profile C** | Fail-Closed Runner | Profile B + `screen_argv()`, `shell=False`/`stdin=DEVNULL`, tool summarizers, dialogue FSM verification |
| **Profile D** | Polyglot Worker & Tooling | Profile C + `#![forbid(unsafe_code)]` Rust worker parity, 6 CLI commands, 6-tool Stdio MCP server |

## Wire Framing Invariants

- **Column-Zero Anchor:** Frames are recognized exclusively when `@@` begins at byte offset 0 of a line.
- **Closed Vocabulary:** Only the 26 uppercase aviation-style tokens in `CPDLC_OPCODES` are legal opcodes.
- **Control-Byte Prohibition:** Any byte `< 0x20` (other than line endings) or `0x7f` causes fail-closed rejection.
- **Typed Scalars:** `exit_code`/`rc` must lie in `[-128, 255]`; `duration_ms`/`ms` must be non-negative; `sha256` must be 8–64 lowercase hex characters; `path` must contain no traversal segments.
- **Canonical Receipts:** `canonical_sha256()` hashes sorted-key JSON representations for deterministic audit verification.
- **Time-Separated Context:** At `t_0`, the agent receives `<= 20` tokens on the wire (`@@PASS`/`@@FAIL` + `@@SPILL`); raw lines are fetched at `t_1` only via `@@SLICE` -> `@@CHUNK`.

## Failure Modes & Effects Analysis (AIAG-VDA FMEA)

| ID | Failure Mode | Potential Effect | Severity (1-10) | Mitigation |
| :--- | :--- | :--- | :---: | :--- |
| **FM-01** | Untrusted log line mimics `PASS` / `OK` | Prompt injection / false green verdict | 9 | `frames.py` parses only column-zero `@@[A-Z][A-Z0-9_]*` lines |
| **FM-02** | Control bytes inside frame values | Terminal spoofing / parser desync | 8 | `CONTROL_CHAR_RE` rejects `< 0x20` and `0x7f` fail-closed |
| **FM-03** | Shell injection via `bash -c` / `sh -c` | Arbitrary command execution | 10 | `screen_argv()` returns `@@BLOCK` (rc=126); `shell=False` always |
| **FM-04** | Partial write to CAS log on crash | Corrupt or truncated audit trail | 8 | `_atomic_write()` uses temp file + `fsync` + POSIX `os.replace()` |
| **FM-05** | Verbose log floods agent context | 4,000+ token burn / attention dilution | 7 | Time-separated `@@SPILL` keeps `t_0` wire output `<= 20` tokens |
| **FM-06** | Lossy truncation drops root-cause stack trace | Failed debugging / repeated runs | 8 | Full ANSI-stripped log persists in CAS for `@@SLICE` recovery |
| **FM-07** | Path traversal inside `path` or `sha256` slot | Arbitrary local file read | 9 | `SCALAR_SCHEMA` enforces hex-only `sha256` & traversal-free `path` |
| **FM-08** | Rust worker missing in minimal container | Execution failure | 4 | Bit-identical fallback in `verbwire.rust_core.fallback` |

## Related Documentation

- [README.md](../README.md) — Overview, CPDLC heritage, Quickstart, and MCP setup
- [SPECIFICATION.md](SPECIFICATION.md) — Full RFC 2119 / BCP 14 specification (Profiles A–D)
- [COMPETITIVE_RESEARCH.md](COMPETITIVE_RESEARCH.md) — Ecosystem research, competitor profiles, and primary citations
