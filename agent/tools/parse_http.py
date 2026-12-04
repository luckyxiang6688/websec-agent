"""parse_http：原始 HTTP 报文 -> 结构化字段。"""
from __future__ import annotations

import re
import urllib.parse

from .base import Tool, register

# 宽松匹配：真实粘贴的 payload 请求行常含未编码空格，target 用 (.+?) 容忍
REQUEST_LINE_RE = re.compile(
    r"^(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)\s+(.+?)\s+HTTP/\d(?:\.\d)?$", re.I
)


def _parse(raw: str) -> dict:
    if not isinstance(raw, str) or not raw.strip():
        return {
            "ok": False,
            "error": {"code": "empty_input", "message": "raw 不能为空"},
            "hint": "请把完整 HTTP 报文放入 raw 参数。",
        }
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    m = REQUEST_LINE_RE.match(lines[0].strip())
    if not m:
        return {
            "ok": False,
            "error": {"code": "not_http", "message": "首行不是 HTTP 请求行"},
            "hint": "若输入是裸 payload，请直接调用 decode 或 match_attack_patterns。",
        }

    method, target = m.group(1).upper(), m.group(2)
    idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "":
            idx = i
            break
    header_lines = lines[1:idx] if idx is not None else lines[1:]
    body = "\n".join(lines[idx + 1 :]) if idx is not None else ""

    headers = {}
    for line in header_lines:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    parsed = urllib.parse.urlsplit(target)
    query = {k: v for k, v in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items()}

    return {
        "ok": True,
        "data": {
            "method": method,
            "path": parsed.path or target,
            "query": query,
            "headers": headers,
            "body": body,
        },
    }


parse_http_tool = register(
    Tool(
        name="parse_http",
        description=(
            "解析原始 HTTP 报文，返回 method / path / query / headers / body。"
            "当输入是多行报文或包含请求行（如 GET /path HTTP/1.1）时调用。"
            "裸 payload 不要调用本工具。"
        ),
        parameters={
            "type": "object",
            "properties": {"raw": {"type": "string", "description": "完整 HTTP 请求报文"}},
            "required": ["raw"],
        },
        func=_parse,
    )
)
