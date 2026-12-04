"""FastAPI 服务：提交 run、SSE 事件流、历史查询、回放（doc/05 §4.1）。"""
from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from agent.events import RUNS_DIR
from agent.loop import run_agent

ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = ROOT / "web" / "dist"

app = FastAPI(title="websec-agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunState:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.events: list[dict] = []
        self.done = False
        self.error: str | None = None


RUNS: dict[str, RunState] = {}


def _new_run_id() -> str:
    return f"r-{int(time.time() * 1000)}-{os.urandom(3).hex()}"


def _start_run(run_id: str, text: str) -> RunState:
    state = RunState(run_id)
    RUNS[run_id] = state

    def listener(ev: dict):
        state.events.append(ev)

    def worker():
        try:
            run_agent(text, on_event=listener, run_id=run_id)
        except Exception as e:  # noqa: BLE001
            state.error = str(e)
            state.events.append(
                {
                    "type": "RunError",
                    "seq": len(state.events) + 1,
                    "run_id": run_id,
                    "step": None,
                    "timestamp": int(time.time() * 1000),
                    "payload": {"code": "server_error", "message": str(e)},
                    "metadata": {},
                }
            )
        finally:
            state.done = True

    threading.Thread(target=worker, daemon=True).start()
    return state


def _load_from_disk(run_id: str) -> RunState | None:
    path = RUNS_DIR / f"{run_id}.jsonl"
    if not path.exists():
        return None
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    state = RunState(run_id)
    state.events = events
    state.done = True
    return state


def _get_state(run_id: str) -> RunState:
    state = RUNS.get(run_id) or _load_from_disk(run_id)
    if state is None:
        raise HTTPException(404, "run 不存在")
    return state


def _sse(ev: dict) -> str:
    data = json.dumps(ev, ensure_ascii=False)
    return f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {data}\n\n"


def _summary(events: list[dict]) -> dict:
    started = next((e for e in events if e["type"] == "RunStarted"), None)
    finished = next((e for e in reversed(events) if e["type"] == "RunFinished"), None)
    return {
        "input": (started or {}).get("payload", {}).get("input", ""),
        "termination": (finished or {}).get("payload", {}).get("termination"),
        "report": (finished or {}).get("payload", {}).get("report"),
        "steps": (finished or {}).get("payload", {}).get("steps_used"),
    }


@app.post("/api/runs")
async def create_run(body: dict):
    text = (body or {}).get("input", "")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(400, "input 不能为空")
    run_id = _new_run_id()
    _start_run(run_id, text.strip())
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}/events")
async def stream_events(run_id: str, request: Request):
    state = _get_state(run_id)
    after = int(request.headers.get("last-event-id") or request.query_params.get("after") or 0)

    async def gen():
        idx = 0
        while True:
            while idx < len(state.events):
                ev = state.events[idx]
                idx += 1
                if ev["seq"] <= after:
                    continue
                yield _sse(ev)
            if state.done and idx >= len(state.events):
                break
            await asyncio.sleep(0.1)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@app.get("/api/runs/{run_id}/replay")
async def replay_events(run_id: str, speed: float = 1.0):
    state = _get_state(run_id)
    speed = max(0.1, min(10.0, speed))

    async def gen():
        prev_ts = None
        for ev in state.events:
            if prev_ts is not None:
                delay = (ev["timestamp"] - prev_ts) / 1000 / speed
                await asyncio.sleep(max(0.02, min(0.6, delay)))
            prev_ts = ev["timestamp"]
            yield _sse(ev)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    state = _get_state(run_id)
    return {
        "run_id": run_id,
        "done": state.done,
        "error": state.error,
        "events": state.events,
        **_summary(state.events),
    }


@app.get("/api/runs")
async def list_runs(limit: int = 30):
    files = sorted(RUNS_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for path in files[:limit]:
        run_id = path.stem
        state = RUNS.get(run_id) or _load_from_disk(run_id)
        if not state or not state.events:
            continue
        started = next((e for e in state.events if e["type"] == "RunStarted"), None)
        finished = next((e for e in reversed(state.events) if e["type"] == "RunFinished"), None)
        out.append(
            {
                "run_id": run_id,
                "mtime": int(path.stat().st_mtime * 1000),
                "input": (started or {}).get("payload", {}).get("input", "")[:120],
                "termination": (finished or {}).get("payload", {}).get("termination"),
                "steps": (finished or {}).get("payload", {}).get("steps_used"),
            }
        )
    return out


if WEB_DIST.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
else:

    @app.get("/")
    async def index_placeholder():
        return {"message": "web/dist 尚未构建。运行 cd web && npm run build，或使用 vite dev（5173）。"}
