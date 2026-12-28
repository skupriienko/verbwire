# Architecture and Design Rationale (`verbwire`)

## Layer 1: The Physical Contradiction

Unix `stdout` and `stderr` streams serve human operators reading scrolling terminals. When coding agents invoke `pytest`, `mypy`, or `cargo`, those streams dump thousands of lines of ANSI color codes and boilerplate into the LLM context window, burning 85-95% of available token budget on passing noise.

Switching to binary RPC (Protobuf or FlatBuffers) cuts byte size, yet breaks POSIX shell composition (`grep`, `awk`, `tail`) and terminal legibility. Switching to LLM log summarizers preserves readability, yet drops exact traceback lines and introduces hallucinated counts.

The engineering contradiction requires one stream protocol that stays ultra-compact (`<= 20` tokens per command), strictly typed, plain-ASCII readable, and 100% lossless at the same time.

## Layer 2: Separation in Time & Alternatives Considered

`verbwire` resolves this contradiction by separating signal delivery (`t_0`) from payload retrieval (`t_1`):

- **At `t_0` (command completion)**: emit 1-2 column-zero `@@TOKEN key=val` frames summarizing the verdict and attaching a SHA-256 content pointer (`@@SPILL`).
- **At `t_1` (diagnostic drill-down)**: fetch any 1-indexed line range verbatim from the local CAS (`@@SLICE` -> `@@CHUNK`) without re-running the tool.

| Alternative | Why Rejected |
| :--- | :--- |
| Head/tail fixed truncation | Silently drops middle failure frames and line numbers. |
| Secondary LLM log summarization | Adds API latency, cost, and nondeterministic count hallucinations. |
| Binary gRPC/Protobuf wrapping | Breaks plain terminal debugging and standard Unix text utilities. |

## Layer 3: Pure-Stdlib Python + `#![forbid(unsafe_code)]` Rust Architecture

1. **Pure-Stdlib Python Control Layer (`src/verbwire/`)**: Zero third-party runtime dependencies (`dependencies = []`). Owns `frames.py` (CPDLC wire codec + FSM), `cas.py` (atomic `os.replace()` SHA-256 store), `runner.py` (`shell=False` subprocess execution), `cli.py`, and `mcp_server.py`.
2. **Pure Safe Rust Worker (`rust/`, `#![forbid(unsafe_code)]`)**: Zero external crates. Compiles into `verbwire-worker`, handling ANSI CSI stripping, 64-bit FNV-1a fingerprinting, token estimation, frame syntax validation, and line slicing over JSON-over-stdio.
3. **1:1 Pure-Python Fallback (`src/verbwire/rust_core/fallback.py`)**: Activates automatically when the host lacks a compiled `verbwire-worker` binary, guaranteeing identical hashes, token estimates, and slices.

## Layer 4: Security Boundaries & Failure Modes

- **Command Injection (CWE-78)**: `run_command()` forbids `shell=True`, pins `stdin=subprocess.DEVNULL`, enforces explicit timeouts, and runs `screen_argv()` fail-closed to emit `@@BLOCK` on `sh -c`/`bash -c`/`eval`/`rm -rf /` or control bytes.
- **Path Traversal (CWE-22)**: `VerbWireCasStore._resolve()` validates `sha256_prefix` strictly against `^[0-9a-f]{8,64}$` before constructing any disk path.
- **In-Band Prompt Injection**: Only column-zero `@@` lines parse as frames; the parser ignores indented or mid-line `@@` text inside test logs cleanly.

## Layer 5: Verification & Parity Evidence

Every release validates five test tiers (`unit`, `integration`, Hypothesis `property`, 300-seed `fuzz`, `mutation` killers), Cargo unit tests, `ruff`, `mypy --strict`, runnable `examples/`, and `tests/test_zero_leakage_and_examples.py`.
