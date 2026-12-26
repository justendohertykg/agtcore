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
| **AWS deploy** (Gateway, Runtime, Lambda) | `./bin/up` → [`infra/`](infra/) CDK |
| **Local agent loop** (hot reload / inspector) | `./bin/dev` → AgentCore CLI + [`agentcore/agentcore.json`](agentcore/agentcore.json) |

Do **not** run `agentcore deploy` for Gateway/Runtime while `infra/` owns them — that creates a second stack and conflicts.

## Layout

```
agtcore/
├── bin/up|down|dev|mcp-local|mcp-gateway
├── infra/                        # CDK deploy (AWS source of truth)
├── agentcore/agentcore.json      # CLI config for local agentcore dev
├── agent/                        # Runtime container (shared by CDK + CLI)
├── src/agents/                   # Strands tutorial (Lesson 1 — local only)
├── lambda/tools/handler.py
├── mcp/{server,host}/
└── doc/architecture.md
```

## Strands tutorial (local)

Each sample under `src/agents/` has its own `requirements.txt` (no shared deps):

```bash
cd ~/agtcore
export AWS_PROFILE=rnduser AWS_REGION=eu-west-1

cd src/agents/01_simple_agent
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && python agent.py

# then ../02_agent_with_tools and ../03_agent_with_defaults the same way
```

Details: [src/README.md](src/README.md) · lesson:
[How agents really work](https://strandsagents.com/docs/learning/how-agents-really-work/)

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
./bin/up
```

```bash
./bin/up --skip-bootstrap
./bin/up -c agentMode=gateway
./bin/up -c agentMode=llm -c bedrockModelId=eu.amazon.nova-micro-v1:0
./bin/down
```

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
