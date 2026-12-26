#!/usr/bin/env bash
# Shared helpers for agtcore bin scripts.
#
# Run these on the EC2 host (Docker, Python, ~/.aws/rnduser).
# Do not expect them to work from a laptop mount of this tree.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INFRA="$ROOT/infra"
cd "$ROOT"

export AWS_PROFILE="${AWS_PROFILE:-rnduser}"

if [[ -d "${HOME:-}/.aws" ]]; then
  :
elif [[ -d "$(cd "$ROOT/.." && pwd)/.aws" ]]; then
  _aws_dir="$(cd "$ROOT/.." && pwd)/.aws"
  export AWS_CONFIG_FILE="${AWS_CONFIG_FILE:-$_aws_dir/config}"
  export AWS_SHARED_CREDENTIALS_FILE="${AWS_SHARED_CREDENTIALS_FILE:-$_aws_dir/credentials}"
  unset _aws_dir
fi

if [[ -z "${AWS_REGION:-}" && -z "${AWS_DEFAULT_REGION:-}" ]]; then
  _region="$(aws configure get region 2>/dev/null || true)"
  export AWS_REGION="${_region:-eu-west-1}"
  export AWS_DEFAULT_REGION="$AWS_REGION"
  unset _region
else
  export AWS_REGION="${AWS_REGION:-$AWS_DEFAULT_REGION}"
  export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-$AWS_REGION}"
fi

export CDK_DEFAULT_ACCOUNT="${CDK_DEFAULT_ACCOUNT:-}"
export CDK_DEFAULT_REGION="${CDK_DEFAULT_REGION:-$AWS_REGION}"
export DOCKER_BUILDKIT="${DOCKER_BUILDKIT:-1}"

VENV="$INFRA/.venv"
# aws-cdk-lib >= 2.256 (AgentCore) needs Python >= 3.10
PYTHON_MIN="3.10"

log()  { printf '==> %s\n' "$*"; }
warn() { printf 'warn: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

_python_version_ok() {
  local bin="$1"
  "$bin" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null
}

find_python() {
  local candidate
  if [[ -n "${PYTHON:-}" ]]; then
    command -v "$PYTHON" >/dev/null 2>&1 || die "PYTHON=$PYTHON not found"
    _python_version_ok "$PYTHON" || die "PYTHON=$PYTHON is older than $PYTHON_MIN (needed for aws-cdk-lib / AgentCore)"
    printf '%s\n' "$PYTHON"
    return 0
  fi

  for candidate in python3.13 python3.12 python3.11 python3.10; do
    if command -v "$candidate" >/dev/null 2>&1 && _python_version_ok "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done

  if command -v python3 >/dev/null 2>&1 && _python_version_ok python3; then
    printf '%s\n' "python3"
    return 0
  fi

  local have
  have="$(python3 --version 2>/dev/null || echo 'python3 not found')"
  cat >&2 <<EOF
error: need Python >= $PYTHON_MIN for aws-cdk-lib (AgentCore CDK constructs).
       found: $have

Install on Amazon Linux 2023:
  sudo dnf install -y python3.12 python3.12-pip

Then re-run:
  rm -rf infra/.venv && ./bin/up

Or point at an existing binary:
  PYTHON=/path/to/python3.12 ./bin/up
EOF
  exit 1
}

ensure_venv() {
  local py
  py="$(find_python)"
  log "using $py ($("$py" --version 2>&1))"

  # Recreate venv if missing, wrong Python, or broken (e.g. interrupted create).
  if [[ -d "$VENV" ]]; then
    if [[ ! -x "$VENV/bin/python" ]] || ! _python_version_ok "$VENV/bin/python"; then
      warn "removing infra/.venv (needs Python >= $PYTHON_MIN)"
      rm -rf "$VENV"
    elif ! "$VENV/bin/python" -c 'import pip' 2>/dev/null; then
      warn "removing broken infra/.venv (pip missing — recreate)"
      rm -rf "$VENV"
    fi
  fi

  if [[ ! -d "$VENV" ]]; then
    log "creating Python venv at infra/.venv with $py"
    "$py" -m venv "$VENV"
  fi
  # shellcheck disable=SC1091
  source "$VENV/bin/activate"
  python -m pip install -q --upgrade pip
  python -m pip install -q -r "$INFRA/requirements.txt"
}

cdk() {
  ensure_venv
  [[ -f "$INFRA/cdk.json" ]] || die "missing $INFRA/cdk.json"
  (
    cd "$INFRA"
    if command -v cdk >/dev/null 2>&1; then
      command cdk "$@"
    else
      require_cmd npx
      npx --yes aws-cdk@2 "$@"
    fi
  )
}

check_prereqs() {
  require_cmd docker
  require_cmd aws
  find_python >/dev/null

  if ! docker info >/dev/null 2>&1; then
    die "Docker is not running (needed to build the Runtime image)"
  fi

  local identity account arn py
  if ! identity="$(aws sts get-caller-identity --output json 2>&1)"; then
    die "AWS profile '$AWS_PROFILE' failed: $identity"
  fi

  py="$(find_python)"
  account="$(printf '%s' "$identity" | "$py" -c 'import json,sys; print(json.load(sys.stdin)["Account"])')"
  arn="$(printf '%s' "$identity" | "$py" -c 'import json,sys; print(json.load(sys.stdin)["Arn"])')"

  export CDK_DEFAULT_ACCOUNT="${CDK_DEFAULT_ACCOUNT:-$account}"
  log "AWS profile=$AWS_PROFILE region=$AWS_REGION account=$account"
  log "identity=$arn"
}

print_outputs() {
  local stack="${1:-AgtcoreStack}"
  log "stack outputs ($stack)"
  aws cloudformation describe-stacks \
    --stack-name "$stack" \
    --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' \
    --output table 2>/dev/null || warn "could not read CloudFormation outputs"
}

# True when CDK args request Gateway/Runtime TRACES.
wants_gateway_traces() {
  local a
  for a in "$@"; do
    case "$a" in
      *enableGatewayTraces=true*|*enableGatewayTraces=1*|*enableGatewayTraces=yes*)
        return 0
        ;;
    esac
  done
  return 1
}

