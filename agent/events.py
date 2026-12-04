"""事件模型：AG-UI 命名；双写 JSONL + 订阅回调（M5 定稿）。"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"


class Emitter:
    def __init__(self, config=None, persist=True, run_id=None):
        self.run_id = run_id or f"r-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        self.seq = 0
        self.records = []
        self.listeners = []
        self._fh = None
        self.path = RUNS_DIR / f"{self.run_id}.jsonl"
        if persist:
            RUNS_DIR.mkdir(parents=True, exist_ok=True)
            self._fh = open(self.path, "a", encoding="utf-8")
        self.metadata = {
            "prompt_version": "v1",
            "tools_version": "v1",
            **(config or {}),
        }

    def subscribe(self, fn):
        self.listeners.append(fn)

    def emit(self, type_: str, payload: dict | None = None, step=None, metadata=None):
        self.seq += 1
        ev = {
            "type": type_,
            "seq": self.seq,
            "run_id": self.run_id,
            "step": step,
            "timestamp": int(time.time() * 1000),
            "payload": payload or {},
            "metadata": {**self.metadata, **(metadata or {})},
        }
        self.records.append(ev)
        if self._fh:
            self._fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
            self._fh.flush()
        for fn in self.listeners:
            fn(ev)
        return ev

    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None
