"""CDK Pipelines: self-mutating CodePipeline → deploy AgtcoreStack from GitHub main."""

from __future__ import annotations

import aws_cdk as cdk
from aws_cdk import (
    CfnOutput,
    Environment,
    Stack,
    Stage,
    aws_codebuild as codebuild,
    pipelines,
)
from constructs import Construct

from agtcore_stack import AgtcoreStack

GITHUB_OWNER = "justendohertykg"
GITHUB_REPO = "agtcore"
GITHUB_BRANCH = "main"


class AgtcoreDeployStage(Stage):
    """App stage so CDK Pipelines can deploy AgtcoreStack (stable stack_name)."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        env: Environment | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, env=env, **kwargs)
        AgtcoreStack(
            self,
            "AgtcoreStack",
            stack_name="AgtcoreStack",
            env=env,
            description=(
                "PoC: AgentCore Gateway + PoC Runtime + discovered src/agents Runtimes"
            ),
        )


class AgtcorePipelineStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        connection_arn: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        if not connection_arn.startswith("arn:aws:codestar-connections:"):
            raise ValueError(
                "githubConnectionArn must be a CodeStar Connections ARN "
                "(create in console, then ./bin/up --list-connections)"
            )

        source = pipelines.CodePipelineSource.connection(
            f"{GITHUB_OWNER}/{GITHUB_REPO}",
            GITHUB_BRANCH,
            connection_arn=connection_arn,
        )

        synth = pipelines.CodeBuildStep(
            "Synth",
            input=source,
            primary_output_directory="infra/cdk.out",
            build_environment=codebuild.BuildEnvironment(
                build_image=codebuild.LinuxBuildImage.STANDARD_7_0,
                privileged=True,
                compute_type=codebuild.ComputeType.LARGE,
            ),
            env={
                "GITHUB_CONNECTION_ARN": connection_arn,
                "CDK_DEFAULT_ACCOUNT": self.account,
                "CDK_DEFAULT_REGION": self.region,
            },
            commands=[
                "npm install -g aws-cdk@2",
                "python3 -m pip install -U pip",
                "python3 -m pip install -r infra/requirements.txt",
                (
                    "cd infra && cdk synth "
                    "-c githubConnectionArn=$GITHUB_CONNECTION_ARN"
                ),
            ],
        )

        pipeline = pipelines.CodePipeline(
            self,
            "Pipeline",
            pipeline_name="agtcore-main",
            synth=synth,
            self_mutation=True,
            docker_enabled_for_synth=True,
            docker_enabled_for_self_mutation=True,
            code_build_defaults=pipelines.CodeBuildOptions(
                build_environment=codebuild.BuildEnvironment(
                    privileged=True,
                    compute_type=codebuild.ComputeType.LARGE,
                ),
            ),
        )

        pipeline.add_stage(
            AgtcoreDeployStage(
                self,
                "Deploy",
                env=cdk.Environment(account=self.account, region=self.region),
            )
        )

        CfnOutput(self, "PipelineName", value="agtcore-main")
        CfnOutput(self, "GitHubConnectionArn", value=connection_arn)
        CfnOutput(
            self,
            "GitHubSource",
            value=f"{GITHUB_OWNER}/{GITHUB_REPO}@{GITHUB_BRANCH}",
        )
        CfnOutput(
            self,
            "SelfMutation",
            value="enabled",
            description="CDK Pipelines updates this stack on infra changes",
        )
