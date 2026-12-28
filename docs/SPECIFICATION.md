# VerbWire Protocol and Verification Specification (`v0.1.0`)

- **Document Status**: Normative Protocol Specification
- **Protocol Version**: `verbwire/0.1`
- **Character Encoding**: Printable ASCII wire frames; UTF-8 CAS log storage
- **Sentinel**: Column-zero `@@`

---

## Table of Contents

1. [Abstract, Normative Language & Conformance Profiles](#1-abstract-normative-language--conformance-profiles)
2. [Formal EBNF Wire Grammar & Scalar Types](#2-formal-ebnf-wire-grammar--scalar-types)
3. [26-Opcode CPDLC Transition Matrix](#3-26-opcode-cpdlc-transition-matrix)
4. [Content-Addressed CAS Persistence & Lossless Slicing](#4-content-addressed-cas-persistence--lossless-slicing)
5. [Fail-Closed Subprocess Execution & Screening Rules](#5-fail-closed-subprocess-execution--screening-rules)
6. [CLI, Stdio JSON-RPC 2.0 MCP Server & Rust Worker Contract](#6-cli-stdio-json-rpc-20-mcp-server--rust-worker-contract)
7. [Appendix A: Normative Positive & Negative Test Vectors](#7-appendix-a-normative-positive--negative-test-vectors)

---

## 1. Abstract, Normative Language & Conformance Profiles

This document defines the wire framing grammar, scalar type validation rules, 26-opcode reply transition graph, SHA-256 content-addressed storage contract, pre-flight subprocess screening rules, and Rust-to-Python parity requirements for **`verbwire`**.

The key words "**MUST**", "**MUST NOT**", "**REQUIRED**", "**SHALL**", "**SHALL NOT**", "**SHOULD**", "**SHOULD NOT**", "**RECOMMENDED**", "**MAY**", and "**OPTIONAL**" in this specification follow BCP 14 (RFC 2119 and RFC 8174).

### 1.1 Conformance Profiles

- **Profile A (Core Wire Codec)**: Column-zero `@@TOKEN` syntax validation, control-byte rejection, 8-type scalar validation, `encode_frame()`, `decode_frame()`, and `extract_stream_frames()`.
- **Profile B (Atomic CAS Spill & Slice)**: Profile A plus ANSI CSI stripping, SHA-256 digest addressing, atomic POSIX `os.replace()` file writes, and 1-indexed `@@CHUNK` slicing.
- **Profile C (Fail-Closed Runner & FSM Verifier)**: Profile B plus `screen_argv()`, `shell=False` / `stdin=DEVNULL` subprocess execution, tool summarizers, and `verify_dialogue()`.
- **Profile D (Polyglot Rust Worker & Tooling)**: Profile C plus `#![forbid(unsafe_code)]` `verbwire-worker` JSON-over-stdio parity, all 6 CLI subcommands, and the 6-tool Stdio MCP server (`2024-11-05`).

---

## 2. Formal EBNF Wire Grammar & Scalar Types

```ebnf
frame       = "@@" opcode *( " " slot ) ;
opcode      = UPPER *( UPPER / DIGIT / "_" ) ;
slot        = key "=" value ;
key         = LOWER *( LOWER / DIGIT / "_" ) ;
value       = 1*( ALPHA / DIGIT / "_" / "." / "/" / ":" / "@" / "+" / "-" ) ;
```

Implementations **MUST** reject any byte `< 0x20` or `== 0x7f` anywhere inside `frame`. Encoders **MUST** sort `slot` keys lexicographically for canonical SHA-256 receipts.

### 2.1 Scalar Type Schema (`SCALAR_SCHEMA`)

| Slot Key | Type | Normative Constraint |
| :--- | :--- | :--- |
| `target` | `path` | Non-empty, MUST NOT contain `..` |
| `rc` | `exit_code` | Base-10 integer in `[-128, 255]` |
| `ms` | `duration_ms` | Base-10 integer `>= 0` |
| `count`, `lines`, `chars`, `start`, `end` | `int` | Base-10 integer |
| `sha256` | `hex_hash` | Matches `^[0-9a-f]{8,64}$` |
| `ok` | `bool` | Exact lowercase `true` or `false` |
| `reason`, `mode` | `str` | Non-empty safe ASCII token |

---

## 3. 26-Opcode CPDLC Transition Matrix

`verify_dialogue()` checks consecutive frames `(prev, next)` against `CPDLC_OPCODES`. Key transition edges:

- `EXEC` -> `PASS`, `FAIL`, `ERR`, `TIMEOUT`, `BLOCK`, `SPILL`
- `TEST` -> `PASS`, `FAIL`, `ERR`, `TIMEOUT`, `SPILL`
- `SPILL` -> `SLICE`, `ACK`, `OK`, `DONE`
- `SLICE` -> `CHUNK`, `MISSING`, `ERR`
- `BLOCK` -> `HALT`, `WAIT_HUMAN`, `DONE`
- `WAIT_HUMAN` -> `APPROVE`, `VETO`, `DONE`

Any transition outside `CPDLC_OPCODES[prev]` appends `INVALID_TRANSITION:<prev>-><next>` and sets `valid = false`.

---

## 4. Content-Addressed CAS Persistence & Lossless Slicing

1. `VerbWireCasStore.spill()` **MUST** strip ANSI CSI sequences (`ESC [ ... <0x40..0x7e>`) prior to SHA-256 computation.
2. Disk persistence **MUST** write `<sha12>.log` and `<sha12>.meta.json` via temporary file creation in the destination directory, `flush()`, `os.fsync()`, and atomic `os.replace()`.
3. `VerbWireCasStore.slice(sha256_prefix, start, end)` **MUST** validate `sha256_prefix` against `^[0-9a-f]{8,64}$` before touching the filesystem, raising `ValueError` on traversal strings (`../`).
4. Missing blobs **MUST** return `found = false` and `frame = "@@MISSING target=<prefix>"`.

---

## 5. Fail-Closed Subprocess Execution & Screening Rules

`screen_argv(argv)` **MUST** reject:

- Empty `argv` or empty `argv[0]` (`EMPTY_ARGV`, `EMPTY_EXECUTABLE`).
- Any argument containing bytes `< 0x20` or `0x7f` (`CONTROL_BYTE_IN_ARGV`).
- `eval` or `exec` executables (`FORBIDDEN_EVAL_EXECUTABLE`).
- Shell wrappers (`sh`, `bash`, `zsh`, `dash`, `fish`, `cmd`, `powershell`, `pwsh`) combined with `-c`, `-lc`, `/c`, or `-Command` (`SHELL_C_INJECTION_BLOCKED`).
- Destructive root removal `rm -rf /` or `rm -fr /` (`DESTRUCTIVE_RM_ROOT_BLOCKED`).

`run_command()` **MUST** invoke `subprocess.run(..., shell=False, stdin=subprocess.DEVNULL, timeout=...)`.

---

## 6. CLI, Stdio JSON-RPC 2.0 MCP Server & Rust Worker Contract

- **CLI (`verbwire`)**: `run`, `spill`, `slice`, `decode`, `verify`, `doctor`.
- **MCP (`verbwire-mcp`, protocol `2024-11-05`)**: `verbwire_run`, `verbwire_spill`, `verbwire_slice`, `verbwire_transduce`, `verbwire_lineage`, `verbwire_doctor` (`MAX_MCP_CHARS = 8000`).
- **Rust Worker (`verbwire-worker`, `#![forbid(unsafe_code)]`)**: Accepts one JSON object per line on `stdin` (`op` in `ping`, `strip_ansi_and_index`, `validate_frame`, `slice_lines`) and writes one JSON response per line on `stdout`.

---

## 7. Appendix A: Normative Positive & Negative Test Vectors

| ID | Input | Expected Verdict |
| :--- | :--- | :--- |
| `V-POS-01` | `@@PASS count=12 ms=45 target=tests/` | `valid=true`, `token="PASS"`, `params["count"]=12` |
| `V-POS-02` | `@@TEST target=suite\n@@PASS target=suite\n@@DONE` | `valid=true`, `errors=[]` |
| `V-NEG-01` | `PASS target=tests/` | `valid=false`, `error="MISSING_SENTINEL"` |
| `V-NEG-02` | `@@PASS target=tests/\n` | `valid=false`, `error="CONTROL_BYTE_FORBIDDEN"` |
| `V-NEG-03` | `@@pass target=tests/` | `valid=false`, `error="INVALID_TOKEN_SYNTAX"` |
| `V-NEG-04` | `screen_argv(["bash", "-c", "id"])` | `(False, "SHELL_C_INJECTION_BLOCKED")` |
| `V-NEG-05` | `store.slice("../etc/passwd")` | Raises `ValueError` |
