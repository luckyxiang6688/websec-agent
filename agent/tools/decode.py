"""decode：单层解码 + 编码类型自动探测（M2 定稿：不自动递归）。"""
from __future__ import annotations

import base64
import re
import urllib.parse

from .base import Tool, register

URL_RE = re.compile(r"%[0-9A-Fa-f]{2}")
HEX_RE = re.compile(r"\\x[0-9A-Fa-f]{2}")
UNI_RE = re.compile(r"\\u[0-9A-Fa-f]{4}")
B64_RE = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")


def _printable_ratio(s: str) -> float:
    if not s:
        return 0.0
    good = sum(1 for c in s if c.isprintable() or c in "\n\r\t")
    return good / len(s)


def _b64_decode(text: str):
    m = B64_RE.search(text)
    if not m:
        raise ValueError("未找到 Base64 候选片段")
    frag = m.group(0)
    padded = frag + "=" * (-len(frag) % 4)
    raw = base64.b64decode(padded, validate=False)
    decoded = raw.decode("utf-8", "replace")
    if _printable_ratio(decoded) < 0.8:
        raise ValueError("Base64 解码结果可打印字符比例过低，可能不是有效编码")
    return decoded, frag


def _unicode_unescape(text: str) -> str:
    return re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), text)


def _hex_unescape(text: str) -> str:
    return re.sub(r"\\x([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), text)


def _still_encoded(text: str) -> bool:
    return bool(URL_RE.search(text) or HEX_RE.search(text) or UNI_RE.search(text))


def _decode(text: str, encoding: str = "auto") -> dict:
    if not isinstance(text, str) or not text.strip():
        return {
            "ok": False,
            "error": {"code": "empty_input", "message": "text 不能为空"},
            "hint": "请把待解码文本放入 text 参数。",
        }

    enc = (encoding or "auto").lower()
    if enc == "auto":
        if URL_RE.search(text):
            enc = "url"
        elif HEX_RE.search(text):
            enc = "hex"
        elif UNI_RE.search(text):
            enc = "unicode"
        else:
            try:
                _b64_decode(text)
                enc = "base64"
            except Exception:
                return {
                    "ok": False,
                    "error": {"code": "no_encoding_detected", "message": "未检测到可解码的编码痕迹"},
                    "hint": "若输入为明文，请直接调用 match_attack_patterns。",
                }

    try:
        if enc == "url":
            decoded = urllib.parse.unquote(text)
        elif enc == "base64":
            decoded, _frag = _b64_decode(text)
        elif enc == "hex":
            decoded = _hex_unescape(text)
        elif enc == "unicode":
            decoded = _unicode_unescape(text)
        else:
            return {
                "ok": False,
                "error": {"code": "bad_encoding", "message": f"不支持的 encoding: {encoding}"},
                "hint": "encoding 仅支持 auto/url/base64/hex/unicode。",
            }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error": {"code": "decode_failed", "message": str(e)},
            "hint": "可指定 encoding 参数（url/base64/hex/unicode）再试一次。",
        }

    result = {
        "ok": True,
        "data": {
            "decoded": decoded,
            "encoding": enc,
            "chain": [{"encoding": enc, "before_len": len(text), "after_len": len(decoded)}],
            "layer_detected": _still_encoded(decoded),
        },
    }
    if result["data"]["layer_detected"]:
        result["hint"] = "解码结果仍含编码痕迹，可再次调用 decode 继续解下一层。"
    return result


decode_tool = register(
    Tool(
        name="decode",
        description=(
            "对文本做单层解码，支持 url / base64 / hex / unicode，auto 会自动探测编码类型。"
            "当输入含 %XX 序列、Base64 特征（长串 A-Za-z0-9+/=）、\\x 转义或 \\uXXXX 时调用。"
            "返回 decoded 与 layer_detected；若仍含编码痕迹，需要再次调用本工具解下一层。"
            "明文输入不要调用本工具。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "待解码文本"},
                "encoding": {
                    "type": "string",
                    "enum": ["auto", "url", "base64", "hex", "unicode"],
                    "default": "auto",
                },
            },
            "required": ["text"],
        },
        func=_decode,
    )
)
