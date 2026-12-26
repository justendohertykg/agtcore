# Strands tutorial (Lesson 1)

Step-by-step Python samples from
[How agents really work](https://strandsagents.com/docs/learning/how-agents-really-work/).

Upstream course code:
[samples/01-agent-loop](https://github.com/aws-samples/sample-building-with-strands-course/tree/main/samples/01-agent-loop)

This folder is **local learning only**. Deployed AgentCore Runtime still lives in
`agent/` and is owned by `./bin/up` (CDK).

Each agent under `agents/` has its **own** `requirements.txt` and should use its
**own** `.venv` — deps are not shared.

## Agents

| Step | Folder | What you learn |
|------|--------|----------------|
| **1** | [`agents/01_simple_agent/`](agents/01_simple_agent/) | Agent = model + harness; a loop with no tools |
| **2** | [`agents/02_agent_with_tools/`](agents/02_agent_with_tools/) | `@tool`, system prompt, web_fetch, `agent.messages` |
| **3** | [`agents/03_agent_with_defaults/`](agents/03_agent_with_defaults/) | `web_fetch` + `save_report` + `context_manager="auto"` |

## Run (per agent)

```bash
cd ~/agtcore
export AWS_PROFILE=rnduser AWS_REGION=eu-west-1
# optional
export BEDROCK_MODEL_ID=eu.amazon.nova-micro-v1:0

cd src/agents/01_simple_agent
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python agent.py

cd ../02_agent_with_tools
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python agent.py   # writes report.md in this folder

cd ../03_agent_with_defaults
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python agent.py   # writes report_defaults.md in this folder
```

Enable the Bedrock model in `eu-west-1` if needed.

**Gotchas (Nova Micro):** commercial sites often 403 on `web_fetch` — samples prefer
Wikipedia. The course’s `file_editor` often thrashing on small models; steps 2–3 use
a simple `save_report` tool instead.

## Mental model (from the lesson)

1. Model gets context (system prompt + user input + tools + history)
2. Model reasons → maybe calls a tool
3. Tool result goes back into context
4. Loop until the task is done

**Prompt** = instructions · **Context** = what enters the window · **Harness** = the loop (Strands)

## Next

Wire the same `Agent` + tools into Runtime `llm` mode under `agent/app.py`
(already uses Strands + optional Gateway MCP). Further lessons:
[building-with-strands-course](https://github.com/aws-samples/sample-building-with-strands-course).
