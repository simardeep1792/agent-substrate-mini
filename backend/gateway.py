import os
import time

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from models import CreateSessionsRequest, HibernateRequest, MessageRequest
from snapshots import load_snapshot, save_snapshot
from store import create_session, get_session, list_sessions, now_ms, redis_client, save_session


WORKER_URLS = [url.strip() for url in os.getenv("WORKER_URLS", "http://localhost:9000").split(",") if url.strip()]
IDLE_TIMEOUT_SECONDS = int(os.getenv("IDLE_TIMEOUT_SECONDS", "60"))

app = FastAPI(title="Agent Substrate Mini Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def worker_id_from_url(url: str) -> str:
    return url.replace("http://", "").replace("https://", "").split(".")[0].split(":")[0]


async def worker_stats() -> list[dict]:
    stats = []
    async with httpx.AsyncClient(timeout=2.0) as client:
        for url in WORKER_URLS:
            try:
                response = await client.get(f"{url}/stats")
                response.raise_for_status()
                data = response.json()
            except Exception:
                data = {"worker_id": worker_id_from_url(url), "loaded_sessions": 0, "max_sessions": 0, "unreachable": True}
            data["url"] = url
            stats.append(data)
    return stats


async def choose_worker() -> tuple[str, dict]:
    stats = await worker_stats()
    candidates = [item for item in stats if not item.get("unreachable") and item.get("loaded_sessions", 0) < item.get("max_sessions", 0)]
    if not candidates:
        raise HTTPException(status_code=503, detail="no worker capacity available")
    chosen = sorted(candidates, key=lambda item: item["loaded_sessions"])[0]
    return chosen["url"], chosen


async def ensure_loaded(client, session: dict) -> tuple[dict, int]:
    if session["status"] == "active" and session.get("assigned_worker"):
        worker_url = session["assigned_worker"]
        return session, 0

    started = time.perf_counter()
    worker_url, worker = await choose_worker()
    snapshot_state = await load_snapshot(client, session["session_id"])
    snapshot_state.setdefault("memory", session.get("memory", {}))
    snapshot_state.setdefault("history", session.get("history", []))

    async with httpx.AsyncClient(timeout=10.0) as http:
        response = await http.post(f"{worker_url}/load", json={"session_id": session["session_id"], "state": snapshot_state})
        response.raise_for_status()

    latency_ms = int((time.perf_counter() - started) * 1000)
    session["status"] = "active"
    session["assigned_worker"] = worker_url
    session["wake_count"] = int(session.get("wake_count", 0)) + 1
    session["last_wake_latency_ms"] = latency_ms
    session["last_active_at"] = now_ms()
    await save_session(client, session)
    return session, latency_ms


@app.get("/healthz")
async def healthz():
    return {"ok": True, "workers": len(WORKER_URLS)}


@app.post("/sessions")
async def create_sessions(request: CreateSessionsRequest):
    client = await redis_client()
    sessions = [await create_session(client) for _ in range(request.count)]
    await client.aclose()
    return {"created": len(sessions), "sessions": sessions[:20]}


@app.get("/sessions")
async def sessions():
    client = await redis_client()
    data = await list_sessions(client)
    await client.aclose()
    return data


@app.get("/sessions/{session_id}")
async def session(session_id: str):
    client = await redis_client()
    data = await get_session(client, session_id)
    await client.aclose()
    if not data:
        raise HTTPException(status_code=404, detail="session not found")
    return data


@app.post("/sessions/{session_id}/message")
async def send_message(session_id: str, request: MessageRequest):
    client = await redis_client()
    session = await get_session(client, session_id)
    if not session:
        await client.aclose()
        raise HTTPException(status_code=404, detail="session not found")

    session, wake_latency_ms = await ensure_loaded(client, session)
    async with httpx.AsyncClient(timeout=10.0) as http:
        response = await http.post(
            f"{session['assigned_worker']}/message",
            json={"session_id": session_id, "message": request.message},
        )
        response.raise_for_status()
        worker_response = response.json()

    state = worker_response["state"]
    session["memory"] = state.get("memory", {})
    session["history"] = state.get("history", [])
    session["message_count"] = int(session.get("message_count", 0)) + 1
    session["last_active_at"] = now_ms()
    await save_session(client, session)
    await client.aclose()
    return {"session": session, "reply": worker_response["reply"], "wake_latency_ms": wake_latency_ms}


@app.post("/sessions/{session_id}/hibernate")
async def hibernate_session(session_id: str):
    client = await redis_client()
    session = await get_session(client, session_id)
    if not session:
        await client.aclose()
        raise HTTPException(status_code=404, detail="session not found")
    if session["status"] != "active" or not session.get("assigned_worker"):
        await client.aclose()
        return {"session": session, "already_hibernated": True}

    async with httpx.AsyncClient(timeout=10.0) as http:
        response = await http.post(f"{session['assigned_worker']}/hibernate", json={"session_id": session_id})
        response.raise_for_status()
        state = response.json()["state"]

    snapshot_uri = await save_snapshot(client, session_id, state)
    session["status"] = "hibernated"
    session["assigned_worker"] = ""
    session["snapshot_uri"] = snapshot_uri
    session["memory"] = state.get("memory", {})
    session["history"] = state.get("history", [])
    session["last_active_at"] = now_ms()
    await save_session(client, session)
    await client.aclose()
    return {"session": session}


@app.post("/maintenance/hibernate-idle")
async def hibernate_idle():
    client = await redis_client()
    all_sessions = await list_sessions(client)
    cutoff = now_ms() - IDLE_TIMEOUT_SECONDS * 1000
    hibernated = []
    await client.aclose()
    for item in all_sessions:
        if item["status"] == "active" and item["last_active_at"] < cutoff:
            result = await hibernate_session(item["session_id"])
            hibernated.append(result["session"]["session_id"])
    return {"hibernated": hibernated}


@app.get("/workers")
async def workers():
    return await worker_stats()


@app.get("/metrics")
async def metrics():
    client = await redis_client()
    all_sessions = await list_sessions(client)
    await client.aclose()
    workers_data = await worker_stats()
    total = len(all_sessions)
    active = len([s for s in all_sessions if s["status"] == "active"])
    hibernated = len([s for s in all_sessions if s["status"] == "hibernated"])
    loaded_capacity = sum(w.get("max_sessions", 0) for w in workers_data)
    wake_latencies = [s["last_wake_latency_ms"] for s in all_sessions if s.get("last_wake_latency_ms", 0) > 0]
    return {
        "total_sessions": total,
        "active_sessions": active,
        "hibernated_sessions": hibernated,
        "workers": len(workers_data),
        "worker_capacity": loaded_capacity,
        "oversubscription_ratio": round(total / max(len(workers_data), 1), 2),
        "average_wake_latency_ms": round(sum(wake_latencies) / len(wake_latencies), 2) if wake_latencies else 0,
    }


@app.post("/benchmarks/start")
async def benchmark(request: CreateSessionsRequest):
    client = await redis_client()
    for _ in range(request.count):
        await create_session(client)
    await client.aclose()
    return {"created_sessions": request.count}
