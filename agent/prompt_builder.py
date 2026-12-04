"""Prompt 装配（M3 定稿）：system 骨架 + 工具清单 + messages 历史。"""
from __future__ import annotations

from pathlib import Path

from .tools.base import tools_json

ROOT = Path(__file__).resolve().parent.parent
_PROMPT_PATH = ROOT / "prompts" / "system_v1.md"
_cache: str | None = None


def system_prompt() -> str:
    global _cache
    if _cache is None:
        text = _PROMPT_PATH.read_text(encoding="utf-8")
        _cache = text.replace("{{TOOLS_JSON}}", tools_json())
    return _cache


def build_messages(user_input: str, steps: list) -> list[dict]:
    """steps: 具有 .raw / .observation 属性的对象列表。"""
    messages = [
        {"role": "system", "content": system_prompt()},
        {"role": "user", "content": f"待研判内容：\n{user_input}"},
    ]
    for s in steps:
        messages.append({"role": "assistant", "content": s.raw})
        messages.append({"role": "user", "content": f"Observation:\n{s.observation}"})
    return messages
