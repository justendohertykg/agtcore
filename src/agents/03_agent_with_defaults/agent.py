"""
Step 3 — defaults: web_fetch + save_report + context_manager=auto.

Local demo:
  DEMO=1 python agent.py

AgentCore Runtime (container default):
  python agent.py
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

WORKDIR = Path(__file__).resolve().parent
REPORT_PATH = WORKDIR / "report_defaults.md"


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
    """Run the defaults agent; return JSON-serializable result (includes report)."""
    from strands import Agent, tool
    from strands.models import BedrockModel
    from strands.vended_tools.web_fetch import web_fetch

    if REPORT_PATH.exists():
        REPORT_PATH.unlink()

    @tool
    def save_report(content: str) -> str:
        """Overwrite report_defaults.md with the given markdown summary.

        Args:
            content: Full markdown body to write.
        """
        REPORT_PATH.write_text(content.strip() + "\n", encoding="utf-8")
        return f"Wrote {len(content)} chars to {REPORT_PATH}"

    text = (prompt or "").strip() or (
        "Using https://en.wikipedia.org/wiki/Artificial_intelligence if useful, write a "
        "short (<200 words) summary of AI agent deployment patterns via save_report."
    )
    model_id = _model_id()
    agent = Agent(
        model=BedrockModel(model_id=model_id),
        tools=[web_fetch, save_report],
        context_manager="auto",
        system_prompt=(
            "Research briefly, then finish by calling save_report once with a short "
            "markdown summary. Prefer Wikipedia. If web_fetch fails or is empty, "
            "still write a brief summary from general knowledge via save_report. "
            "Do not ask the user for help."
        ),
    )
    result = agent(text)
    report = REPORT_PATH.read_text(encoding="utf-8") if REPORT_PATH.exists() else ""
    return {
        "agent": "03_agent_with_defaults",
        "model_id": model_id,
        "prompt": text,
        "response": _result_text(result),
        "report": report,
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
        return {"agent": "03_agent_with_defaults", "error": str(exc)}


if __name__ == "__main__":
    if os.environ.get("DEMO", "").lower() in ("1", "true", "yes"):
        out = run(os.environ.get("PROMPT", ""))
        print(out.get("response"))
        if out.get("report"):
            print("\n" + "=" * 60)
            print("REPORT")
            print("=" * 60)
            print(out["report"])
        else:
            print("No report produced.")
    else:
        app.run()
