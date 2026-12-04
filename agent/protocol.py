"""协议解析：模型输出 -> ToolCall / Final / ParseError（M1 定稿）。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    tool: str
    args: dict = field(default_factory=dict)
    thought: str = ""


@dataclass
class Final:
    report: dict
    thought: str = ""


@dataclass
class ParseError:
    message: str


FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def _candidates(text: str):
    """解析降级阶梯：整段 -> 代码块 -> 括号配对提取的每个顶层对象。"""
    yield text.strip()
    for m in FENCE_RE.finditer(text):
        yield m.group(1).strip()
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start is not None:
                    yield text[start : i + 1]
                    start = None


def parse(raw: str):
    if not raw or not raw.strip():
        return ParseError("模型输出为空")
    for cand in _candidates(raw):
        try:
            data = json.loads(cand)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        thought = data.get("thought") if isinstance(data.get("thought"), str) else ""
        if "final" in data:
            if not isinstance(data["final"], dict):
                return ParseError("final 字段必须是 JSON 对象")
            return Final(report=data["final"], thought=thought)
        if "action" in data:
            tool = data.get("action")
            args = data.get("action_input", data.get("args", {}))
            if not isinstance(tool, str) or not tool.strip():
                return ParseError("action 字段必须是非空字符串")
            if args is None:
                args = {}
            if not isinstance(args, dict):
                return ParseError("action_input 必须是 JSON 对象")
            return ToolCall(tool=tool.strip(), args=args, thought=thought)
        return ParseError("JSON 缺少 action 或 final 字段")
    snippet = raw.strip().replace("\n", " ")[:120]
    return ParseError(f"未找到合法 JSON。输出片段：{snippet}")
