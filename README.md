# verbwire

[![Version: 0.1.0](https://img.shields.io/badge/version-0.1.0-blue.svg)](CHANGELOG.md)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-0%20(pure%20stdlib)-10b981.svg)](#installation)
[![Rust: #![forbid(unsafe_code)]](https://img.shields.io/badge/rust-%23!%5Bforbid(unsafe_code)%5D-orange.svg)](#technical-architecture--specialist-reference)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Types: Mypy Strict](https://img.shields.io/badge/types-mypy%20strict-blue.svg)](https://mypy-lang.org/)

**`verbwire`** wraps verbose CLI `stdout`/`stderr` streams into 1-2 typed uppercase control frames (`@@PASS`, `@@FAIL`, `@@SPILL`) while persisting ANSI-stripped raw output atomically in a local SHA-256 content-addressed store for lossless on-demand `@@SLICE` retrieval, backed by zero Python dependencies and a Pure Safe Rust (`#![forbid(unsafe_code)]`) worker.

---

## The Problem

Raw CLI `stdout`/`stderr` logs burn thousands of agent context tokens per command, mix untrusted text with status verdicts, and lose auditability when truncated by naive regex or LLM summarizers.

---

## Quickstart

See [Quick Python API](#quick-python-api) and [CLI Usage](#cli-usage) below, plus [Architecture](docs/ARCHITECTURE.md) and [Competitive Research](docs/COMPETITIVE_RESEARCH.md).

---


## Competitive Comparison Matrix

| Capability | `verbwire` | Heavy Framework | Manual Scripts |
| :--- | :--- | :--- | :--- |
| Runtime dependencies | `0` (pure stdlib) | Heavy transitive tree | Ad-hoc |
| Determinism & repeatability | Deterministic / reproducible | Nondeterministic / config-heavy | Fragile |
| Safety & validation | Strict contracts + fallback | Partial | None |
| Native acceleration | Optional `#![forbid(unsafe_code)]` Rust | Rarely | None |
| Documentation standard | Reader-first (`ARCHITECTURE` + `COMPETITIVE_RESEARCH`) | Varies | Minimal |

See [Competitive Research](docs/COMPETITIVE_RESEARCH.md) for primary sources.

## When NOT to Use

- **Interactive full-screen terminal UIs (`vim`, `htop`, curses dashboards)**: `verbwire` captures bounded non-interactive subprocess runs with `stdin=DEVNULL`; use a real PTY multiplexer such as `tmux` or `screen` for interactive sessions.

- **Sub-microsecond binary RPC between compiled services**: use gRPC or Cap'n Proto when binary wire throughput matters more than plain-ASCII terminal legibility and POSIX pipe compatibility.

- **Long-form human narrative documentation or prose reviews**: write plain natural language when humans read essays rather than machine-parsed command outcomes.

---

## Purpose, Key Advantages & Target Use Cases

Standard Unix `stdout` and `stderr` streams serve human teletypes well, yet they fail autonomous coding agents across token cost, injection safety, and deterministic parsing. `verbwire` solves ten concrete engineering problems in one zero-dependency package:

1. **85-95% Agent Context-Window Reduction (`@@SPILL` + `@@SLICE`)**: A 400-line `pytest`, `mypy`, or `cargo` log burns 4,000+ tokens on every iteration. `verbwire` applies separation in time: at command completion (`t_0`), the agent reads 1-2 typed frames (`<= 20` tokens total) stating exact verdict, count, exit code, duration, and SHA-256 pointer. The agent inspects raw lines at `t_1` only when a failure demands them.

2. **100% Lossless Auditability vs Lossy LLM Summarizers**: Heuristic regex truncators and secondary summarizer models silently drop root-cause tracebacks and stack frames. `verbwire` persists the complete ANSI-stripped stream atomically via POSIX `os.replace()` under its SHA-256 digest so every line stays recoverable verbatim on demand via `@@SLICE`.

3. **Plain-ASCII POSIX Pipe Compatibility (`grep`, `awk`, `tail`)**: Binary serialization formats such as Protobuf break shell pipelines and visual terminal debugging. Every `verbwire` frame uses printable ASCII at column zero so operators read, grep, and diff control transcripts directly in any terminal or CI log.

4. **Column-Zero `@@TOKEN` Sentinel Defeating In-Band Log Prompt Injection**: Arbitrary compiler warnings, untrusted test fixtures, or stderr tracebacks often contain words like `PASS`, `OK`, or indented fake tags. `extract_stream_frames()` accepts only column-zero `@@` lines matching `[A-Z][A-Z0-9_]*` and rejects control bytes (`< 0x20`, `0x7f`) fail-closed.

5. **Closed Aviation CPDLC Reply State Machine (`verify_dialogue`)**: Free-form agent transcripts drift into contradictory tool loops (`PASS` followed by `RETRY` without fault, or `BLOCK` ignored). `verbwire` enforces a 26-opcode transition table (`CPDLC_OPCODES`) and emits canonical SHA-256 verification receipts on every dialogue check.

6. **Strict Typed Scalar Slots (`SCALAR_SCHEMA`)**: Every `key=val` slot validates against strict domain types (`exit_code` in `[-128, 255]`, non-negative `duration_ms`, 8-64 hex `sha256`, traversal-free `path`, strict `bool`), eliminating string-vs-integer ambiguity across agent runtimes.

7. **Fail-Closed Subprocess Hardening (`shell=False`, `stdin=DEVNULL`, `screen_argv`)**: Before spawning any child process, `screen_argv()` rejects empty vectors, control characters, `sh -c`/`bash -c`/`cmd /c` shell evaluation wrappers, `eval`/`exec`, and destructive root deletes (`rm -rf /`), returning a typed `@@BLOCK` frame instead of executing.

8. **Pure Safe Rust (`#![forbid(unsafe_code)]`) Acceleration with 1:1 Python Fallback**: The `verbwire-worker` crate performs zero-dependency ANSI CSI stripping, 64-bit FNV-1a fingerprinting, BPE token estimation, frame syntax validation, and 1-indexed line slicing over JSON-over-stdio. When the Rust binary is absent, `verbwire.rust_core.fallback` produces bit-identical results automatically.

9. **Zero Third-Party Runtime Dependencies (`dependencies = []`)**: Air-gapped CI runners, ephemeral sandboxes, and minimal containers install `verbwire` directly on stock Python 3.10+ with zero transitive supply-chain bloat or binary wheel conflicts.

10. **Turnkey Multi-Surface Integration (Python SDK, CLI, 6-Tool Stdio MCP & Agent Skill)**: Teams wrap existing tools (`pytest`, `ruff`, `mypy`, `cargo`, `git`) immediately through Python calls, `verbwire run -- <cmd>`, a JSON-RPC 2.0 `verbwire-mcp` server (`2024-11-05`), and a portable `SKILL.md` agent skill without modifying upstream CLIs.

---

## Stdio & Agent Wire Comparison

See [Architecture](docs/ARCHITECTURE.md) and [Competitive Research](docs/COMPETITIVE_RESEARCH.md).

### Token Compression & Lossless Recovery

| Capability | **VerbWire** | **Raw stdio** | **NDJSON** | **LLM Summary** | **Protobuf** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **85-95% Token Compression** | ✅ | ❌ | ❌ | ✅ | ⚠️ binary |
| **100% Lossless Line Slice** | ✅ `@@SLICE` | ✅ raw | ⚠️ verbose | ❌ lossy | ⚠️ schema |
| **ASCII Pipe Readable** | ✅ `grep` | ✅ | ⚠️ noisy | ✅ | ❌ binary |

### Framing Safety & Dialogue Audit

| Capability | **VerbWire** | **Raw stdio** | **NDJSON** | **LLM Summary** | **Protobuf** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Column-Zero Injection Guard** | ✅ `@@` | ❌ | ⚠️ unframed | ❌ | ✅ |
| **Closed Reply FSM Audit** | ✅ 26 ops | ❌ | ❌ | ❌ | ⚠️ custom |
| **Pre-Flight `shell=False` Guard** | ✅ `@@BLOCK` | ❌ | ❌ | ❌ | ❌ |

### Persistence, Rust Parity & MCP

| Capability | **VerbWire** | **Raw stdio** | **NDJSON** | **LLM Summary** | **Protobuf** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Atomic SHA-256 CAS Store** | ✅ `os.replace` | ❌ | ❌ | ❌ | ❌ |
| **Safe Rust + Stdlib Fallback** | ✅ `0` deps | ⚠️ C | ❌ | ❌ API | ❌ build |
| **Built-In Stdio MCP (`2024-11-05`)** | ✅ 6 tools | ❌ | ⚠️ custom | ⚠️ API | ❌ |

> **Legend:** ✅ Built-in / Native · ⚠️ Partial or external caveat · ❌ Not supported

---

## Technical Architecture & Specialist Reference

See [docs/spec.md](docs/spec.md), [docs/SPECIFICATION.md](docs/SPECIFICATION.md), and [docs/ARCHITECTURE_AND_RATIONALE.md](docs/ARCHITECTURE_AND_RATIONALE.md) for the complete specification and 5-layer rationale.

```text
  Agent / Harness  ──(explicit argv: list[str])──▶  screen_argv() [fail-closed: @@BLOCK]
                                                          │ (shell=False, stdin=DEVNULL)
                                                          ▼
                                                 Subprocess (stdout + stderr)
                                                          │
                                                          ▼
                                       verbwire-worker (Pure Safe Rust / 1:1 Python)
                                       [ANSI strip · FNV-1a · token est · frame check]
                                                          │
                       ┌──────────────────────────────────┴──────────────────────────────────┐
                       ▼ (t_0: <= 20 tokens on wire)                                         ▼ (atomic os.replace)
          @@PASS / @@FAIL + @@SPILL sha256=<12hex>                              VerbWireCasStore (<sha12>.log)
                                                                                             │
                                                                                             ▼ (t_1: on demand)
                                                                              @@SLICE ──▶ @@CHUNK (exact lines)
```

---

## Primitives & Opcodes Summary (What & Why)

Every primitive maps directly to an enforceable safety, compression, or verification invariant.

### Wire Framing & Grammar Primitives

| Primitive | Syntax / Field | Purpose |
| :--- | :--- | :--- |
| **Column-Zero Sentinel** | `@@<OPCODE>` | Anchors control frames at column 0 so stdout text never triggers parsing. |
| **26 CPDLC Opcodes** | `CPDLC_OPCODES` | Closed aviation-style command and verdict tokens blocking ad-hoc strings. |
| **Typed Scalar Slots** | `rc`, `ms`, `sha256`, `ok` | Enforces strict domain bounds (`rc` `[-128, 255]`, `ms >= 0`, hex hash). |
| **Canonical Receipt** | `canonical_sha256()` | Deterministic sorted-key JSON SHA-256 digest on runs and dialogue audits. |

### Storage & Lossless Recovery Primitives

| Primitive | Syntax / Field | Purpose |
| :--- | :--- | :--- |
| **Time-Separated Spill** | `@@SPILL sha256=H` | Replaces verbose logs above `max_inline_lines` with a 1-line hash pointer. |
| **Lossless Line Slice** | `store.slice()` -> `@@CHUNK` | Recovers exact 1-indexed ANSI-stripped lines without re-running commands. |
| **Atomic CAS Storage** | `_atomic_write()` | Writes `<sha12>.log` via temp file, `fsync`, and `os.replace()`. |
| **Tool Summarizer** | `summarize_tool_output()` | Extracts `pytest`, `ruff`, `mypy`, and exit counts into canonical slots. |

### Security & Polyglot Execution Primitives

| Primitive | Syntax / Field | Purpose |
| :--- | :--- | :--- |
| **Pre-Flight Argv Guard** | `screen_argv()` -> `@@BLOCK` | Rejects `sh -c`, `bash -c`, `eval`, control bytes, and `rm -rf /`. |
| **Dialogue FSM Verifier** | `verify_dialogue()` | Audits frame syntax, scalar slots, and legal opcode reply transitions. |
| **Pure Safe Rust Worker** | `verbwire-worker` | Zero-crate `#![forbid(unsafe_code)]` binary for ANSI strip, FNV-1a, and slice. |
| **1:1 Stdlib Fallback** | `rust_core.fallback` | Pure-Python parity module emitting identical results without Rust installed. |

---

## Installation

`verbwire` requires **Python 3.10+** and has **zero runtime dependencies**.

```bash
# Install directly from GitHub
pip install "git+https://github.com/skupriienko/verbwire.git"

# Or clone, install in editable mode, and optionally compile the Pure Safe Rust worker
git clone https://github.com/skupriienko/verbwire.git
cd verbwire
pip install -e .
cargo build --release --manifest-path rust/Cargo.toml
```

---

## Quick Python API

```python
import sys
from verbwire import VerbWireCasStore, decode_frame, encode_frame, run_command, verify_dialogue

# 1. Wrap a subprocess and spill verbose output automatically
store = VerbWireCasStore("/tmp/verbwire-cas")
report = run_command(
    [sys.executable, "-c", "for i in range(1, 65): print(f'step {i}: ok')"],
    cas_store=store,
    max_inline_lines=8,
)
assert report.ok is True
assert report.spilled is True
print(report.wire_text)  # @@PASS ... \n @@SPILL ...

# 2. Retrieve any exact 1-indexed window losslessly from CAS
chunk = store.slice(report.sha256, start=40, end=44)
assert chunk["found"] is True
print(chunk["frame"], "\n" + chunk["content"])

# 3. Encode, decode, and verify a CPDLC dialogue
frame = encode_frame("PASS", {"target": "pytest", "count": 48, "ms": 190})
assert decode_frame(frame)["valid"] is True
audit = verify_dialogue(["@@TEST target=pytest", frame, "@@DONE"])
assert audit["valid"] is True
```

---

## CLI Usage

```bash
# Verify Python runtime, Pure Safe Rust worker, and 1:1 parity
verbwire doctor --json

# Wrap any CLI command into typed @@TOKEN frames with disk CAS spill
verbwire run --cas-dir /tmp/vw-cas --max-inline-lines 10 --json -- pytest -q tests/

# Spill arbitrary text into SHA-256 CAS and recover a bounded line window
verbwire spill --cas-dir /tmp/vw-cas --target build --text "$(printf 'line %s\n' {1..40})" --json
verbwire slice --cas-dir /tmp/vw-cas --sha256 <12hex> --start 15 --end 20 --json

# Decode a single frame or verify a multi-line CPDLC dialogue
verbwire decode "@@PASS count=48 ms=190 target=pytest" --json
verbwire verify --text $'@@TEST target=pytest\n@@PASS target=pytest count=48\n@@DONE' --json

# Start the zero-dependency 6-tool Stdio JSON-RPC 2.0 MCP server
verbwire-mcp
```

---

## Visual Wire & Terminal Walkthroughs

See [Architecture](docs/ARCHITECTURE.md) and [Competitive Research](docs/COMPETITIVE_RESEARCH.md).

### Example 1: Compressing a 64-Line ANSI Test Run (`88.54%` Token Savings + Lossless Slice)

```text
[RAW STDOUT/STDERR: 64 ANSI-colored lines, 758 chars, ~192 tokens]
\x1b[33mstep 1: ok\x1b[0m
\x1b[33mstep 2: ok\x1b[0m
... (62 more lines) ...

[VERBWIRE WIRE OUTPUT AT t_0: 2 lines, 84 chars, 22 tokens (88.54% savings)]
@@PASS ms=65 target=python
@@SPILL chars=758 lines=64 sha256=f2470d138203 target=python

[ON-DEMAND LOSSLESS RECOVERY AT t_1: verbwire slice --sha256 f2470d138203 --start 40 --end 44]
@@CHUNK chars=59 end=44 start=40
step 40: ok
step 41: ok
step 42: ok
step 43: ok
step 44: ok
```

### Example 2: Pre-Flight Shell-Injection Block & Dialogue Verification

```text
[UNSAFE COMMAND ATTEMPT: verbwire run -- bash -c "echo injected"]
@@BLOCK reason=SHELL_C_INJECTION_BLOCKED target=argv
  exit_code: 126  |  blocked: true  |  shell executed: false

[VERIFIED CPDLC DIALOGUE RECEIPT]
  L1: @@TEST target=suite
  L2: @@PASS ms=65 target=python
  L3: @@SLICE sha256=f2470d138203 start=40 end=44
  L4: @@CHUNK chars=59 end=44 start=40
  verdict: valid=true  |  errors=[]  |  receipt_sha256=canonical
```

---

## MCP Client Configuration

`verbwire` ships a pure-stdlib Stdio JSON-RPC 2.0 MCP server (`verbwire-mcp`, protocol `2024-11-05`) exposing 6 tools: `verbwire_run`, `verbwire_spill`, `verbwire_slice`, `verbwire_transduce`, `verbwire_lineage`, and `verbwire_doctor`.

Add the server to Claude Desktop, Cursor, Windsurf, Kilo Code, or Gemini CLI:

```json
{
  "mcpServers": {
    "verbwire": {
      "command": "verbwire-mcp",
      "args": []
    }
  }
}
```

---

## Using with AI Coding Agents (Agent Skill)

This repository includes an Agent Skills specification-compliant skill at [`skills/verbwire/SKILL.md`](skills/verbwire/SKILL.md) (mirrored at [`SKILL.md`](SKILL.md)).

```bash
# 1. Install via npx skills CLI
npx skills add skupriienko/verbwire

# 2. Or copy directly into your agent skill directory
git clone https://github.com/skupriienko/verbwire.git /tmp/verbwire-repo
cp -r /tmp/verbwire-repo/skills/verbwire ~/.agents/skills/verbwire
```

---

## Aviation CPDLC & Information-Theoretic Heritage

`verbwire` adapts two proven engineering disciplines to agentic Unix streams.

### Aviation CPDLC Signaling

| Source Concept | Origin | Engineering Meaning | VerbWire API |
| :--- | :--- | :--- | :--- |
| **CPDLC Uplink / Downlink** | ICAO Doc 4444 | Closed uppercase command tokens replacing ambiguous voice radio | `CPDLC_OPCODES` (`EXEC`, `PASS`, `VETO`) |
| **WILCO / UNABLE Closure** | ICAO Doc 4444 | Strict finite-state reply pairs blocking illegal transitions | `verify_dialogue()` |

### Telecom Framing & Content-Addressed Storage

| Source Concept | Origin | Engineering Meaning | VerbWire API |
| :--- | :--- | :--- | :--- |
| **Control vs Payload Plane** | Shannon / Telecom | Decouple low-entropy status signals from large diagnostic logs | `@@PASS` + `@@SPILL` |
| **Content-Addressed Blobs** | Git / CAS Storage | Identify raw payloads strictly by cryptographic hash | `VerbWireCasStore` (`os.replace`) |
| **In-Band Framing Guards** | POSIX / Serial | Reserve column-zero sentinel and forbid control bytes | `SENTINEL = "@@"` + `CONTROL_CHAR_RE` |

---

## Conformance Profiles & Interoperability Vectors

`verbwire` defines four incremental conformance profiles in [docs/SPECIFICATION.md](docs/SPECIFICATION.md):

- **Profile A (Frame Codec)**: Column-zero `@@TOKEN` syntax validation, control-byte rejection, 8-type scalar validation, and `extract_stream_frames()`.

- **Profile B (CAS Spill & Slice)**: Profile A plus ANSI CSI stripping, deterministic SHA-256 content addressing, atomic POSIX `os.replace()` persistence, and lossless 1-indexed `@@CHUNK` slicing.

- **Profile C (Fail-Closed Subprocess Runner)**: Profile B plus `screen_argv()` injection guards, `shell=False`/`stdin=DEVNULL` execution, tool-specific verdict summarizers, and dialogue FSM verification.

- **Profile D (Polyglot Worker & Tooling)**: Profile C plus `#![forbid(unsafe_code)]` Rust worker parity (`verbwire-worker`), all 6 CLI commands, and the 6-tool Stdio JSON-RPC 2.0 MCP server (`2024-11-05`).

The test suite continuously verifies all four profiles across a 5-tier pyramid (`unit`, `integration`, `property` via Hypothesis, 300-seed `fuzz`, `mutation` killers) plus `tests/test_zero_leakage_and_examples.py`.

---

## Documentation & Examples

- **Formal Specification**: [docs/spec.md](docs/spec.md) (concise) and [docs/SPECIFICATION.md](docs/SPECIFICATION.md) (BCP 14 / RFC 2119 specification covering Conformance Profiles A-D, formal EBNF grammar, 26-opcode FSM, CAS atomicity, CLI & MCP schemas, and normative vectors).

- **Architecture & 5-Layer Rationale**: [docs/ARCHITECTURE_AND_RATIONALE.md](docs/ARCHITECTURE_AND_RATIONALE.md).

- **Cookbook & Recipes**: [docs/EXAMPLES.md](docs/EXAMPLES.md) and [examples/README.md](examples/README.md).

- **Runnable Scripts**: [examples/01_quickstart.py](examples/01_quickstart.py), [examples/02_real_world_pipeline.py](examples/02_real_world_pipeline.py), [examples/03_edge_cases_and_benchmark.py](examples/03_edge_cases_and_benchmark.py).

---

## Maintainer

Serhii Kupriienko (@skupriienko) | https://github.com/skupriienko | https://skupriienko.github.io/

## License

Licensed under the Apache License, Version 2.0 ([LICENSE](LICENSE) and [NOTICE](NOTICE)). Copyright 2026 [Serhii Kupriienko](https://github.com/skupriienko).
