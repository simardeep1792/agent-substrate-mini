#!/usr/bin/env bash
set -euo pipefail

: "${PROJECT_ID:=edip-aurora-fgc}"
: "${REGION:=us-central1}"
: "${REPOSITORY:=agent-substrate-mini}"

IMAGE_BASE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}"

gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
docker build -t "${IMAGE_BASE}/backend:latest" ./backend
docker build -t "${IMAGE_BASE}/frontend:latest" ./frontend
docker push "${IMAGE_BASE}/backend:latest"
docker push "${IMAGE_BASE}/frontend:latest"
