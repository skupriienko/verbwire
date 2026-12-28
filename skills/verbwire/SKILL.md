---
name: verbwire
description: Compress verbose CLI stdout and stderr streams into typed uppercase @@TOKEN CPDLC control frames with atomic SHA-256 CAS spill and lossless on-demand @@SLICE line retrieval via the verbwire CLI, Python SDK, or 6-tool Stdio MCP server.
license: Apache-2.0
---

# VerbWire Agent Skill (`verbwire`)

Use `verbwire` to cut agent context-window waste by 85-95% when running tests, linters, type checkers, or build commands without losing a single line of raw tracebacks.

## Prerequisites & Setup

Install Python `3.10+`, then install and verify `verbwire`:

```bash
pip install "git+https://github.com/skupriienko/verbwire.git"
verbwire doctor --json
```

Optional MCP server setup (Claude Desktop, Cursor, Windsurf, Gemini CLI): run `verbwire-mcp` (protocol `2024-11-05`, exposes 6 tools: `verbwire_run`, `verbwire_spill`, `verbwire_slice`, `verbwire_transduce`, `verbwire_lineage`, `verbwire_doctor`).

## When to Use

- Running verbose CLI tools (`pytest`, `mypy`, `ruff`, `cargo`, `git`) whose raw logs would crowd out agent context.
- Spilling large command outputs into a local SHA-256 content-addressed store and slicing only the failing lines on demand.
- Auditing multi-turn agent-to-script dialogues against closed CPDLC reply transitions.
- Enforcing `shell=False` and pre-flight `argv` screening before spawning subprocesses.

## When Not to Use

- Interactive terminal UIs requiring a full PTY (`vim`, `htop`, `less`).
- Binary RPC pipelines where Protobuf or gRPC already carries typed messages.

## Task Routing & Ordered Workflow

### Command Execution & CAS Recovery

| Task | Tool / API | Action |
| :--- | :--- | :--- |
| **Wrap Command** | `verbwire run` / `verbwire_run` | Execute `shell=False` command and emit `@@PASS`/`@@FAIL` + `@@SPILL` |
| **Spill Raw Text** | `verbwire spill` / `verbwire_spill` | Strip ANSI escapes, persist atomically by SHA-256, return `@@SPILL` |
| **Slice Lines** | `verbwire slice` / `verbwire_slice` | Recover exact 1-indexed line window framed as `@@CHUNK` |

### Dialogue Audit & Health

| Task | Tool / API | Action |
| :--- | :--- | :--- |
| **Verify Dialogue** | `verbwire verify` / `verbwire_transduce` | Audit column-zero syntax, scalar types, and reply FSM transitions |
| **Parity Health** | `verbwire doctor` / `verbwire_doctor` | Confirm Pure Safe Rust worker availability and Python fallback parity |

## Critical Rules for AI Agents

1. **Pass Explicit `argv` Arrays**: Never pass `sh -c`, `bash -c`, or raw shell pipes; `screen_argv()` rejects them fail-closed with `@@BLOCK`.

2. **Slice Before Re-Running**: When a command returns `@@SPILL sha256=<12hex>`, inspect the failing window with `verbwire_slice` instead of re-executing the full test suite.

3. **Honor Column-Zero Framing**: Emit control tokens strictly at column 0 (`@@TOKEN key=val`) with zero embedded newlines or control bytes.

4. **Validate SHA-256 Prefixes**: Provide 8-64 lowercase hex characters to `verbwire_slice`; path-traversal characters raise `ValueError`.
