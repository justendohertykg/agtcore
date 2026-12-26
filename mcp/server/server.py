#!/usr/bin/env python3
"""Local MCP server with echo + add tools (stdio)."""

from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("agtcore-mcp-server")


@mcp.tool()
def echo(message: str) -> str:
    """Echo a message back."""
    return json.dumps({"echo": message})


@mcp.tool()
def add(a: float, b: float) -> str:
    """Add two numbers."""
    return json.dumps({"a": a, "b": b, "sum": a + b})


if __name__ == "__main__":
    mcp.run(transport="stdio")
