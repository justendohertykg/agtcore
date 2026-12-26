"""AgentCore Gateway Lambda tools: echo + add."""

from __future__ import annotations

import json
from typing import Any


def _text(obj: Any, is_error: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "content": [{"type": "text", "text": json.dumps(obj)}],
    }
    if is_error:
        out["isError"] = True
    return out


def handler(event, context):
    full_name = ""
    client_context = getattr(context, "client_context", None)
    if client_context is not None:
        custom = getattr(client_context, "custom", None) or {}
        if isinstance(custom, dict):
            full_name = custom.get("bedrockAgentCoreToolName") or ""

    tool_name = full_name.split("___")[-1] if full_name else ""
    event = event or {}

    if tool_name == "echo":
        message = event.get("message")
        if not isinstance(message, str) or not message:
            return _text({"error": "message is required"}, is_error=True)
        return _text({"echo": message})

    if tool_name == "add":
        try:
            a = float(event.get("a"))
            b = float(event.get("b"))
        except (TypeError, ValueError):
            return _text({"error": "a and b must be numbers"}, is_error=True)
        return _text({"a": a, "b": b, "sum": a + b})

    return _text({"error": f"unknown tool: {tool_name}"}, is_error=True)
