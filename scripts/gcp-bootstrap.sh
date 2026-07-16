#!/usr/bin/env bash
set -euo pipefail

: "${PROJECT_ID:=edip-aurora-fgc}"
: "${REGION:=us-central1}"
: "${CLUSTER:=agent-substrate-mini}"
: "${REPOSITORY:=agent-substrate-mini}"
: "${SNAPSHOT_BUCKET:=${PROJECT_ID}-agent-substrate-mini-snapshots}"
: "${GCP_SERVICE_ACCOUNT:=agent-substrate-mini}"

gcloud config set project "${PROJECT_ID}"
gcloud services enable container.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com storage.googleapis.com

gcloud artifacts repositories describe "${REPOSITORY}" --location "${REGION}" >/dev/null 2>&1 || \
  gcloud artifacts repositories create "${REPOSITORY}" --repository-format=docker --location "${REGION}"

gsutil ls -b "gs://${SNAPSHOT_BUCKET}" >/dev/null 2>&1 || \
  gsutil mb -p "${PROJECT_ID}" -l "${REGION}" "gs://${SNAPSHOT_BUCKET}"

gcloud iam service-accounts describe "${GCP_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "${GCP_SERVICE_ACCOUNT}" --display-name "Agent Substrate Mini gateway"

gsutil iam ch \
  "serviceAccount:${GCP_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com:roles/storage.objectAdmin" \
  "gs://${SNAPSHOT_BUCKET}"

gcloud iam service-accounts add-iam-policy-binding \
  "${GCP_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role roles/iam.workloadIdentityUser \
  --member "serviceAccount:${PROJECT_ID}.svc.id.goog[agent-substrate-mini/gateway]"

gcloud container clusters describe "${CLUSTER}" --region "${REGION}" >/dev/null 2>&1 || \
  gcloud container clusters create-auto "${CLUSTER}" --region "${REGION}"

gcloud container clusters get-credentials "${CLUSTER}" --region "${REGION}" --project "${PROJECT_ID}"
