#!/usr/bin/env bash
# Build the MedScan backend image (website API + MCP server), push it to Amazon
# ECR, and run it on AWS Lambda behind a public HTTPS Function URL. Safe to re-run: every step creates what
# is missing and updates what exists.
#
# Needs: AWS CLI v2 with credentials, Docker, git, python3.
# Used by .github/workflows/deploy-aws.yml; also works from a laptop.
#
# Settings (environment variables, all optional):
#   AWS_REGION          default: your CLI's region, else ap-south-1 (Mumbai)
#   WITH_OCR            1 (default) = include photo OCR; 0 = smaller, faster image
#   MEDSCAN_API_KEYS    client:sha256 list; default: read deploy/aws/api_keys.txt
#   SUPABASE_URL, SUPABASE_SERVICE_KEY   required: the website API's database
#   CORS_ORIGINS        the website's address(es), comma separated; default *
#   FUNCTION_NAME       default medscan-api
#   ECR_REPO            default medscan-api
#   LAMBDA_ROLE_NAME    default medscan-api-lambda
#   MEMORY / TIMEOUT    default 3008 MB (1024 without OCR) / 60 s
#   RESERVED_CONCURRENCY  cap on parallel instances (cost ceiling); unset = no cap

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region 2>/dev/null || true)}}"
REGION="${REGION:-ap-south-1}"
export AWS_REGION="$REGION" AWS_DEFAULT_REGION="$REGION" AWS_PAGER=""
FUNCTION_NAME="${FUNCTION_NAME:-medscan-api}"
REPO="${ECR_REPO:-medscan-api}"
ROLE_NAME="${LAMBDA_ROLE_NAME:-medscan-api-lambda}"
WITH_OCR="${WITH_OCR:-1}"
if [ "$WITH_OCR" = "1" ]; then MEMORY="${MEMORY:-3008}"; else MEMORY="${MEMORY:-1024}"; fi
TIMEOUT="${TIMEOUT:-60}"
LOG_RETENTION_DAYS="${LOG_RETENTION_DAYS:-400}"   # >1 year of usage logs for invoicing

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()  { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

for cmd in aws docker python3 curl; do
  command -v "$cmd" >/dev/null || die "$cmd is not installed."
done

if [ -z "${MEDSCAN_API_KEYS:-}" ] && [ -f "$ROOT/deploy/aws/api_keys.txt" ]; then
  MEDSCAN_API_KEYS="$(grep -Ev '^[[:space:]]*(#|$)' "$ROOT/deploy/aws/api_keys.txt" | paste -sd, -)"
fi
[ -n "${MEDSCAN_API_KEYS:-}" ] || die "No API keys. Run: python3 backend/scripts/manage_keys.py new <client-id>"
[ -n "${SUPABASE_URL:-}" ] || die "SUPABASE_URL is not set."
[ -n "${SUPABASE_SERVICE_KEY:-}" ] || die "SUPABASE_SERVICE_KEY is not set."
CORS_ORIGINS="${CORS_ORIGINS:-*}"
export MEDSCAN_API_KEYS WITH_OCR SUPABASE_URL SUPABASE_SERVICE_KEY CORS_ORIGINS

step "AWS account"
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
REGISTRY="$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com"
TAG="$(git -C "$ROOT" rev-parse --short=12 HEAD 2>/dev/null || echo manual)-$(date -u +%Y%m%d%H%M%S)"
IMAGE="$REGISTRY/$REPO:$TAG"
echo "account $ACCOUNT_ID, region $REGION, image tag $TAG, OCR=$WITH_OCR"

step "ECR repository $REPO"
if ! aws ecr describe-repositories --repository-names "$REPO" >/dev/null 2>&1; then
  aws ecr create-repository --repository-name "$REPO" \
    --image-scanning-configuration scanOnPush=true >/dev/null
  aws ecr put-lifecycle-policy --repository-name "$REPO" --lifecycle-policy-text \
    '{"rules":[{"rulePriority":1,"description":"keep the last 3 images","selection":{"tagStatus":"any","countType":"imageCountMoreThan","countNumber":3},"action":{"type":"expire"}}]}' >/dev/null
  echo "created"
else
  echo "exists"
fi

step "Build and push image"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null
# --provenance=false: Lambda rejects the multi-manifest images buildx makes by default.
docker build --platform linux/amd64 --provenance=false \
  -f "$ROOT/backend/Dockerfile" --build-arg WITH_OCR="$WITH_OCR" \
  -t "$IMAGE" "$ROOT/backend"
docker push "$IMAGE"

step "Lambda execution role $ROLE_NAME"
ROLE_ARN="$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text 2>/dev/null || true)"
if [ -z "$ROLE_ARN" ] || [ "$ROLE_ARN" = "None" ]; then
  ROLE_ARN="$(aws iam create-role --role-name "$ROLE_NAME" --query Role.Arn --output text \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}')"
  aws iam attach-role-policy --role-name "$ROLE_NAME" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  echo "created; waiting 15 s for IAM to propagate"
  sleep "${IAM_WAIT:-15}"
else
  echo "exists"
fi

step "Log group (retention $LOG_RETENTION_DAYS days)"
LOG_GROUP="/aws/lambda/$FUNCTION_NAME"
aws logs create-log-group --log-group-name "$LOG_GROUP" 2>/dev/null || true
aws logs put-retention-policy --log-group-name "$LOG_GROUP" --retention-in-days "$LOG_RETENTION_DAYS"

ENV_JSON="$(python3 -c 'import json, os; print(json.dumps({"Variables": {
    "MEDSCAN_API_KEYS": os.environ["MEDSCAN_API_KEYS"],
    "MEDSCAN_ENABLE_OCR": os.environ["WITH_OCR"],
    "SUPABASE_URL": os.environ["SUPABASE_URL"],
    "SUPABASE_SERVICE_KEY": os.environ["SUPABASE_SERVICE_KEY"],
    "CORS_ORIGINS": os.environ["CORS_ORIGINS"]}}))')"

