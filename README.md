# agtcore — AgentCore Gateway + Runtime (Python)

Python PoC for Amazon Bedrock **AgentCore**:

1. **MCP host + server** — local `echo` / `add` tools  
2. **AgentCore Gateway** — MCP endpoint → Lambda tools (**no inbound auth** in this PoC — tighten before prod; authorizer type is immutable, so changing it replaces the Gateway)  
3. **AgentCore Runtime** — three modes in one container:
   - `echo` — no LLM, no Gateway  
   - `gateway` — call Gateway tools directly (unsigned HTTPS in this PoC)  
   - `llm` — **AWS Strands** `Agent` + `BedrockModel` (default Nova Micro); Gateway tools via Strands `MCPClient` (`use_gateway`, default true)  

**Why Python?** AgentCore + Strands SDKs and AWS samples are Python-first.

Architecture diagrams: [doc/architecture.md](doc/architecture.md)

## Ownership (important)

| Concern | Tool |
|---|---|
| **AWS deploy + CI/CD** | `./bin/up` → `AgtcorePipelineStack` (SelfMutate + Deploy `AgtcoreStack`) |
| **App only** (no pipeline) | `./bin/up --app-only` |
| **Tear-down** | `./bin/down` (pipeline stack, then app stack) |
| **Local agent loop** | `./bin/dev` → AgentCore CLI + [`agentcore/agentcore.json`](agentcore/agentcore.json) |

Do **not** run `agentcore deploy` for Gateway/Runtime while `infra/` owns them — that creates a second stack and conflicts.

## Layout

```
agtcore/
├── bin/up|down|pipeline|dev|mcp-*
├── infra/                 # CDK app + discovery + Pipelines
├── agent/                 # PoC Runtime (echo|gateway|llm)
├── src/agents/<name>/     # one AgentCore Runtime each (Dockerfile + agent.py)
└── ...
```

## Agents → Runtimes (top-level folder = one Runtime)

**Top-level** `src/agents/<name>/` with **Dockerfile + agent.py** → one AgentCore Runtime.
**Nested** packages (e.g. `orchestrator/sub_agents/`) run **in-process** inside that
Runtime’s image — they are not separate Runtimes.

Optional **`agent.yaml`** declares Memory / Code Interpreter / Browser / Gateway wiring.
Pipeline **Synth** calculates resources from YAML; **Deploy** creates them + IAM.
See [src/README.md](src/README.md).

Example: `orchestrator` Runtime embeds `sub_agents/researcher` + `summarizer`.
Example: `04_agentcore_features` ships an `agent.yaml` that provisions Memory + tools.

```bash
# local
cd src/agents/orchestrator && DEMO=1 python agent.py

# deploy pipeline + app (CodeStar Connection AVAILABLE in eu-west-1)
./bin/up --list-connections
./bin/up --skip-bootstrap
git push jd main    # SelfMutate + Deploy → Runtimes + agent.yaml features

# emergency: app stack only
./bin/up --app-only --skip-bootstrap
```

Details: [src/README.md](src/README.md)
## Prerequisites (EC2)

- Docker, AWS CLI, Node/`npx` (for CDK CLI)
- **Python ≥ 3.10** (aws-cdk-lib AgentCore constructs require it)
- AgentCore CLI for local dev: `npm install -g @aws/agentcore`

Amazon Linux 2023:

```bash
sudo dnf install -y python3.12 python3.12-pip
rm -rf infra/.venv   # if you already created one with system python3.9
```

## Local development (AgentCore CLI)

```bash
cd ~/agtcore
./bin/dev                 # agentcore dev
./bin/dev --mode browser  # inspector UI when supported
```

[`agentcore/agentcore.json`](agentcore/agentcore.json) points a Container runtime at `agent/` (BYO). `GATEWAY_URL` is pulled from `AgtcoreStack` when available.

Quick container smoke (no CLI):

```bash
cd ~/agtcore/agent
docker build -t agtcore-agent:local .
docker run --rm -p 8080:8080 -e AGTCORE_MODE=echo agtcore-agent:local
curl -s localhost:8080/ping
```

## Deploy (on EC2)

```bash
cd ~/agtcore
./bin/up --list-connections          # need CodeStar Connection AVAILABLE
./bin/up --skip-bootstrap            # AgtcorePipelineStack → SelfMutate + Deploy AgtcoreStack
./bin/up --app-only --skip-bootstrap # emergency: AgtcoreStack only
./bin/up -c agentMode=gateway
./bin/up -c agentMode=llm -c bedrockModelId=eu.amazon.nova-micro-v1:0
./bin/down
```

(`./bin/pipeline` is a deprecated alias of `./bin/up`.)

Uses AWS profile **`rnduser`**. Runtime image is **linux/amd64** (platform V2 / X86_64) so Docker builds natively on amd64 EC2 — no QEMU.

Gateway **APPLICATION_LOGS** are always enabled in CDK.

**Tracing** (Gateway + Runtime TRACES):

```bash
./bin/up --skip-bootstrap -c enableGatewayTraces=true
```

`bin/up` detects that flag, prompts you to enable **CloudWatch Transaction Search** in the console, polls until X-Ray destination is `CloudWatchLogs`, then deploys the TRACES deliveries. Without the flag, deploy skips TRACES so it does not fail if Transaction Search is off.

For `llm` mode, enable the model in Bedrock (and use an `eu.…` inference profile ID in eu-west-1 if required).

## Local MCP

```bash
./bin/mcp-local --tool echo --message hello
./bin/mcp-local --tool add --a 10 --b 32
```

## Gateway host

```bash
./bin/mcp-gateway --tool echo --message 'via gateway'
./bin/mcp-gateway --tool add --a 7 --b 5
```

## Runtime invoke examples

After deploy, use the `AgentRuntimeArn` output:

```bash
# echo (default)
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$AGENT_RUNTIME_ARN" \
  --qualifier DEFAULT \
  --payload '{"mode":"echo","prompt":"hello"}' \
  --region "$AWS_REGION" out.json

# gateway tools
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$AGENT_RUNTIME_ARN" \
  --qualifier DEFAULT \
  --payload '{"mode":"gateway","tool":"add","a":2,"b":3}' \
  --region "$AWS_REGION" out.json

# llm (Strands; Gateway MCP tools on by default)
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$AGENT_RUNTIME_ARN" \
  --qualifier DEFAULT \
  --payload '{"mode":"llm","prompt":"Say hi in one short sentence.","use_gateway":false}' \
  --region "$AWS_REGION" out.json

# llm + Gateway tools via Strands MCPClient
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$AGENT_RUNTIME_ARN" \
  --qualifier DEFAULT \
  --payload '{"mode":"llm","prompt":"Use the add tool to add 2 and 3, then say the sum."}' \
  --region "$AWS_REGION" out.json
```
