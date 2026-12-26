"""
Orchestrator Runtime — one AgentCore Runtime containing in-process sub-agents.

Layout (file structure → Runtime mapping):
  src/agents/orchestrator/          ← this folder = ONE Runtime
    agent.py                        ← BedrockAgentCoreApp entrypoint
    sub_agents/researcher.py        ← in-process specialist
    sub_agents/summarizer.py        ← in-process specialist

Nested folders are NOT separate Runtimes; only top-level src/agents/<name>/ is.

Local: DEMO=1 python agent.py
"""

from __future__ import annotations

import os
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from sub_agents import researcher, summarizer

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
    from strands import Agent, tool
    from strands.models import BedrockModel

    text = (prompt or "").strip() or (
        "Explain what AgentCore Runtime is, then give a one-line takeaway."
    )

    @tool
    def call_researcher(query: str) -> str:
        """Delegate research to the in-process researcher sub-agent.

        Args:
            query: Research question for the specialist.
        """
        return researcher.run(query)

    @tool
    def call_summarizer(content: str) -> str:
        """Delegate summarization to the in-process summarizer sub-agent.

        Args:
            content: Text to summarize.
        """
        return summarizer.run(content)

    model_id = _model_id()
    agent = Agent(
        model=BedrockModel(model_id=model_id),
        tools=[call_researcher, call_summarizer],
        system_prompt=(
            "You are an orchestrator. For user requests: "
            "1) call_researcher with the question, "
            "2) call_summarizer with the research text, "
            "3) return the summary to the user. Do not ask the user for help."
        ),
    )
    result = agent(text)
    return {
        "agent": "orchestrator",
        "model_id": model_id,
        "prompt": text,
        "response": _result_text(result),
        "sub_agents": ["researcher", "summarizer"],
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
        return {"agent": "orchestrator", "error": str(exc)}


if __name__ == "__main__":
    if os.environ.get("DEMO", "").lower() in ("1", "true", "yes"):
        print(run(os.environ.get("PROMPT", "")))
    else:
        app.run()