step "Lambda function $FUNCTION_NAME"
if aws lambda get-function --function-name "$FUNCTION_NAME" >/dev/null 2>&1; then
  aws lambda update-function-code --function-name "$FUNCTION_NAME" --image-uri "$IMAGE" >/dev/null
  aws lambda wait function-updated-v2 --function-name "$FUNCTION_NAME"
  aws lambda update-function-configuration --function-name "$FUNCTION_NAME" \
    --memory-size "$MEMORY" --timeout "$TIMEOUT" --environment "$ENV_JSON" >/dev/null
  aws lambda wait function-updated-v2 --function-name "$FUNCTION_NAME"
  echo "updated"
else
  aws lambda create-function --function-name "$FUNCTION_NAME" --package-type Image \
    --code ImageUri="$IMAGE" --role "$ROLE_ARN" --architectures x86_64 \
    --memory-size "$MEMORY" --timeout "$TIMEOUT" --environment "$ENV_JSON" \
    --description "MedScan website API + MCP server" >/dev/null
  aws lambda wait function-active-v2 --function-name "$FUNCTION_NAME"
  echo "created"
fi

if [ -n "${RESERVED_CONCURRENCY:-}" ]; then
  aws lambda put-function-concurrency --function-name "$FUNCTION_NAME" \
    --reserved-concurrent-executions "$RESERVED_CONCURRENCY" >/dev/null
fi

step "Public HTTPS Function URL"
URL="$(aws lambda get-function-url-config --function-name "$FUNCTION_NAME" --query FunctionUrl --output text 2>/dev/null || true)"
if [ -z "$URL" ] || [ "$URL" = "None" ]; then
  URL="$(aws lambda create-function-url-config --function-name "$FUNCTION_NAME" \
    --auth-type NONE --invoke-mode BUFFERED --query FunctionUrl --output text)"
fi
# The URL is public; the app itself rejects requests without a valid API key.
# Since Oct 2025 a NONE-auth URL needs both permissions below.
POLICY="$(aws lambda get-policy --function-name "$FUNCTION_NAME" --query Policy --output text 2>/dev/null || true)"
if ! grep -q '"Sid":"MedScanPublicUrl"' <<<"$POLICY"; then
  aws lambda add-permission --function-name "$FUNCTION_NAME" --statement-id MedScanPublicUrl \
    --action lambda:InvokeFunctionUrl --principal '*' --function-url-auth-type NONE >/dev/null
fi
if ! grep -q '"Sid":"MedScanPublicInvoke"' <<<"$POLICY"; then
  aws lambda add-permission --function-name "$FUNCTION_NAME" --statement-id MedScanPublicInvoke \
    --action lambda:InvokeFunction --principal '*' --invoked-via-function-url >/dev/null
fi

step "Smoke test"
URL="${URL%/}"
for _ in $(seq 1 12); do
  if curl -sf "$URL/health" >/tmp/medscan-health.json; then break; fi
  sleep 5
done
cat /tmp/medscan-health.json 2>/dev/null || die "Health check failed: $URL/health"
STATUS="$(curl -s -o /dev/null -w '%{http_code}' -X POST "$URL/mcp")"
[ "$STATUS" = "401" ] || die "Expected 401 without an API key, got $STATUS"
echo
echo "Unauthenticated request correctly rejected (401)."
curl -sf "$URL/" >/dev/null || die "Website API health check failed: $URL/"
echo "Website API answers on $URL/"

printf '\n\033[1mDeployed.\033[0m\n  Website API (VITE_API_URL):  %s\n  MCP endpoint (for agents):   %s/mcp\n  REST API for agents:         %s/v1/tools\n' "$URL" "$URL" "$URL"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  printf '### MedScan deployed\n\n- Website API (set as VITE_API_URL in Amplify): `%s`\n- MCP endpoint for agents: `%s/mcp`\n- REST API for agents: `%s/v1/tools`\n- Image: `%s`\n' \
    "$URL" "$URL" "$URL" "$TAG" >> "$GITHUB_STEP_SUMMARY"
fi
