from pathlib import Path

from aws_cdk import (
    Stack,
    Duration,
    CfnOutput,
    RemovalPolicy,
    Fn,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_ecr_assets as ecr_assets,
    aws_xray as xray,
)
from aws_cdk import aws_bedrockagentcore as agentcore
from constructs import Construct


# Repo root (parent of infra/) — agent/, lambda/, etc. live there.
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "eu.amazon.nova-micro-v1:0"
DEFAULT_MODE = "echo"  # echo | gateway | llm


class AgtcoreStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        mode = self.node.try_get_context("agentMode") or DEFAULT_MODE
        model_id = self.node.try_get_context("bedrockModelId") or DEFAULT_MODEL
        # ./bin/up prompts + waits for Transaction Search when this is true.
        enable_traces = str(self.node.try_get_context("enableGatewayTraces") or "").lower() in (
            "1",
            "true",
            "yes",
        )

        gateway, tool_fn = self._add_mcp_gateway()
        self._enable_gateway_observability(gateway, enable_traces=enable_traces)
        self._add_runtime(gateway, mode=mode, model_id=model_id, enable_traces=enable_traces)

        CfnOutput(self, "McpToolFunctionName", value=tool_fn.function_name)
        CfnOutput(
            self,
            "GatewayTracesEnabled",
            value=str(enable_traces).lower(),
            description="Pass -c enableGatewayTraces=true (bin/up waits for Transaction Search)",
        )

    def _add_mcp_gateway(self):
        tool_fn = lambda_.Function(
            self,
            "McpToolFn",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(REPO_ROOT / "lambda" / "tools")),
            timeout=Duration.seconds(30),
            memory_size=256,
            description="AgentCore Gateway tools: echo + add",
            log_group=logs.LogGroup(
                self,
                "McpToolFnLogs",
                retention=logs.RetentionDays.ONE_WEEK,
                removal_policy=RemovalPolicy.DESTROY,
            ),
        )

        # ------------------------------------------------------------------
        # INBOUND AUTH: NONE (PoC only)
        #
        # with_no_auth() makes the Gateway URL publicly callable with no
        # credentials. Fine for a short-lived demo; NOT for production.
        #
        # Authorizer type is IMMUTABLE on an existing Gateway — switching
        # IAM → NONE (or the reverse) requires replacing the resource
        # (new construct id / gateway_name), not an in-place update.
        #
        # Tighten before real use — pick one (or combine):
        #   - GatewayAuthorizer.using_aws_iam()     # SigV4 callers
        #   - GatewayAuthorizer.using_cognito(...)  # OAuth / Cognito
        #   - GatewayAuthorizer.using_custom_jwt(...)
        #   - Gateway Interceptors / policy engine / auth on the Lambda target
        # See: https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-inbound-auth.html
        # ------------------------------------------------------------------
        gateway = agentcore.Gateway(
            self,
            "McpGatewayNoAuth",  # new logical id → replace old IAM gateway
            gateway_name="agtcoreMcpGwOpen",
            description="PoC MCP Gateway (NO inbound auth — tighten before prod)",
            authorizer_configuration=agentcore.GatewayAuthorizer.with_no_auth(),
            protocol_configuration=agentcore.McpProtocolConfiguration(
                supported_versions=[agentcore.MCPProtocolVersion.MCP_2025_03_26],
                search_type=agentcore.McpGatewaySearchType.SEMANTIC,
                instructions="PoC gateway for echo and add tools",
            ),
        )

        target = gateway.add_lambda_target(
            "DemoTools",
            gateway_target_name="demo-tools",
            description="echo and add tools (same contract as local mcp/server)",
            lambda_function=tool_fn,
            tool_schema=agentcore.ToolSchema.from_inline(
                [
                    agentcore.ToolDefinition(
                        name="echo",
                        description="Echo a message back",
                        input_schema=agentcore.SchemaDefinition(
                            type=agentcore.SchemaDefinitionType.OBJECT,
                            properties={
                                "message": agentcore.SchemaDefinition(
                                    type=agentcore.SchemaDefinitionType.STRING,
                                    description="Text to echo",
                                )
                            },
                            required=["message"],
                        ),
                    ),
                    agentcore.ToolDefinition(
                        name="add",
                        description="Add two numbers",
                        input_schema=agentcore.SchemaDefinition(
                            type=agentcore.SchemaDefinitionType.OBJECT,
                            properties={
                                "a": agentcore.SchemaDefinition(
                                    type=agentcore.SchemaDefinitionType.NUMBER,
                                    description="First number",
                                ),
                                "b": agentcore.SchemaDefinition(
                                    type=agentcore.SchemaDefinitionType.NUMBER,
                                    description="Second number",
                                ),
                            },
                            required=["a", "b"],
                        ),
                    ),
                ]
            ),
        )

        # Vended log delivery + metrics (console Observability / Tracing).
        gateway.role.add_to_policy(
            iam.PolicyStatement(
                sid="AllowVendedLogDelivery",
                actions=["bedrock-agentcore:AllowVendedLogDeliveryForResource"],
                resources=["*"],
            )
        )
        gateway.role.add_to_policy(
            iam.PolicyStatement(
                sid="GatewayCloudWatchMetrics",
                actions=["cloudwatch:PutMetricData"],
                resources=["*"],
                conditions={"StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}},
            )
        )

        CfnOutput(
            self,
            "GatewayUrl",
            value=gateway.gateway_url,
            description="MCP endpoint (NO auth in this PoC — publicly reachable)",
        )
        CfnOutput(self, "GatewayId", value=gateway.gateway_id)
        CfnOutput(self, "GatewayTargetId", value=target.target_id)

        return gateway, tool_fn

    def _enable_gateway_observability(
        self, gateway: agentcore.Gateway, *, enable_traces: bool
    ) -> None:
        """APPLICATION_LOGS always; TRACES when enableGatewayTraces=true.

        TRACES require CloudWatch Transaction Search (bin/up waits for that).
        """
        app_src_name = "agtcoreGwAppLogsSrc"
        app_dst_name = "agtcoreGwAppLogsDst"

        log_group = logs.LogGroup(
            self,
            "GatewayApplicationLogs",
            log_group_name=Fn.join(
                "",
                [
                    "/aws/vendedlogs/bedrock-agentcore/gateway/APPLICATION_LOGS/",
                    gateway.gateway_id,
                ],
            ),
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )

        app_source = logs.CfnDeliverySource(
            self,
            "GatewayAppLogsSource",
            name=app_src_name,
            log_type="APPLICATION_LOGS",
            resource_arn=gateway.gateway_arn,
        )
        app_dest = logs.CfnDeliveryDestination(
            self,
            "GatewayAppLogsDestination",
            name=app_dst_name,
            delivery_destination_type="CWL",
            destination_resource_arn=log_group.log_group_arn,
        )
        app_delivery = logs.CfnDelivery(
            self,
            "GatewayAppLogsDelivery",
            delivery_source_name=app_source.name,
            delivery_destination_arn=app_dest.attr_arn,
        )
        app_delivery.add_dependency(app_source)
        app_delivery.add_dependency(app_dest)
        app_delivery.node.add_dependency(log_group)

        if enable_traces:
            xray.CfnResourcePolicy(
                self,
                "GatewayXrayDeliveryPolicy",
                policy_name="AgtcoreGatewayXrayDelivery",
                policy_document=Fn.to_json_string(
                    {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Sid": "AgentCoreGatewayTraceDelivery",
                                "Effect": "Allow",
                                "Principal": {
                                    "Service": "delivery.logs.amazonaws.com"
                                },
                                "Action": "xray:PutTraceSegments",
                                "Resource": "*",
                                "Condition": {
                                    "StringEquals": {
                                        "aws:SourceAccount": self.account
                                    },
                                    "ForAllValues:ArnLike": {
                                        "logs:LogGeneratingResourceArns": [
                                            gateway.gateway_arn
                                        ]
                                    },
                                },
                            }
                        ],
                    }
                ),
            )
            trc_source = logs.CfnDeliverySource(
                self,
                "GatewayTracesSource",
                name="agtcoreGwTracesSrc",
                log_type="TRACES",
                resource_arn=gateway.gateway_arn,
            )
            trc_dest = logs.CfnDeliveryDestination(
                self,
                "GatewayTracesDestination",
                name="agtcoreGwTracesDst",
                delivery_destination_type="XRAY",
            )
            trc_delivery = logs.CfnDelivery(
                self,
                "GatewayTracesDelivery",
                delivery_source_name=trc_source.name,
                delivery_destination_arn=trc_dest.attr_arn,
            )
            trc_delivery.add_dependency(trc_source)
            trc_delivery.add_dependency(trc_dest)

        CfnOutput(
            self,
            "GatewayApplicationLogGroup",
            value=log_group.log_group_name,
            description="Gateway APPLICATION_LOGS destination",
        )

    def _add_runtime(
        self,
        gateway: agentcore.Gateway,
        *,
        mode: str,
        model_id: str,
        enable_traces: bool,
    ) -> None:
        role = iam.Role(
            self,
            "AgentCoreExecutionRole",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            description="Execution role for AgentCore Runtime PoC",
        )

        role.add_to_policy(
            iam.PolicyStatement(
                sid="InvokeBedrockModels",
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:Converse",
                    "bedrock:ConverseStream",
                ],
                resources=["*"],
            )
        )
        # Not required while Gateway uses with_no_auth(); keep commented so it is
        # obvious what to re-enable when switching back to IAM inbound auth.
        # role.add_to_policy(
        #     iam.PolicyStatement(
        #         sid="InvokeGateway",
        #         actions=["bedrock-agentcore:InvokeGateway"],
        #         resources=["*"],
        #     )
        # )
        role.add_to_policy(
            iam.PolicyStatement(
                sid="WriteRuntimeLogs",
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                    "logs:DescribeLogStreams",
                ],
                resources=["*"],
            )
        )

        # amd64 image + platform V2 x86_64 — native build on typical EC2 hosts.
        artifact = agentcore.AgentRuntimeArtifact.from_asset(
            str(REPO_ROOT / "agent"),
            platform=ecr_assets.Platform.LINUX_AMD64,
        )

        runtime = agentcore.Runtime(
            self,
            "PyAgentRuntime",
            runtime_name="agtcorePyPoc",
            description="Python AgentCore Runtime — modes: echo | gateway | llm",
            execution_role=role,
            agent_runtime_artifact=artifact,
            protocol_configuration=agentcore.ProtocolType.HTTP,
            platform_version=agentcore.PlatformVersion.V2,
            tracing_enabled=enable_traces,
            environment_variables={
                "AGTCORE_MODE": mode,
                "BEDROCK_MODEL_ID": model_id,
                "GATEWAY_URL": gateway.gateway_url,
                "AWS_REGION": self.region,
            },
        )

        # L2 does not expose cpuConfigurations yet — escape hatch for X86_64 on V2.
        cfn_runtime = runtime.node.default_child
        cfn_runtime.add_property_override(
            "CpuConfigurations",
            [{"Architecture": "X86_64"}],
        )

        CfnOutput(
            self,
            "AgentRuntimeArn",
            value=runtime.agent_runtime_arn,
            description="Invoke with bedrock-agentcore InvokeAgentRuntime",
        )
        CfnOutput(self, "AgentRuntimeId", value=runtime.agent_runtime_id)
        CfnOutput(self, "AgentRuntimeName", value=runtime.agent_runtime_name)
        CfnOutput(self, "AgentMode", value=mode)
        CfnOutput(self, "BedrockModelId", value=model_id)
