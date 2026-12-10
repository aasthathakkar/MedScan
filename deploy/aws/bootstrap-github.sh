#!/usr/bin/env bash
# One-time AWS setup so GitHub Actions can deploy MedScan without any stored
# AWS passwords. Run it once in AWS CloudShell (or anywhere with admin AWS
# credentials):
#
#   git clone https://github.com/aasthathakkar/MedScan.git && cd MedScan
#   bash deploy/aws/bootstrap-github.sh
#
# It creates:
#   - GitHub's OIDC identity provider in IAM (if missing)
#   - role medscan-github-deploy, assumable ONLY by workflows on the main
#     branch of the repo below, allowed ONLY to deploy medscan-api
#   - the ECR repository and Lambda execution role the deploy uses
#   - two API keys (owner, agensi) unless deploy/aws/api_keys.txt exists
# and prints the three values to paste into GitHub.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GITHUB_REPO="${GITHUB_REPO:-aasthathakkar/MedScan}"
BRANCH="${BRANCH:-main}"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region 2>/dev/null || true)}}"
REGION="${REGION:-ap-south-1}"
export AWS_REGION="$REGION" AWS_DEFAULT_REGION="$REGION" AWS_PAGER=""
FUNCTION_NAME="${FUNCTION_NAME:-medscan-api}"
REPO="${ECR_REPO:-medscan-api}"
LAMBDA_ROLE="${LAMBDA_ROLE_NAME:-medscan-api-lambda}"
DEPLOY_ROLE="${DEPLOY_ROLE_NAME:-medscan-github-deploy}"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
OIDC_ARN="arn:aws:iam::$ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
echo "account $ACCOUNT_ID, region $REGION, repo $GITHUB_REPO ($BRANCH)"

step "GitHub OIDC provider"
if aws iam get-open-id-connect-provider --open-id-connect-provider-arn "$OIDC_ARN" >/dev/null 2>&1; then
  echo "exists"
else
  aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com \
    --client-id-list sts.amazonaws.com \
    --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1 1c58a3a8518e8759bf075b76b750d4f2df264fcd >/dev/null
  echo "created"
fi

step "ECR repository $REPO"
aws ecr describe-repositories --repository-names "$REPO" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "$REPO" --image-scanning-configuration scanOnPush=true >/dev/null
aws ecr put-lifecycle-policy --repository-name "$REPO" --lifecycle-policy-text \
  '{"rules":[{"rulePriority":1,"description":"keep the last 3 images","selection":{"tagStatus":"any","countType":"imageCountMoreThan","countNumber":3},"action":{"type":"expire"}}]}' >/dev/null
echo "ok"

step "Lambda execution role $LAMBDA_ROLE"
if ! aws iam get-role --role-name "$LAMBDA_ROLE" >/dev/null 2>&1; then
  aws iam create-role --role-name "$LAMBDA_ROLE" >/dev/null \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
  aws iam attach-role-policy --role-name "$LAMBDA_ROLE" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
fi
echo "ok"

step "Deploy role $DEPLOY_ROLE (GitHub Actions)"
TRUST="$(cat <<JSON
{"Version":"2012-10-17","Statement":[{"Effect":"Allow",
 "Principal":{"Federated":"$OIDC_ARN"},
 "Action":"sts:AssumeRoleWithWebIdentity",
 "Condition":{
   "StringEquals":{"token.actions.githubusercontent.com:aud":"sts.amazonaws.com",
                   "token.actions.githubusercontent.com:sub":"repo:$GITHUB_REPO:ref:refs/heads/$BRANCH"}}}]}
JSON
)"
PERMS="$(cat <<JSON
{"Version":"2012-10-17","Statement":[
 {"Sid":"EcrLogin","Effect":"Allow","Action":"ecr:GetAuthorizationToken","Resource":"*"},
 {"Sid":"EcrPush","Effect":"Allow","Action":[
   "ecr:DescribeRepositories","ecr:BatchCheckLayerAvailability","ecr:InitiateLayerUpload",
   "ecr:UploadLayerPart","ecr:CompleteLayerUpload","ecr:PutImage","ecr:BatchGetImage",
   "ecr:GetDownloadUrlForLayer","ecr:SetRepositoryPolicy","ecr:GetRepositoryPolicy"],
  "Resource":"arn:aws:ecr:$REGION:$ACCOUNT_ID:repository/$REPO"},
 {"Sid":"Lambda","Effect":"Allow","Action":[
   "lambda:GetFunction","lambda:CreateFunction","lambda:UpdateFunctionCode",
   "lambda:UpdateFunctionConfiguration","lambda:GetFunctionConfiguration",
   "lambda:GetFunctionUrlConfig","lambda:CreateFunctionUrlConfig","lambda:GetPolicy",
   "lambda:AddPermission","lambda:PutFunctionConcurrency"],
  "Resource":"arn:aws:lambda:$REGION:$ACCOUNT_ID:function:$FUNCTION_NAME"},
 {"Sid":"PassLambdaRole","Effect":"Allow","Action":["iam:GetRole","iam:PassRole"],
  "Resource":"arn:aws:iam::$ACCOUNT_ID:role/$LAMBDA_ROLE"},
 {"Sid":"Logs","Effect":"Allow","Action":["logs:CreateLogGroup","logs:PutRetentionPolicy"],
  "Resource":"arn:aws:logs:$REGION:$ACCOUNT_ID:log-group:/aws/lambda/$FUNCTION_NAME*"}]}
JSON
)"
if aws iam get-role --role-name "$DEPLOY_ROLE" >/dev/null 2>&1; then
  aws iam update-assume-role-policy --role-name "$DEPLOY_ROLE" --policy-document "$TRUST"
else
  aws iam create-role --role-name "$DEPLOY_ROLE" --assume-role-policy-document "$TRUST" \
    --description "GitHub Actions deploy for $GITHUB_REPO" >/dev/null
fi
aws iam put-role-policy --role-name "$DEPLOY_ROLE" --policy-name medscan-deploy --policy-document "$PERMS"
DEPLOY_ROLE_ARN="$(aws iam get-role --role-name "$DEPLOY_ROLE" --query Role.Arn --output text)"
echo "ok"

step "API keys"
KEYS_FILE="$ROOT/deploy/aws/api_keys.txt"
if [ ! -s "$KEYS_FILE" ]; then
  python3 "$ROOT/backend/scripts/manage_keys.py" new owner
  python3 "$ROOT/backend/scripts/manage_keys.py" new agensi
else
  echo "Using existing $KEYS_FILE"
fi
KEY_HASHES="$(grep -Ev '^[[:space:]]*(#|$)' "$KEYS_FILE" | paste -sd, -)"

cat <<EOF

=====================================================================
Done. In GitHub open $GITHUB_REPO -> Settings -> Secrets and variables
-> Actions, and add these four secrets:

  AWS_DEPLOY_ROLE_ARN   = $DEPLOY_ROLE_ARN
  MEDSCAN_API_KEYS      = $KEY_HASHES
  SUPABASE_URL          = (same as in backend/.env)
  SUPABASE_SERVICE_KEY  = (same as in backend/.env)

and, on the Variables tab, this variable:

  AWS_REGION            = $REGION

Then: Actions tab -> "Deploy to AWS" -> Run workflow.
Save the two msk_... keys printed above in a password manager: they are
not stored anywhere in readable form and cannot be shown again.
=====================================================================
EOF
