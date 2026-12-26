"""
AgentCore features demo — Memory, Code Interpreter, Browser, Gateway.

Env (injected by CDK from agent.yaml):
  MEMORY_ID, CODE_INTERPRETER_ID, BROWSER_ID, GATEWAY_URL, BEDROCK_MODEL_ID, AWS_REGION

Local demo (skips missing feature env):
  DEMO=1 python agent.py
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

SYSTEM_PROMPT = """You are a capable assistant with AgentCore tools.

When useful:
1. Use code_interpreter for calculations or short Python verification
2. Use fetch_page to read a public URL via AgentCore Browser
3. Use Gateway MCP tools (echo/add) when GATEWAY_URL is available
4. Remember user preferences across turns when Memory is configured
Do not ask the user for help — finish from available tools."""


def _model_id() -> str:
    return os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")


def _region() -> str:
    return os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-west-1"


def _result_text(result: Any) -> str:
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


def _build_session_manager():
    memory_id = os.environ.get("MEMORY_ID", "").strip()
    if not memory_id:
        return None
    from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig
    from bedrock_agentcore.memory.integrations.strands.session_manager import (
        AgentCoreMemorySessionManager,
    )

    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    config = AgentCoreMemoryConfig(
        memory_id=memory_id,
        session_id=os.environ.get("MEMORY_SESSION_ID") or f"session_{stamp}",
        actor_id=os.environ.get("MEMORY_ACTOR_ID") or f"actor_{stamp}",
    )
    return AgentCoreMemorySessionManager(
        agentcore_memory_config=config,
        region_name=_region(),
    )


def _build_tools() -> list[Any]:
    from strands import tool

    tools: list[Any] = []

    ci_id = os.environ.get("CODE_INTERPRETER_ID", "").strip()
    if ci_id:
        from strands_tools.code_interpreter import AgentCoreCodeInterpreter

        tools.append(
            AgentCoreCodeInterpreter(
                region=_region(),
                identifier=ci_id,
            ).code_interpreter
        )

    browser_id = os.environ.get("BROWSER_ID", "").strip()
    if browser_id:

        @tool
        def fetch_page(url: str) -> str:
            """Open a public URL in AgentCore Browser and return visible page text.

            Args:
                url: Absolute http(s) URL to load.
            """
            import nest_asyncio
            from bedrock_agentcore.tools.browser_client import BrowserClient
            from playwright.sync_api import sync_playwright

            nest_asyncio.apply()
            client = BrowserClient(region=_region())
            client.start(
                identifier=browser_id,
                name=f"fetch-{uuid.uuid4().hex[:8]}",
                session_timeout_seconds=600,
            )
            try:
                cdp_url, cdp_headers = client.generate_ws_headers()
                with sync_playwright() as p:
                    browser = p.chromium.connect_over_cdp(
                        endpoint_url=cdp_url, headers=cdp_headers
                    )
                    context = browser.contexts[0] if browser.contexts else browser.new_context()
                    page = context.pages[0] if context.pages else context.new_page()
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    text = page.inner_text("body")
                    browser.close()
                return text[:8000] if text else "(empty page body)"
            finally:
                try:
                    client.stop()
                except Exception:  # noqa: BLE001
                    pass

        tools.append(fetch_page)

    gateway_url = os.environ.get("GATEWAY_URL", "").strip()
    if gateway_url:
        from gateway_client import call_tool, gateway_url_ok, list_tools, resolve_tool_name

        if gateway_url_ok(gateway_url):

            @tool
            def gateway_echo(message: str) -> str:
                """Echo a message through the shared AgentCore Gateway MCP tool.

                Args:
                    message: Text to echo.
                """
                tools_list = list_tools(gateway_url)
                name = resolve_tool_name(tools_list, "echo")
                return str(call_tool(gateway_url, name, {"message": message}))

            @tool
            def gateway_add(a: float, b: float) -> str:
                """Add two numbers via the shared AgentCore Gateway MCP tool.

                Args:
                    a: First number.
                    b: Second number.
                """
                tools_list = list_tools(gateway_url)
                name = resolve_tool_name(tools_list, "add")
                return str(call_tool(gateway_url, name, {"a": a, "b": b}))

            tools.extend([gateway_echo, gateway_add])

    return tools


def run(prompt: str) -> dict[str, Any]:
    from strands import Agent
    from strands.models import BedrockModel

    text = (prompt or "").strip() or (
        "Remember that I prefer short answers. "
        "Use code_interpreter to compute the 10th Fibonacci number, "
        "then gateway_add 10 and 32, and reply briefly."
    )
    model_id = _model_id()
    session_manager = _build_session_manager()
    tools = _build_tools()

    agent_kwargs: dict[str, Any] = {
        "model": BedrockModel(model_id=model_id),
        "tools": tools,
        "system_prompt": SYSTEM_PROMPT,
    }
    if session_manager is not None:
        agent_kwargs["session_manager"] = session_manager

    agent = Agent(**agent_kwargs)
    result = agent(text)
    return {
        "agent": "04_agentcore_features",
        "model_id": model_id,
        "prompt": text,
        "features": {
            "memory": bool(os.environ.get("MEMORY_ID")),
            "code_interpreter": bool(os.environ.get("CODE_INTERPRETER_ID")),
            "browser": bool(os.environ.get("BROWSER_ID")),
            "gateway": bool(os.environ.get("GATEWAY_URL")),
        },
        "tools_bound": len(tools),
        "response": _result_text(result),
    }


@app.entrypoint
def invoke(payload: dict[str, Any], context=None):
    if not isinstance(payload, dict):
        payload = {"prompt": str(payload)}
    prompt = ""
    for key in ("prompt", "input", "message"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            prompt = val.strip()
            break
    try:
        return run(prompt)
    except Exception as exc:  # noqa: BLE001
        return {"agent": "04_agentcore_features", "error": str(exc)}


if __name__ == "__main__":
    if os.environ.get("DEMO", "").lower() in ("1", "true", "yes"):
        out = run(os.environ.get("PROMPT", ""))
        print(out.get("response"))
        print("\nfeatures:", out.get("features"))
        print("tools_bound:", out.get("tools_bound"))
    else:
        app.run()
