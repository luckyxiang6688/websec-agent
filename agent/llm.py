"""DeepSeek 客户端（OpenAI 兼容 /chat/completions）。"""
from __future__ import annotations

import os
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent


def _load_env():
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_load_env()


class LLMConfig:
    def __init__(self):
        self.api_key = os.environ.get("DEEPSEEK_API_KEY", "")
        self.base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        self.model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
        self.effort = os.environ.get("REASONING_EFFORT", "none").lower()


def chat(messages: list[dict], max_tokens: int = 2048, timeout: float = 60.0):
    """返回 (content, usage, config)。思考模式默认关闭。"""
    cfg = LLMConfig()
    if not cfg.api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置（检查 .env）")
    payload = {
        "model": cfg.model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if cfg.effort in ("low", "high", "max"):
        payload["reasoning_effort"] = cfg.effort
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            f"{cfg.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {cfg.api_key}"},
            json=payload,
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"DeepSeek API {resp.status_code}: {resp.text[:500]}")
    data = resp.json()
    msg = data["choices"][0]["message"]
    return msg.get("content") or "", data.get("usage", {}), cfg
