# Strands agents (`src/agents/`)

## Runtime mapping (file structure)

| Path | Meaning |
|------|---------|
| `src/agents/<name>/` with `Dockerfile` + `agent.py` | **One AgentCore Runtime** |
| Nested dirs inside that folder (e.g. `sub_agents/`) | **In-process** code inside that Runtime’s image — not separate Runtimes |

CDK discovers **only top-level** folders. Nested specialists ship in the parent Docker image.

```
src/agents/orchestrator/           ← 1 Runtime (discovered)
  Dockerfile                       ← COPY agent.py + sub_agents/
  agent.py                         ← BedrockAgentCoreApp entrypoint
  sub_agents/
    researcher.py                  ← in-process sub-agent
    summarizer.py                  ← in-process sub-agent
```

Scratch dirs without `Dockerfile`+`agent.py` (e.g. `strands_hands_on`) are ignored.

Optional top-level `agent.yaml` with `sub_agents:` is only for **cross-Runtime**
ARN wiring (sibling top-level folders). In-process sub-agents do not need it.

## Built-in examples

| Folder | Runtimes | Notes |
|--------|----------|--------|
| `01_simple_agent` | 1 | Lesson 1 — no tools |
| `02_agent_with_tools` | 1 | Lesson 1 — tools + report |
| `03_agent_with_defaults` | 1 | Lesson 1 — auto context |
| `orchestrator` | 1 | Contains `sub_agents/researcher` + `summarizer` in-process |

## Local demo

```bash
cd ~/agtcore/src/agents/orchestrator
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export AWS_PROFILE=rnduser AWS_REGION=eu-west-1
DEMO=1 python agent.py
```

## Deploy (EC2)

```bash
# default: self-mutating pipeline → AgtcoreStack
./bin/up --list-connections
./bin/up --skip-bootstrap
git push jd main

# app stack only (no CI/CD)
./bin/up --app-only --skip-bootstrap
```

Invoke the single orchestrator Runtime (stack output `OrchestratorRuntimeArn`):

```bash
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$ORCHESTRATOR_RUNTIME_ARN" \
  --qualifier DEFAULT \
  --payload '{"prompt":"What is AgentCore Runtime? Give a short takeaway."}' \
  --region eu-west-1 out.json
```

## Tear-down

```bash
./bin/down --yes
```
