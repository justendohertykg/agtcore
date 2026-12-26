#!/usr/bin/env python3
"""
MCP host for local server or AgentCore Gateway.

  python host.py --mode local
  python host.py --mode gateway --url "$GATEWAY_URL"

Gateway mode assumes the PoC stack's with_no_auth() authorizer (unsigned HTTPS).
If you enable IAM/JWT/Cognito on the Gateway, reintroduce signing/tokens here.

Gateway mode needs only the stdlib. Local mode needs the `mcp` package (Python >= 3.10).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any


def _find_prefixed(tools: list[Any], short: str) -> str:
    suffix = f"___{short}"
    for t in tools:
        name = t.get("name") if isinstance(t, dict) else getattr(t, "name", "")
        if name == short or str(name).endswith(suffix):
            return str(name)
    return short


def _post(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    # POC: Gateway has no inbound auth — plain POST. Do not ship this as-is.
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


async def _run_stdio(args: argparse.Namespace) -> None:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = Path(__file__).resolve().parents[1] / "server" / "server.py"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server)],
        env={**os.environ, "MCP_TRANSPORT": "stdio"},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:")
            for t in tools.tools:
                print(f"  - {t.name}: {t.description}")

            name = args.tool
            if args.tool == "add":
                arguments: dict[str, Any] = {"a": args.a, "b": args.b}
            else:
                arguments = {"message": args.message}

            print(f"calling {name} with {json.dumps(arguments)}")
            result = await session.call_tool(name, arguments=arguments)
            print("result:")
            print(json.dumps(result.model_dump(mode="json"), indent=2, default=str))


async def _run_gateway(args: argparse.Namespace) -> None:
    url = args.url or os.environ.get("GATEWAY_URL")
    if not url:
        raise SystemExit("gateway mode requires --url or GATEWAY_URL")

    listed = _post(
        url,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    if "error" in listed:
        raise RuntimeError(listed["error"])

    tools = listed.get("result", {}).get("tools", [])
    print("connected to AgentCore Gateway (no inbound auth — PoC only)")
    print("tools:")
    for t in tools:
        print(f"  - {t.get('name')}: {t.get('description', '')}")

    name = _find_prefixed(tools, args.tool)
    if args.tool == "add":
        arguments = {"a": args.a, "b": args.b}
    else:
        arguments = {"message": args.message}

    print(f"calling {name} with {json.dumps(arguments)}")
    result = _post(
        url,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    print("result:")
    print(json.dumps(result, indent=2))


async def main_async(args: argparse.Namespace) -> None:
    if args.mode == "local":
        await _run_stdio(args)
    elif args.mode == "gateway":
        await _run_gateway(args)
    elif args.mode == "http":
        raise SystemExit("http mode: start mcp/server with MCP_TRANSPORT=http, then use an MCP HTTP client")
    else:
        raise SystemExit(f"unknown mode {args.mode}")


def main() -> None:
    p = argparse.ArgumentParser(description="agtcore MCP host")
    p.add_argument("--mode", choices=["local", "http", "gateway"], default="local")
    p.add_argument("--url", default="")
    p.add_argument("--tool", default="echo")
    p.add_argument("--message", default="hello from agtcore mcp host")
    p.add_argument("--a", type=float, default=2)
    p.add_argument("--b", type=float, default=3)
    args = p.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
