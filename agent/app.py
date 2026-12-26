"""
AgentCore Runtime entrypoint with three modes (env AGTCORE_MODE or payload.mode):

  echo     — return the prompt unchanged (no LLM, no Gateway)
  gateway  — call AgentCore Gateway MCP tools directly (no LLM)
  llm      — AWS Strands Agent + BedrockModel; optional Gateway MCP tools

Strands/MCP are imported lazily inside llm mode so process startup (/ping) stays
healthy during AgentCore Runtime CREATE and local docker/agentcore dev.

Payload examples:
  {"prompt":"hello"}
  {"mode":"gateway","tool":"add","a":2,"b":3}
  {"mode":"llm","prompt":"say hi in one sentence"}
  {"mode":"llm","prompt":"Add 2 and 3 using the tools.","use_gateway":true}
"""

from __future__ import annotations

import json
import os
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from gateway_client import (
    call_tool,
    gateway_url_ok,
    list_tools,
    resolve_tool_name,
)

app = BedrockAgentCoreApp()


def _mode(payload: dict[str, Any]) -> str:
    raw = payload.get("mode") or os.environ.get("AGTCORE_MODE") or "echo"
    return str(raw).strip().lower()


def _prompt(payload: dict[str, Any]) -> str:
    for key in ("prompt", "input", "message"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _model_id() -> str:
    return os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")


def _result_text(result: Any) -> str:
    """Normalize a Strands AgentResult (or similar) to plain text."""
    msg = getattr(result, "message", result)
    if isinstance(msg, str):
        return msg
    if isinstance(msg, dict):
        content = msg.get("content", [])
        if isinstance(content, str):
            return content
        parts: list[str] = []
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and "text" in block:
                    parts.append(str(block["text"]))
                elif isinstance(block, str):
                    parts.append(block)
        if parts:
            return "\n".join(parts)
    return str(msg)


def _handle_echo(payload: dict[str, Any]) -> dict[str, Any]:
    text = _prompt(payload) or json.dumps(payload)
    return {"mode": "echo", "response": f"echo: {text}"}


def _handle_gateway(payload: dict[str, Any]) -> dict[str, Any]:
    """Direct Gateway MCP calls (no Strands / no LLM) for tool smoke tests."""
    url = os.environ.get("GATEWAY_URL", "")
    if not gateway_url_ok(url):
        raise RuntimeError("GATEWAY_URL is not set or invalid")

    tools = list_tools(url)
    tool = str(payload.get("tool") or "echo")
    name = resolve_tool_name(tools, tool)

    if tool.endswith("add") or tool == "add" or name.endswith("___add"):
        args = {"a": float(payload.get("a", 0)), "b": float(payload.get("b", 0))}
    else:
        args = {"message": _prompt(payload) or "hello from runtime gateway mode"}

    result = call_tool(url, name, args)
    return {
        "mode": "gateway",
        "tool": name,
        "arguments": args,
        "result": result,
        "available_tools": [t.get("name") for t in tools],
    }


def _handle_llm(payload: dict[str, Any]) -> dict[str, Any]:
    """Strands Agent over Bedrock; optionally bind AgentCore Gateway as MCP tools."""
    # Lazy imports: keep CREATE /ping and echo/gateway modes free of Strands load cost/failures.
    from mcp.client.streamable_http import streamablehttp_client
    from strands import Agent
    from strands.models import BedrockModel
    from strands.tools.mcp import MCPClient

    prompt = _prompt(payload)
    if not prompt:
        raise ValueError('llm mode requires "prompt" (or input/message)')

    model_id = _model_id()
    model = BedrockModel(model_id=model_id)
    use_gateway = bool(payload.get("use_gateway", True))
    url = os.environ.get("GATEWAY_URL", "")

    system = (
        "You are a concise PoC assistant running on Amazon Bedrock AgentCore. "
        "When tools are available, use them for echo/add style requests."
    )

    if use_gateway and gateway_url_ok(url):
        # PoC Gateway uses with_no_auth() — no Bearer / SigV4 headers.
        mcp_client = MCPClient(lambda: streamablehttp_client(url))
        with mcp_client:
            agent = Agent(
                model=model,
                system_prompt=system,
                tools=[mcp_client],
            )
            result = agent(prompt)
        return {
            "mode": "llm",
            "framework": "strands",
            "model_id": model_id,
            "gateway_tools": True,
            "response": _result_text(result),
        }

    agent = Agent(model=model, system_prompt=system)
    result = agent(prompt)
    return {
        "mode": "llm",
        "framework": "strands",
        "model_id": model_id,
        "gateway_tools": False,
        "response": _result_text(result),
    }


@app.entrypoint
def invoke(payload: dict[str, Any], context=None):
    if not isinstance(payload, dict):
        payload = {"prompt": str(payload)}

    mode = _mode(payload)
    try:
        if mode == "echo":
            return _handle_echo(payload)
        if mode == "gateway":
            return _handle_gateway(payload)
        if mode == "llm":
            return _handle_llm(payload)
        return {"error": f"unknown mode {mode!r}; use echo|gateway|llm"}
    except Exception as exc:  # noqa: BLE001 — surface to caller for PoC
        return {"mode": mode, "error": str(exc)}


if __name__ == "__main__":
    app.run()
