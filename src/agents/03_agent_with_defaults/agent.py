"""
Step 3 — capable defaults: vended tools + auto context management.

Lesson: https://strandsagents.com/docs/learning/how-agents-really-work/

Course sample uses file_editor + shell + web_fetch. On smaller models (Nova Micro),
file_editor's create/insert/str_replace API often loops on errors — especially when
report.md already exists from step 2. This script keeps the same ideas but:
  - writes report_defaults.md (does not collide with step 2)
  - uses a tiny save_report tool for reliable writes
  - still shows web_fetch + context_manager="auto"

Run (from this folder):
  python3.12 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  export AWS_PROFILE=rnduser AWS_REGION=eu-west-1
  python agent.py
"""

from __future__ import annotations

import os
from pathlib import Path

from strands import Agent, tool
from strands.models import BedrockModel
from strands.vended_tools.web_fetch import web_fetch

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")
WORKDIR = Path(__file__).resolve().parent
REPORT_PATH = WORKDIR / "report_defaults.md"

# Fresh target each run so the agent is not fighting an existing file.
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


agent = Agent(
    model=BedrockModel(model_id=MODEL_ID),
    tools=[web_fetch, save_report],
    # Offloads large tool results, compresses old messages, proactive at ~85%.
    context_manager="auto",
    system_prompt=(
        "Research briefly, then finish by calling save_report once with a short "
        "markdown summary. Prefer Wikipedia. If web_fetch fails or is empty, "
        "still write a brief summary from general knowledge via save_report. "
        "Do not ask the user for help."
    ),
)

result = agent(
    "Using https://en.wikipedia.org/wiki/Artificial_intelligence if useful, write a "
    "short (<200 words) summary of AI agent deployment patterns via save_report."
)
print(result)

if REPORT_PATH.exists():
    print("\n" + "=" * 60)
    print(f"REPORT ({REPORT_PATH})")
    print("=" * 60)
    print(REPORT_PATH.read_text(encoding="utf-8"))
else:
    print(f"No report at {REPORT_PATH} — check tool results above.")
