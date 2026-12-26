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

## `agent.yaml` → AgentCore features (CI/CD)

Optional `agent.yaml` next to `agent.py` declares AgentCore resources. The
**pipeline** owns calculation and creation:

1. Edit `agent.yaml` (+ agent code)
2. `git push` to `main`
3. **Synth** runs `discover_agents()` → builds Memory / Code Interpreter / Browser / IAM / env into the cloud assembly
4. **Deploy** creates/updates those resources on `AgtcoreStack`

Invalid YAML or unknown keys fail Synth (pipeline red) before Deploy.

```yaml
# example — boolean shorthand also works (memory: true)
memory:
  enabled: true
  expiration_days: 90          # 3–365
  strategies: [semantic, user_preference, summarization]  # + episodic
code_interpreter:
  enabled: true
  network: public              # public | sandbox
browser:
  enabled: true
  network: public
gateway: true                  # wire shared stack Gateway
sub_agents: []                 # sibling top-level folders → SUBAGENT_*_ARN
```

| Key | Creates / wires | Runtime env |
|-----|-----------------|-------------|
| `memory` | per-agent Memory | `MEMORY_ID` |
| `code_interpreter` | per-agent CodeInterpreterCustom | `CODE_INTERPRETER_ID` |
| `browser` | per-agent BrowserCustom | `BROWSER_ID` |
| `gateway` | shared Gateway URL + invoke IAM | `GATEWAY_URL` |
| `sub_agents` | sibling Runtime ARN env only | `SUBAGENT_<FOLDER>_ARN` |

In-process nested packages do **not** need `sub_agents` — that key is only for
cross-Runtime ARN wiring.

Each discovered agent gets its own execution role; feature grants are scoped to
the resources declared in that agent's YAML.

## Built-in examples

| Folder | Runtimes | Notes |
|--------|----------|--------|
| `01_simple_agent` | 1 | Lesson 1 — no tools |
| `02_agent_with_tools` | 1 | Lesson 1 — tools + report |
| `03_agent_with_defaults` | 1 | Lesson 1 — auto context |
| `orchestrator` | 1 | Contains `sub_agents/researcher` + `summarizer` in-process |
| `04_agentcore_features` | 1 | `agent.yaml` → Memory + Code Interpreter + Browser + Gateway |

## Local demo

```bash
cd ~/agtcore/src/agents/orchestrator
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export AWS_PROFILE=rnduser AWS_REGION=eu-west-1
DEMO=1 python agent.py
```

Features agent (skips missing feature env vars locally):

```bash
cd ~/agtcore/src/agents/04_agentcore_features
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

Invoke the features Runtime (stack outputs `A04AgentcoreFeaturesRuntimeArn`,
`…MemoryId`, `…CodeInterpreterId`, `…BrowserId`):

```bash
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$FEATURES_RUNTIME_ARN" \
  --qualifier DEFAULT \
  --payload '{"prompt":"Compute the 10th Fibonacci number with code_interpreter, then add 10 and 32 via gateway_add."}' \
  --region eu-west-1 out.json
```

## Tear-down

```bash
./bin/down --yes
```
