# VerbWire Concise Specification (`verbwire` v0.1.0)

1. **Column-Zero Framing**: Every valid control frame starts at column 0 with `@@`, followed by an uppercase ASCII opcode matching `[A-Z][A-Z0-9_]*` and sorted typed `key=val` slots. Control bytes (`< 0x20`, `0x7f`) fail closed.
2. **Closed 26-Opcode CPDLC Vocabulary**: `EXEC`, `TEST`, `LINT`, `BUILD`, `SLICE`, `SPILL`, `PASS`, `FAIL`, `ERR`, `TIMEOUT`, `BLOCK`, `CHUNK`, `MISSING`, `IO_ERR`, `OK`, `DONE`, `ACK`, `WARN`, `RECEIPT`, `RETRY`, `HALT`, `WAIT_HUMAN`, `APPROVE`, `VETO`, `ROLLBACK`, and `MORE`.
3. **Separation in Time (`SPILL` / `SLICE`)**: Streams exceeding `max_inline_lines` undergo ANSI CSI stripping, SHA-256 hashing, atomic `os.replace()` persistence to `<sha12>.log`, and wire replacement with `@@SPILL`. Any 1-indexed line range is recoverable verbatim via `@@SLICE` -> `@@CHUNK`.
4. **Fail-Closed Execution**: `run_command()` executes explicit `list[str]` arrays with `shell=False`, `stdin=DEVNULL`, explicit timeouts, and `screen_argv()` rejection of `sh -c`/`bash -c`/`eval`/`rm -rf /`.
5. **Rust/Python Parity**: `verbwire-worker` (`#![forbid(unsafe_code)]`) and `verbwire.rust_core.fallback` produce identical results for ANSI stripping, FNV-1a hashing, token estimation, frame syntax validation, and line slicing.

See [SPECIFICATION.md](SPECIFICATION.md) for the full BCP 14 / RFC 2119 specification.