transaction_search_ready() {
  local dest status
  dest="$(aws xray get-trace-segment-destination \
    --query 'Destination' --output text 2>/dev/null || true)"
  status="$(aws xray get-trace-segment-destination \
    --query 'Status' --output text 2>/dev/null || true)"
  [[ "$dest" == "CloudWatchLogs" && "$status" != "PENDING" && "$status" != "UPDATING" ]]
}

# Prompt + poll until CloudWatch Transaction Search is enabled (needed for TRACES).
ensure_transaction_search() {
  local console_url waited=0 interval=10 max_wait=900
  console_url="https://${AWS_REGION}.console.aws.amazon.com/cloudwatch/home?region=${AWS_REGION}#application-signals:transaction-search"

  if transaction_search_ready; then
    log "CloudWatch Transaction Search already enabled (X-Ray → CloudWatchLogs)"
    return 0
  fi

  cat <<EOF

Gateway/Runtime TRACES need CloudWatch Transaction Search (account-level).

  1. Open: $console_url
  2. Choose Enable Transaction Search
  3. Check "ingest spans as structured logs" if shown, then Save

This script will poll every ${interval}s (up to $((max_wait / 60)) min) until it is ACTIVE.
Press Enter when you have opened the console (or if you already enabled it)...
EOF
  read -r _

  while ! transaction_search_ready; do
    if [[ "$waited" -ge "$max_wait" ]]; then
      die "timed out waiting for Transaction Search. Enable it in the console, then re-run ./bin/up -c enableGatewayTraces=true"
    fi
    dest="$(aws xray get-trace-segment-destination --query 'Destination' --output text 2>/dev/null || echo '?')"
    status="$(aws xray get-trace-segment-destination --query 'Status' --output text 2>/dev/null || echo '?')"
    log "waiting for Transaction Search... Destination=$dest Status=$status (${waited}s)"
    sleep "$interval"
    waited=$((waited + interval))
  done

  log "Transaction Search ready — continuing deploy"
}

# --- CodeStar Connections (GitHub → CodePipeline) ---

console_connections_url() {
  printf 'https://%s.console.aws.amazon.com/codesuite/settings/connections?region=%s\n' \
    "$AWS_REGION" "$AWS_REGION"
}

list_connections() {
  aws codestar-connections list-connections \
    --provider-type GitHub \
    --query 'Connections[?ConnectionStatus==`AVAILABLE`].[ConnectionName,ConnectionArn]' \
    --output table
}

available_connection_arns() {
  aws codestar-connections list-connections \
    --provider-type GitHub \
    --query 'Connections[?ConnectionStatus==`AVAILABLE`].ConnectionArn' \
    --output text 2>/dev/null || true
}

# Resolve CodeStar connection ARN.
# Prefers $1 if non-empty, else GITHUB_CONNECTION_ARN, else unique AVAILABLE, else prompt.
resolve_connection_arn() {
  local preferred="${1:-${GITHUB_CONNECTION_ARN:-}}"
  if [[ -n "$preferred" ]]; then
    printf '%s\n' "$preferred"
    return 0
  fi

  local arns
  arns="$(available_connection_arns | tr '\t' '\n' | sed '/^$/d')"
  if [[ -z "$arns" ]]; then
    cat >&2 <<EOF
error: no AVAILABLE GitHub CodeStar connections in $AWS_REGION.

Create one in the console, authorize the GitHub App for justendohertykg/agtcore,
wait until status is AVAILABLE, then re-run:

  $(console_connections_url)

  ./bin/up --list-connections
  ./bin/up --skip-bootstrap
EOF
    return 1
  fi

  local count
  count="$(printf '%s\n' "$arns" | wc -l | tr -d ' ')"
  if [[ "$count" -eq 1 ]]; then
    printf '%s\n' "$arns"
    return 0
  fi

  log "multiple AVAILABLE connections — pick one:"
  list_connections >&2
  local choice
  printf 'Paste connection ARN: ' >&2
  read -r choice
  [[ -n "$choice" ]] || die "no ARN entered"
  printf '%s\n' "$choice"
}
