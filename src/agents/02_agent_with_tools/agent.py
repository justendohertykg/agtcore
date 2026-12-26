"""
Step 2 — agent with tools + system prompt.

Lesson: https://strandsagents.com/docs/learning/how-agents-really-work/

Key ideas:
  - @tool turns a Python function into something the model can call
  - Docstrings + type hints become the tool description / schema
  - System prompt sets identity and how to use the tools
  - agent.messages shows every loop step (user / assistant / tool / result)

Writes report.md next to this file when the agent finishes.

Run (from this folder):
  python3.12 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  export AWS_PROFILE=rnduser AWS_REGION=eu-west-1
  python agent.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from strands import Agent, tool
from strands.models import BedrockModel
from strands.vended_tools.web_fetch import web_fetch

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")
WORKDIR = Path(__file__).resolve().parent
REPORT_PATH = WORKDIR / "report.md"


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
    """Save the competitive analysis markdown to report.md in the tutorial folder.

    Args:
        content: Full markdown body to write (overwrite).
    """
    REPORT_PATH.write_text(content.strip() + "\n", encoding="utf-8")
    return f"Wrote {len(content)} chars to {REPORT_PATH}"


SYSTEM_PROMPT = """You are a product research analyst. You help the team understand
market positioning by comparing competitor pricing with our internal catalog.

When given a research task:
1. Use web_fetch on https://en.wikipedia.org/wiki/Headphones (prefer Wikipedia;
   many commercial sites return 403 — if fetch fails, continue with catalog data)
2. Use query_product_database to check our internal pricing and inventory
3. Call save_report with a short competitive analysis in markdown
4. Do not ask the user for help — finish the report from available tools"""

agent = Agent(
    model=BedrockModel(model_id=MODEL_ID),
    tools=[web_fetch, query_product_database, save_report],
    system_prompt=SYSTEM_PROMPT,
)

result = agent(
    "Research wireless headphones briefly (Wikipedia is fine), compare against our "
    "catalog, and save a short competitive positioning summary via save_report."
)
print(result)

if REPORT_PATH.exists():
    print("\n" + "=" * 60)
    print(f"REPORT ({REPORT_PATH})")
    print("=" * 60)
    print(REPORT_PATH.read_text(encoding="utf-8"))

print("\n" + "=" * 60)
print("CONVERSATION HISTORY (agent.messages)")
print("=" * 60)
print(json.dumps(agent.messages, indent=2, default=str))
