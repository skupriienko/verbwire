# VerbWire Examples Cookbook

Practical Python, CLI, and Stdio MCP recipes demonstrating every feature of `verbwire`.

Runnable scripts referenced below live in [`examples/`](../examples/):
- [`examples/01_quickstart.py`](../examples/01_quickstart.py)
- [`examples/02_real_world_pipeline.py`](../examples/02_real_world_pipeline.py)
- [`examples/03_edge_cases_and_benchmark.py`](../examples/03_edge_cases_and_benchmark.py)

---

## 1. Wrapping a Verbose Test Suite with Automatic CAS Spill

```python
import sys
from verbwire import VerbWireCasStore, run_command

store = VerbWireCasStore("/tmp/verbwire-cas")
report = run_command(
    [sys.executable, "-m", "pytest", "-q", "tests/"],
    cas_store=store,
    max_inline_lines=10,
)
print(report.wire_text)
if not report.ok and report.spilled:
    window = store.slice(report.sha256, start=1, end=30)
    print(window["frame"])
    print(window["content"])
```

## 2. Extracting Only Column-Zero Frames from Noisy Logs

```python
from verbwire import extract_stream_frames

mixed_stdout = """\
compiling crate...
  indented @@FAIL reason=fake_in_log
@@PASS count=48 ms=120 target=pytest
trailing status line
"""
parsed = extract_stream_frames(mixed_stdout)
assert parsed["frame_count"] == 1
assert parsed["ignored_lines"] == 3
assert parsed["frames"][0]["token"] == "PASS"
```

## 3. Verifying Multi-Turn CPDLC Agent Dialogues

```python
from verbwire import verify_dialogue

transcript = [
    "@@TEST target=tests/",
    "@@FAIL count=1 ms=240 rc=1 target=tests/",
    "@@SLICE end=55 sha256=9f86d081884c start=35",
    "@@CHUNK chars=420 end=55 start=35",
    "@@DONE",
]
audit = verify_dialogue(transcript)
assert audit["valid"] is True
assert len(audit["receipt_sha256"]) == 64
```

## 4. Pre-Flight Shell-Injection Blocking

```python
from verbwire import run_command

blocked = run_command(["bash", "-c", "echo unsafe"])
assert blocked.blocked is True
assert blocked.exit_code == 126
assert blocked.wire_text == "@@BLOCK reason=SHELL_C_INJECTION_BLOCKED target=argv"
```

## 5. CLI Pipeline Recipes

```bash
# Wrap a command and capture JSON telemetry
verbwire run --cas-dir /tmp/vw --max-inline-lines 8 --json -- python3 --version

# Verify Rust worker parity
verbwire doctor --json
```

## 6. Stdio MCP JSON-RPC 2.0 Call

```python
from verbwire.mcp_server import handle_jsonrpc

resp = handle_jsonrpc(
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "verbwire_spill",
            "arguments": {"text": "line 1\nline 2\nline 3", "target": "build"},
        },
    }
)
assert resp["result"]["isError"] is False
print(resp["result"]["structuredContent"]["wire_text"])
```
