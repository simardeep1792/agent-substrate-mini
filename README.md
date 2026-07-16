# Agent Substrate Mini

GKE-first proof of concept inspired by the Agent Sandbox / Agent Substrate model: Kubernetes provisions a small warm worker pool while a separate runtime schedules many logical AI-agent sessions, hibernates idle sessions, restores snapshots, and routes requests without creating one Pod per agent.

## What This Demonstrates

- Many logical agent sessions on a few warm worker Pods.
- Session hibernation after idle timeout.
- Snapshot/restore of agent memory and chat history.
- Wake-on-message routing through a gateway scheduler.
- Dashboard for sessions, workers, oversubscription, and wake latency.
- GKE deployment assets using Redis plus optional GCS snapshots.
- GKE Workload Identity binding for gateway access to the snapshot bucket.

## Architecture

```text
Browser UI
  |
  v
Frontend nginx /api proxy
  |
  v
FastAPI Gateway / Scheduler
  |
  +-- Redis Session Registry
  +-- GCS or Redis Snapshot Store
  |
  v
Warm Worker StatefulSet
  |
  v
Logical Agent Sessions
```

## Local Development

```bash
docker compose up --build
```

Open `http://localhost:38080`. The gateway is private to Docker Compose and is available through the UI proxy at `/api`.

## GKE Quick Start

Set variables:

```bash
export PROJECT_ID=edip-aurora-fgc
export REGION=us-central1
export CLUSTER=agent-substrate-mini
export REPOSITORY=agent-substrate-mini
export SNAPSHOT_BUCKET=${PROJECT_ID}-agent-substrate-mini-snapshots
```

Create infrastructure:

```bash
./scripts/gcp-bootstrap.sh
```

Build and push images:

```bash
./scripts/build-and-push.sh
```

Deploy:

```bash
./scripts/deploy-gke.sh
```

Port-forward the UI:

```bash
kubectl -n agent-substrate-mini port-forward svc/frontend 8080:80
```

Open `http://localhost:8080`.

## GitHub

This repo includes `.github/workflows/build.yml` to build and push images to Artifact Registry. Configure these GitHub repository variables:

- `GCP_PROJECT_ID`
- `GCP_REGION`
- `ARTIFACT_REPOSITORY`

Configure Workload Identity Federation secrets/variables if you want GitHub Actions to push to GCP:

- `GCP_WORKLOAD_IDENTITY_PROVIDER`
- `GCP_SERVICE_ACCOUNT`

## POC Success Criteria

- Create 1,000 logical sessions.
- Run with 3 worker Pods.
- Most sessions become hibernated after idle timeout.
- A hibernated session wakes on message.
- Memory survives hibernation.
- UI shows worker assignment and wake latency.
- No new Kubernetes Pod is created per logical agent.
