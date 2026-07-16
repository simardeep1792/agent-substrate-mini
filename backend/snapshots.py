import json
import os

from google.cloud import storage


SNAPSHOT_BACKEND = os.getenv("SNAPSHOT_BACKEND", "redis")
SNAPSHOT_BUCKET = os.getenv("SNAPSHOT_BUCKET", "")


async def save_snapshot(client, session_id: str, state: dict) -> str:
    if SNAPSHOT_BACKEND == "gcs" and SNAPSHOT_BUCKET:
        bucket = storage.Client().bucket(SNAPSHOT_BUCKET)
        blob = bucket.blob(f"snapshots/{session_id}.json")
        blob.upload_from_string(json.dumps(state), content_type="application/json")
        return f"gs://{SNAPSHOT_BUCKET}/snapshots/{session_id}.json"

    await client.set(f"snapshot:{session_id}", json.dumps(state))
    return f"redis://snapshot/{session_id}"


async def load_snapshot(client, session_id: str) -> dict:
    if SNAPSHOT_BACKEND == "gcs" and SNAPSHOT_BUCKET:
        bucket = storage.Client().bucket(SNAPSHOT_BUCKET)
        blob = bucket.blob(f"snapshots/{session_id}.json")
        if not blob.exists():
            return {"memory": {}, "history": []}
        return json.loads(blob.download_as_text())

    raw = await client.get(f"snapshot:{session_id}")
    if not raw:
        return {"memory": {}, "history": []}
    return json.loads(raw)
