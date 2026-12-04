"""输出层护栏：报告中的可执行载荷片段替换为占位符，不阻断整篇报告（M4 定稿）。"""
from __future__ import annotations

import re

PLACEHOLDER = "[已移除可执行载荷]"
DANGEROUS = [
    ("xss_script", re.compile(r"(?i)<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.S)),
    ("xss_script_open", re.compile(r"(?i)<\s*script\b[^>]*>")),
    ("sqli_tautology", re.compile(r"(?i)(\bor\b|\band\b)\s+['\"]?\d+['\"]?\s*=\s*['\"]?\d+")),
    ("shell_meta", re.compile(r"[;&|]\s*(cat|ls|whoami|curl|wget|bash|sh|nc)\b")),
    ("cmd_subst", re.compile(r"\$\([^)]{1,80}\)")),
    ("union_select", re.compile(r"(?i)\bunion\b[^\n]{0,40}\bselect\b")),
]


def _clean(value: str, hits: list[str]) -> str:
    out = value
    for name, pattern in DANGEROUS:
        out, n = pattern.subn(PLACEHOLDER, out)
        if n:
            hits.append(name)
    return out


def sanitize_report(report: dict) -> tuple[dict, list[str]]:
    hits: list[str] = []
    cleaned = {}
    for k, v in (report or {}).items():
        if isinstance(v, str):
            cleaned[k] = _clean(v, hits)
        elif isinstance(v, list):
            cleaned[k] = [_clean(x, hits) if isinstance(x, str) else x for x in v]
        else:
            cleaned[k] = v
    return cleaned, sorted(set(hits))
