"""Researcher sub-agent — runs inside the orchestrator Runtime process."""

from __future__ import annotations

import os
from typing import Any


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


def run(prompt: str) -> str:
    """Return research text for the given prompt."""
    from strands import Agent
    from strands.models import BedrockModel

    text = (prompt or "").strip() or "What is Amazon Bedrock AgentCore in one sentence?"
    agent = Agent(
        model=BedrockModel(model_id=_model_id()),
        system_prompt=(
            "You are a concise research specialist. Answer in 3-6 sentences. "
            "No tools. Prefer clear facts over fluff."
        ),
    )
    return _result_text(agent(text))
