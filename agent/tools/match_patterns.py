"""match_attack_patterns：OWASP 常见 Web 攻击特征初筛（规则级）。"""
from __future__ import annotations

import re

from .base import Tool, register

RULES = [
    {"category": "SQLi", "rule": "union_select", "pattern": r"(?i)\bunion\b[^\n]{0,40}\bselect\b"},
    {"category": "SQLi", "rule": "tautology", "pattern": r"(?i)(\bor\b|\band\b)\s+['\"]?\d+['\"]?\s*=\s*['\"]?\d+"},
    {"category": "SQLi", "rule": "comment_terminator", "pattern": r"--\s*$"},
    {"category": "SQLi", "rule": "sleep_fn", "pattern": r"(?i)\b(sleep|benchmark|pg_sleep)\s*\("},
    {"category": "SQLi", "rule": "stacked_query", "pattern": r"(?i);\s*(select|insert|update|delete|drop)\b"},
    {"category": "XSS", "rule": "script_tag", "pattern": r"(?i)<\s*script\b"},
    {"category": "XSS", "rule": "event_handler", "pattern": r"(?i)\bon(error|load|click|mouseover|focus)\s*="},
    {"category": "XSS", "rule": "js_uri", "pattern": r"(?i)javascript\s*:"},
    {"category": "路径穿越", "rule": "dot_dot", "pattern": r"(?i)(\.\./|\.\.\\|%2e%2e%2f|%252e%252e%252f)"},
    {"category": "命令注入", "rule": "shell_meta", "pattern": r"[;&|]\s*(cat|ls|whoami|id|curl|wget|bash|sh|nc|ping)\b"},
    {"category": "命令注入", "rule": "cmd_subst", "pattern": r"\$\([^)]{1,80}\)|`[^`]{1,80}`"},
    {"category": "SSRF", "rule": "internal_ip", "pattern": (
        r"(?i)https?://(127\.0\.0\.1|localhost|169\.254\.169\.254|"
        r"10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)"
    )},
    {"category": "SSRF", "rule": "dangerous_scheme", "pattern": r"(?i)\b(file|gopher|dict)://"},
]


def _snippet(text: str, start: int, end: int) -> str:
    lo = max(0, start - 20)
    hi = min(len(text), end + 20)
    return text[lo:hi].replace("\n", " ")


def _normalize_variants(text: str) -> list[str]:
    """/**/ 注释混淆的两种还原方式：无缝拼接（UN/**/ION→UNION）与空格分隔（1/**/OR→1 OR）。"""
    if "/**/" not in text and "/*" not in text:
        return []
    no_space = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    with_space = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    out = []
    for v in (no_space, with_space):
        if v != text and v not in out:
            out.append(v)
    return out


def _match(text: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        return {
            "ok": False,
            "error": {"code": "empty_input", "message": "text 不能为空"},
            "hint": "请把待匹配文本放入 text 参数。",
        }
    variants = [(text, False)] + [(v, True) for v in _normalize_variants(text)]

    matches = []
    seen = set()
    for variant, is_normalized in variants:
        for rule in RULES:
            for m in re.finditer(rule["pattern"], variant, re.M):
                snippet = _snippet(variant, m.start(), m.end())
                key = (rule["category"], rule["rule"], snippet)
                if key in seen:
                    continue
                seen.add(key)
                matches.append(
                    {
                        "category": rule["category"],
                        "rule": rule["rule"],
                        "snippet": snippet,
                        "offset": m.start(),
                        "normalized": is_normalized,
                    }
                )
    return {"ok": True, "data": {"matches": matches, "hit_count": len(matches)}}


match_tool = register(
    Tool(
        name="match_attack_patterns",
        description=(
            "用规则库初筛文本中的 Web 攻击特征，覆盖 SQLi / XSS / 路径穿越 / 命令注入 / SSRF。"
            "拿到明文（或 decode 产出的明文）后调用；无命中不代表安全，仅表示未命中已知特征。"
            "编码内容应先 decode 再调用本工具。"
        ),
        parameters={
            "type": "object",
            "properties": {"text": {"type": "string", "description": "待匹配的明文文本"}},
            "required": ["text"],
        },
        func=_match,
    )
)
