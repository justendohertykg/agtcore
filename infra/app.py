#!/usr/bin/env python3
"""CDK app entry.

- ./bin/up (default): passes githubConnectionArn → AgtcorePipelineStack
  (self-mutating pipeline; Deploy stage owns AgtcoreStack).
- ./bin/up --app-only: no connection → AgtcoreStack only.
"""

from __future__ import annotations

import os

import aws_cdk as cdk

from agtcore_stack import AgtcoreStack
from pipeline_stack import AgtcorePipelineStack


app = cdk.App()

env = None
account = os.environ.get("CDK_DEFAULT_ACCOUNT")
region = os.environ.get("CDK_DEFAULT_REGION")
if account and region:
    env = cdk.Environment(account=account, region=region)

connection_arn = app.node.try_get_context("githubConnectionArn") or os.environ.get(
    "GITHUB_CONNECTION_ARN"
)

if connection_arn:
    AgtcorePipelineStack(
        app,
        "AgtcorePipelineStack",
        connection_arn=str(connection_arn),
        env=env,
        description="Self-mutating CodePipeline → AgtcoreStack (discovered agents)",
    )
else:
    AgtcoreStack(
        app,
        "AgtcoreStack",
        env=env,
        description=(
            "PoC: AgentCore Gateway + PoC Runtime + discovered src/agents Runtimes"
        ),
    )

app.synth()
