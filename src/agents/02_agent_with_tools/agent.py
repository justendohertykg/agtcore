"""
Step 2 — agent with tools + system prompt.

Local demo:
  DEMO=1 python agent.py

AgentCore Runtime (container default):
  python agent.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

WORKDIR = Path(__file__).resolve().parent
REPORT_PATH = WORKDIR / "report.md"

SYSTEM_PROMPT = """You are a product research analyst. You help the team understand
market positioning by comparing competitor pricing with our internal catalog.

When given a research task:
1. Use web_fetch on https://en.wikipedia.org/wiki/Headphones (prefer Wikipedia;
   many commercial sites return 403 — if fetch fails, continue with catalog data)
2. Use query_product_database to check our internal pricing and inventory
3. Call save_report with a short competitive analysis in markdown
4. Do not ask the user for help — finish the report from available tools"""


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


def run(prompt: str, *, include_messages: bool = False) -> dict[str, Any]:
    """Run the tools agent; return JSON-serializable result (includes report text)."""
    from strands import Agent, tool
    from strands.models import BedrockModel
    from strands.vended_tools.web_fetch import web_fetch

    @tool
    def query_product_database(query: str) -> str:
        """Query the internal product database for inventory and pricing information.

        Args:
            query: Search query for products (e.g., "wireless headphones", "USB-C hub")
        """
        products = {
            "wireless headphones": (
                "SKU-WH100: Wireless Headphones Pro - $79.99, 142 in stock, "
                "4.5★ rating, launched 2025-03"
            ),
            "usb-c hub": (
                "SKU-UC200: USB-C Hub 7-in-1 - $45.00, 89 in stock, "
                "4.2★ rating, launched 2024-11"
            ),
            "mechanical keyboard": (
                "SKU-MK300: Mechanical Keyboard RGB - $149.99, 23 in stock, "
                "4.8★ rating, launched 2025-01"
            ),
            "noise cancelling": (
                "SKU-NC400: Noise Cancelling Earbuds - $129.99, 67 in stock, "
                "4.6★ rating, launched 2025-05"
            ),
        }
        key = query.lower()
        matches = [info for product_key, info in products.items() if product_key in key]
        if matches:
            return "\n".join(matches)
        return (
            f"No products found matching '{query}'. "
            "Available: wireless headphones, usb-c hub, mechanical keyboard, noise cancelling"
        )

    @tool
    def save_report(content: str) -> str:
        """Save the competitive analysis markdown to report.md.

        Args:
            content: Full markdown body to write (overwrite).
        """
        REPORT_PATH.write_text(content.strip() + "\n", encoding="utf-8")
        return f"Wrote {len(content)} chars to {REPORT_PATH}"

    text = (prompt or "").strip() or (
        "Research wireless headphones briefly (Wikipedia is fine), compare against our "
        "catalog, and save a short competitive positioning summary via save_report."
    )
    model_id = _model_id()
    agent = Agent(
        model=BedrockModel(model_id=model_id),
        tools=[web_fetch, query_product_database, save_report],
        system_prompt=SYSTEM_PROMPT,
    )
    result = agent(text)
    report = REPORT_PATH.read_text(encoding="utf-8") if REPORT_PATH.exists() else ""
    out: dict[str, Any] = {
        "agent": "02_agent_with_tools",
        "model_id": model_id,
        "prompt": text,
        "response": _result_text(result),
        "report": report,
    }
    if include_messages:
        out["messages"] = agent.messages
    return out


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
        return run(prompt, include_messages=bool(payload.get("include_messages")))
    except Exception as exc:  # noqa: BLE001
        return {"agent": "02_agent_with_tools", "error": str(exc)}


if __name__ == "__main__":
    if os.environ.get("DEMO", "").lower() in ("1", "true", "yes"):
        out = run(os.environ.get("PROMPT", ""), include_messages=True)
        print(out.get("response"))
        if out.get("report"):
            print("\n" + "=" * 60)
            print("REPORT")
            print("=" * 60)
            print(out["report"])
        print("\n" + "=" * 60)
        print("CONVERSATION HISTORY")
        print("=" * 60)
        print(json.dumps(out.get("messages"), indent=2, default=str))
    else:
        app.run()
