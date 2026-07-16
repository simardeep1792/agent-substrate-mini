import json
import os
import time
import uuid

import redis.asyncio as redis


REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


def now_ms() -> int:
    return int(time.time() * 1000)


def new_session_id() -> str:
    return f"agent-{uuid.uuid4().hex[:10]}"


async def redis_client() -> redis.Redis:
    return redis.from_url(REDIS_URL, decode_responses=True)


async def hset_json(client: redis.Redis, key: str, field: str, value) -> None:
    await client.hset(key, field, json.dumps(value))


async def hget_json(client: redis.Redis, key: str, field: str, default=None):
    raw = await client.hget(key, field)
    if raw is None:
        return default
    return json.loads(raw)


async def get_session(client: redis.Redis, session_id: str) -> dict | None:
    data = await client.hgetall(f"session:{session_id}")
    if not data:
        return None
    for field in ("memory", "history"):
        data[field] = json.loads(data.get(field, "{}" if field == "memory" else "[]"))
    for field in ("created_at", "last_active_at", "wake_count", "message_count", "last_wake_latency_ms"):
        data[field] = int(data.get(field, 0))
    return data


async def save_session(client: redis.Redis, session: dict) -> None:
    payload = session.copy()
    payload["memory"] = json.dumps(payload.get("memory", {}))
    payload["history"] = json.dumps(payload.get("history", []))
    await client.hset(f"session:{session['session_id']}", mapping=payload)
    await client.sadd("sessions", session["session_id"])


async def list_sessions(client: redis.Redis) -> list[dict]:
    ids = sorted(await client.smembers("sessions"))
    sessions = []
    for session_id in ids:
        session = await get_session(client, session_id)
        if session:
            sessions.append(session)
    return sessions


async def create_session(client: redis.Redis) -> dict:
    session_id = new_session_id()
    session = {
        "session_id": session_id,
        "status": "hibernated",
        "assigned_worker": "",
        "snapshot_uri": "",
        "created_at": now_ms(),
        "last_active_at": now_ms(),
        "wake_count": 0,
        "message_count": 0,
        "last_wake_latency_ms": 0,
        "memory": {},
        "history": [],
    }
    await save_session(client, session)
    return session
