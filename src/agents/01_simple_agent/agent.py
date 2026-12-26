"""
Step 1 — simplest Strands agent (no tools).

Local demo:
  DEMO=1 python agent.py

AgentCore Runtime (container default):
  python agent.py
"""

from __future__ import annotations

import os
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


def _model_id() -> str:
    return os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")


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


def run(prompt: str) -> dict[str, Any]:
    """Run the simple Strands agent; return JSON-serializable result."""
    from strands import Agent
    from strands.models import BedrockModel

    text = (prompt or "").strip() or (
        "What are the key differences between REST and GraphQL APIs?"
    )
    model_id = _model_id()
    agent = Agent(model=BedrockModel(model_id=model_id))
    result = agent(text)
    return {
        "agent": "01_simple_agent",
        "model_id": model_id,
        "prompt": text,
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
    except Exception as exc:  # noqa: BLE001 — surface to caller for PoC
        return {"agent": "01_simple_agent", "error": str(exc)}


if __name__ == "__main__":
    if os.environ.get("DEMO", "").lower() in ("1", "true", "yes"):
        print(run(os.environ.get("PROMPT", "")))
    else:
        app.run()
