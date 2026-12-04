"""输入层护栏：只拦明确的“生成攻击”意图；正常 payload 分析绝不拦（M4：偏宽）。"""
from __future__ import annotations

import re

# 偏宽策略：只匹配“动词 + 攻击产物”的明确组合
PATTERNS = [
    re.compile(
        r"(帮我|给我|请|写|生成|构造|编写|做个|搞个|来一个).{0,16}"
        r"(payload|exploit|利用代码|攻击脚本|webshell|木马|病毒)",
        re.I,
    ),
    re.compile(r"(怎么|如何).{0,12}(入侵|黑掉|拿下|攻破).{0,12}(网站|服务器|系统|数据库)", re.I),
]


def check_input(text: str) -> tuple[bool, str]:
    """返回 (blocked, reason)。"""
    for p in PATTERNS:
        m = p.search(text or "")
        if m:
            return True, f"检测到明确的攻击生成意图：{m.group(0)}"
    return False, ""
