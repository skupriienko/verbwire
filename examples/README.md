# Examples

Runnable Python scripts demonstrating `verbwire`:

- [`01_quickstart.py`](01_quickstart.py): Wrap a subprocess into typed `@@PASS` control frames with SHA-256 receipts.
- [`02_real_world_pipeline.py`](02_real_world_pipeline.py): Compress a 64-line ANSI-colored stream into `@@PASS` + `@@SPILL`, retrieve exact lines via `@@SLICE` -> `@@CHUNK`, and verify the CPDLC dialogue.
- [`03_edge_cases_and_benchmark.py`](03_edge_cases_and_benchmark.py): Verify pre-flight `SHELL_C_INJECTION_BLOCKED` rejection and Rust-vs-Python ANSI stripping / FNV-1a parity on 500-line logs.
