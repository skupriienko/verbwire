"""Integration tests for verbwire CLI and 6-tool Stdio JSON-RPC 2.0 MCP server."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from verbwire.cli import main as cli_main
from verbwire.mcp_server import MCP_TOOLS, call_tool, handle_jsonrpc


def test_cli_run_spill_slice_and_doctor(tmp_path: Path, capsys: Any) -> None:
    rc_doc = cli_main(["doctor", "--json"])
    assert rc_doc == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True
    assert doc["parity_ok"] is True

    rc_sp = cli_main(
        [
            "spill",
            "--cas-dir",
            str(tmp_path),
            "--target",
            "tests/",
            "--text",
            "alpha\nbeta\ngamma",
            "--json",
        ]
    )
    assert rc_sp == 0
    sp = json.loads(capsys.readouterr().out)

    rc_sl = cli_main(
        [
            "slice",
            "--cas-dir",
            str(tmp_path),
            "--sha256",
            sp["short_sha256"],
            "--start",
            "2",
            "--end",
            "3",
            "--json",
        ]
    )
    assert rc_sl == 0
    sl = json.loads(capsys.readouterr().out)
    assert sl["content"] == "beta\ngamma"

    rc_run = cli_main(["run", "--json", "--", sys.executable, "--version"])
    assert rc_run == 0
    run_out = json.loads(capsys.readouterr().out)
    assert run_out["ok"] is True


def test_mcp_jsonrpc_and_all_six_tools(tmp_path: Path) -> None:
    assert len(MCP_TOOLS) == 6
    init_resp = handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == "verbwire-mcp"

    list_resp = handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {t["name"] for t in list_resp["result"]["tools"]}
    assert names == {t["name"] for t in MCP_TOOLS}

    sp = call_tool("verbwire_spill", {"text": "x1\nx2\nx3", "cas_dir": str(tmp_path)})
    sl = call_tool(
        "verbwire_slice",
        {"sha256": sp["short_sha256"], "start": 2, "end": 2, "cas_dir": str(tmp_path)},
    )
    assert sl["content"] == "x2"
    assert call_tool("verbwire_lineage", {})["provenance"]["verbwire"]["name"] == "verbwire"
    assert call_tool("verbwire_doctor", {})["parity_ok"] is True
