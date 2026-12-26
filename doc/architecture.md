# agtcore architecture

Python PoC for **Amazon Bedrock AgentCore**:

- **Gateway** — MCP endpoint with Lambda tools `echo` / `add`  
  (**PoC: `with_no_auth()`** — publicly reachable; switch to IAM/JWT/Cognito + client signing before prod)
- **Runtime** — container with three modes: `echo` | `gateway` | `llm`  
  (`llm` = **AWS Strands** Agent + BedrockModel; Gateway tools via Strands MCPClient)
- **Local MCP** — host + server for offline tool testing

Default deploy region/profile: `eu-west-1` / `rnduser`.  
Runtime uses **platform V2 + X86_64** so images build natively on typical amd64 EC2 hosts.

## System overview

```mermaid
flowchart LR
  subgraph local [Local_dev]
    Host["mcp/host host.py"]
    Server["mcp/server server.py"]
    Host -->|"stdio or HTTP MCP"| Server
  end

  subgraph aws [AWS_eu_west_1]
    Gw["AgentCore Gateway\nagtcoreMcpGw"]
    Lam["Lambda McpToolFn\necho / add"]
    Rt["AgentCore Runtime\nagtcorePyPoc\nmodes: echo gateway llm"]
    Bedrock["Bedrock Converse\nNova Micro"]
  end

  Host -->|"mode=gateway MCP (no auth PoC)"| Gw
  Gw --> Lam
  Rt -->|"mode=gateway"| Gw
  Rt -->|"mode=llm"| Bedrock
  Rt -->|"mode=llm + use_gateway"| Gw
```

> Security: Gateway inbound auth is **NONE** for demo simplicity. See comments on `GatewayAuthorizer.with_no_auth()` in `infra/agtcore_stack.py`.

## Runtime modes

```mermaid
flowchart TD
  Inv["POST /invocations\npayload"] --> Mode{"mode from payload\nor AGTCORE_MODE"}
  Mode -->|echo| Echo["Return echo: prompt"]
  Mode -->|gateway| GwCall["SigV4 tools/list + tools/call\non GATEWAY_URL"]
  Mode -->|llm| Llm["Strands Agent\n+ BedrockModel"]
  Llm -->|use_gateway default true| Mcp["Strands MCPClient\n→ GATEWAY_URL"]
  Mcp --> GwCall
  GwCall --> Out["JSON response"]
  Echo --> Out
  Llm --> Out
```

## Deployed request paths

```mermaid
sequenceDiagram
  participant Client as MCP_host_or_InvokeAgentRuntime
  participant Runtime as AgentCore_Runtime
  participant Gateway as AgentCore_Gateway
  participant Lambda as Tool_Lambda
  participant Bedrock as Bedrock_Runtime

  Note over Client,Bedrock: mode=echo
  Client->>Runtime: prompt
  Runtime-->>Client: echo response

  Note over Client,Bedrock: mode=gateway
  Client->>Runtime: tool + args
  Runtime->>Gateway: tools/call (unsigned HTTPS — PoC none auth)
  Gateway->>Lambda: demo-tools___echo|add
  Lambda-->>Gateway: tool result
  Gateway-->>Runtime: MCP result
  Runtime-->>Client: JSON

  Note over Client,Bedrock: mode=llm (Strands)
  Client->>Runtime: prompt
  Runtime->>Bedrock: Strands Agent / BedrockModel
  opt use_gateway (default true)
    Runtime->>Gateway: MCP tools via Strands MCPClient
    Gateway->>Lambda: tool
    Lambda-->>Runtime: tool result
  end
  Bedrock-->>Runtime: model text
  Runtime-->>Client: JSON
```

## Component map

| Path | Role |
|---|---|
| `infra/agtcore_stack.py` | CDK: Gateway + Runtime + Lambda (AWS deploy) |
| `agentcore/agentcore.json` | AgentCore CLI config for local `agentcore dev` |
| `agent/` | Runtime container (`BedrockAgentCoreApp`) shared by CDK + CLI |
| `lambda/tools/handler.py` | Gateway tool backend |
| `mcp/server/server.py` | Local MCP server |
| `mcp/host/host.py` | Local / Gateway MCP client |
| `bin/up` | One-command deploy on EC2 (pipeline + app; `--app-only` for stack only) |

## Example payloads (Runtime)

```json
{"mode":"echo","prompt":"hello"}
```

```json
{"mode":"gateway","tool":"add","a":2,"b":3}
```

```json
{"mode":"llm","prompt":"Say hi in one short sentence."}
```

```json
{"mode":"llm","prompt":"Summarize the tool result.","tool":"echo","message":"hi","use_gateway":true}
```
