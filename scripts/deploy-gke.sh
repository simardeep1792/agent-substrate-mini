#!/usr/bin/env bash
set -euo pipefail

: "${PROJECT_ID:=edip-aurora-fgc}"
: "${REGION:=us-central1}"
: "${REPOSITORY:=agent-substrate-mini}"
: "${SNAPSHOT_BUCKET:=${PROJECT_ID}-agent-substrate-mini-snapshots}"

IMAGE_BASE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}"

kubectl apply -k k8s
kubectl -n agent-substrate-mini set image statefulset/agent-worker worker="${IMAGE_BASE}/backend:latest"
kubectl -n agent-substrate-mini set image deployment/gateway gateway="${IMAGE_BASE}/backend:latest"
kubectl -n agent-substrate-mini set image deployment/frontend frontend="${IMAGE_BASE}/frontend:latest"
kubectl -n agent-substrate-mini set env deployment/gateway SNAPSHOT_BUCKET="${SNAPSHOT_BUCKET}"
kubectl -n agent-substrate-mini rollout status statefulset/agent-worker
kubectl -n agent-substrate-mini rollout status deployment/gateway
kubectl -n agent-substrate-mini rollout status deployment/frontend
