# Changelog

All notable changes to `verbwire` follow Keep a Changelog and Semantic Versioning.

## [0.1.0] - 2026-12-28

### Added

- Initial public open-source release of `verbwire` (`Apache-2.0`).
- CPDLC-inspired typed uppercase wire codec (`@@TOKEN key=val`) with column-zero sentinel, 8-type scalar validation, and reply FSM verification (`verbwire.frames`).
- Atomic POSIX `os.replace()` SHA-256 content-addressed `SPILL`/`SLICE` store (`verbwire.cas`).
- Fail-closed `shell=False` / `stdin=DEVNULL` subprocess wrapper with pre-flight `argv` screening and tool summarizers (`verbwire.runner`).
- `#![forbid(unsafe_code)]` Pure Safe Rust JSON-over-stdio worker (`rust/`, `verbwire-worker`) with 1:1 Python fallback parity.
- CLI (`verbwire`), 6-tool Stdio MCP server (`verbwire-mcp`), Agent Skill (`SKILL.md`), `quipu`-grade RFC specification, runnable examples, and 5-tier + zero-leakage test pyramid.
