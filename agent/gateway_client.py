"""Minimal MCP JSON-RPC client for AgentCore Gateway (tools/list + tools/call).

This PoC Gateway uses authorizerType=NONE, so requests are plain HTTPS POSTs
with no SigV4. If you switch the stack back to IAM / JWT / Cognito auth, you
MUST sign or attach tokens here again — unsigned calls will be rejected.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any
from urllib.parse import urlparse


def _post(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    # POC: no SigV4 / no Bearer token. Tighten with the Gateway authorizer.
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


def list_tools(gateway_url: str) -> list[dict[str, Any]]:
    result = _post(
        gateway_url,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    if "error" in result:
        raise RuntimeError(result["error"])
    return result.get("result", {}).get("tools", [])


def call_tool(gateway_url: str, name: str, arguments: dict[str, Any]) -> Any:
    result = _post(
        gateway_url,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    if "error" in result:
        raise RuntimeError(result["error"])
    return result.get("result")


def resolve_tool_name(tools: list[dict[str, Any]], short: str) -> str:
    suffix = f"___{short}"
    for t in tools:
        name = t.get("name", "")
        if name == short or name.endswith(suffix):
            return name
    return short


def gateway_url_ok(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)
