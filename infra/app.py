#!/usr/bin/env python3
import os

import aws_cdk as cdk

from agtcore_stack import AgtcoreStack


app = cdk.App()

env = None
account = os.environ.get("CDK_DEFAULT_ACCOUNT")
region = os.environ.get("CDK_DEFAULT_REGION")
if account and region:
    env = cdk.Environment(account=account, region=region)

AgtcoreStack(
    app,
    "AgtcoreStack",
    env=env,
    description="PoC: AgentCore Gateway + Runtime (echo | gateway | llm modes)",
)

app.synth()
