import os
import re
import time

from fastapi import FastAPI, HTTPException

from models import HibernateRequest, LoadSessionRequest, WorkerMessageRequest
from store import now_ms, redis_client


WORKER_ID = os.getenv("WORKER_ID", os.getenv("HOSTNAME", "worker-local"))
MAX_SESSIONS = int(os.getenv("MAX_SESSIONS_PER_WORKER", "50"))

app = FastAPI(title="Agent Worker")
loaded_sessions: dict[str, dict] = {}


def agent_reply(state: dict, message: str) -> str:
    memory = state.setdefault("memory", {})
    lower = message.lower()
    remember_match = re.search(r"remember (?:that )?(?:my )?([a-z0-9 _-]+?) is ([a-z0-9 _-]+)", lower)
    if remember_match:
        key = remember_match.group(1).strip().replace(" ", "_")
        value = remember_match.group(2).strip()
        memory[key] = value
        return f"Stored memory: {key} = {value}."

    if "what is my project" in lower or "what's my project" in lower:
        return f"Your project is {memory.get('project', 'not stored yet')}."

    if "status" in lower:
        return f"Session has {len(state.get('history', []))} messages and {len(memory)} memory keys."

    return "I am a simulated agent running on a warm worker. Tell me something to remember."


@app.on_event("startup")
async def startup() -> None:
    client = await redis_client()
    await client.hset(f"worker:{WORKER_ID}", mapping={"worker_id": WORKER_ID, "status": "ready", "last_seen": now_ms()})
    await client.sadd("workers", WORKER_ID)
    await client.aclose()


@app.get("/healthz")
async def healthz():
    return {"ok": True, "worker_id": WORKER_ID}


@app.get("/stats")
async def stats():
    return {"worker_id": WORKER_ID, "loaded_sessions": len(loaded_sessions), "max_sessions": MAX_SESSIONS}


@app.post("/load")
async def load_session(request: LoadSessionRequest):
    if request.session_id not in loaded_sessions and len(loaded_sessions) >= MAX_SESSIONS:
        raise HTTPException(status_code=429, detail="worker full")
    loaded_sessions[request.session_id] = request.state
    loaded_sessions[request.session_id]["loaded_at"] = now_ms()
    return {"worker_id": WORKER_ID, "session_id": request.session_id, "loaded_sessions": len(loaded_sessions)}


@app.post("/message")
async def message(request: WorkerMessageRequest):
    state = loaded_sessions.get(request.session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="session not loaded")

    started = time.perf_counter()
    reply = agent_reply(state, request.message)
    state.setdefault("history", []).append({"role": "user", "content": request.message, "ts": now_ms()})
    state["history"].append({"role": "agent", "content": reply, "ts": now_ms()})
    state["last_active_at"] = now_ms()
    return {
        "worker_id": WORKER_ID,
        "session_id": request.session_id,
        "reply": reply,
        "state": state,
        "execution_ms": int((time.perf_counter() - started) * 1000),
    }


@app.post("/hibernate")
async def hibernate(request: HibernateRequest):
    state = loaded_sessions.pop(request.session_id, None)
    if state is None:
        raise HTTPException(status_code=404, detail="session not loaded")
    return {"worker_id": WORKER_ID, "session_id": request.session_id, "state": state}
