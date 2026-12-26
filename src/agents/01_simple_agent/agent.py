"""
Step 1 — simplest Strands agent (no tools).

Lesson: https://strandsagents.com/docs/learning/how-agents-really-work/

This is already a working agent with a loop — the model answers once and stops
because there are no tools to call. Bedrock is the default model provider.

Run (from this folder):
  python3.12 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  export AWS_PROFILE=rnduser AWS_REGION=eu-west-1
  python agent.py
"""

from __future__ import annotations

import os

from strands import Agent
from strands.models import BedrockModel

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")

# Explicit model so this works in eu-west-1 (Agent() alone may pick a US default).
agent = Agent(model=BedrockModel(model_id=MODEL_ID))

response = agent("What are the key differences between REST and GraphQL APIs?")
print(response)
