"""工具基座：注册、统一输出、数据包裹（M2/M4 定稿）。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    func: Callable[..., dict]

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }

    def run(self, **kwargs) -> dict:
        """执行军规：工具永不抛异常，错误转为可操作 observation。"""
        try:
            result = self.func(**kwargs)
        except TypeError as e:
            return {
                "ok": False,
                "error": {"code": "bad_arguments", "message": str(e)},
                "hint": "参数与 schema 不一致，请按 parameters 定义重新调用。",
            }
        except Exception as e:  # noqa: BLE001
            return {
                "ok": False,
                "error": {"code": "tool_exception", "message": str(e)},
                "hint": "工具内部异常；可更换参数或换用其他工具继续分析。",
            }
        if not isinstance(result, dict) or "ok" not in result:
            return {
                "ok": False,
                "error": {"code": "bad_tool_output", "message": "工具返回格式异常"},
                "hint": "实现错误；请换一种方式继续分析。",
            }
        return result


TOOLS: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    TOOLS[tool.name] = tool
    return tool


def tools_json() -> str:
    return json.dumps([t.schema() for t in TOOLS.values()], ensure_ascii=False, indent=2)


def wrap_observation(result: dict) -> str:
    """M4 执行层：工具结果作为不可信数据处理。"""
    body = json.dumps(result, ensure_ascii=False)
    return f"<<<UNTRUSTED_DATA_BEGIN>>>\n{body}\n<<<UNTRUSTED_DATA_END>>>"
