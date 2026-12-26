"""Summarizer sub-agent — runs inside the orchestrator Runtime process."""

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
    """Return a short summary of the given text."""
    from strands import Agent
    from strands.models import BedrockModel

    text = (prompt or "").strip() or "Summarize: AgentCore runs containerized agents on AWS."
    agent = Agent(
        model=BedrockModel(model_id=_model_id()),
        system_prompt=(
            "You are a summarizer. Return a tight 1-3 sentence summary of the user text. "
            "Do not add new facts."
        ),
    )
    return _result_text(agent(f"Summarize the following:\n\n{text}"))
