"""Minimal MCP server (JSON-RPC over stdio, stdlib only) exposing APOLLO's tools.

Run:  PYTHONPATH=src python -m apollo.mcp_server
Register in an MCP client as command `python -m apollo.mcp_server` with PYTHONPATH=<repo>/src.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .retrieval import BM25Index
from .tools import ToolError, ToolRegistry

ROOT = Path(__file__).resolve().parents[2]
_JT = {str: "string", int: "integer"}


def tool_list(reg):
    out = []
    for name, schema in reg.SCHEMAS.items():
        if name in ("search_research", "open_document") and not reg._docs_list():
            continue  # paper search is an optional extension
        out.append({"name": name, "description": f"APOLLO tool: {name}",
                    "inputSchema": {"type": "object",
                                    "properties": {k: {"type": _JT[t]} for k, (t, _) in schema.items()},
                                    "required": [k for k, (_, r) in schema.items() if r]}})
    return out


def handle(reg, msg):
    m, mid = msg.get("method"), msg.get("id")
    if m == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
            "serverInfo": {"name": "apollo-unc", "version": "0.1.0"}}}
    if m == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": tool_list(reg)}}
    if m == "tools/call":
        p = msg.get("params", {})
        try:
            res = reg.call(p.get("name"), p.get("arguments", {}))
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(res)}]}}
        except ToolError as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {"isError": True, "content": [{"type": "text", "text": str(e)}]}}
    if mid is None:
        return None  # notification
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {m}"}}


def main():
    reg = ToolRegistry(BM25Index([]))
    for line in sys.stdin:
        if not line.strip():
            continue
        out = handle(reg, json.loads(line))
        if out is not None:
            sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()


if __name__ == "__main__":
    main()
