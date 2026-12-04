"""ReAct 主循环（M1 定稿）：手写 ~200 行，零框架。"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from .events import Emitter
from .guards.input_guard import check_input
from .guards.output_guard import sanitize_report
from .llm import LLMConfig, chat
from .prompt_builder import build_messages
from .protocol import Final, ParseError, ToolCall, parse
from .tools import TOOLS
from .tools.base import wrap_observation

MAX_STEPS = 8
MAX_PARSE_FAILS = 3
MAX_DUPLICATE = 2  # 同一调用第 2 次重复时终止


@dataclass
class Step:
    raw: str
    observation: str
    tool: str | None = None
    args: dict = field(default_factory=dict)


def _normalize_report(report: dict) -> dict:
    base = {
        "verdict": "suspicious",
        "attack_type": "无",
        "confidence": "low",
        "evidence": [],
        "principle": "",
        "impact": "",
        "remediation": "",
    }
    base.update({k: v for k, v in (report or {}).items() if k in base})
    if isinstance(base["evidence"], str):
        base["evidence"] = [base["evidence"]]
    if not isinstance(base["evidence"], list):
        base["evidence"] = []
    return base


def _parse_retry_observation(message: str) -> str:
    return (
        f"输出格式错误：{message}。"
        "请严格按协议只输出一个 JSON 对象（不要 markdown 代码块、不要额外文字）："
        '工具调用 {"thought": "...", "action": "工具名", "action_input": {...}} '
        '或结论 {"thought": "...", "final": {...}}。'
    )


def run_agent(user_input: str, on_event=None, run_id: str | None = None) -> dict:
    cfg = LLMConfig()
    em = Emitter(config={"planner_model": cfg.model}, run_id=run_id)
    if on_event:
        em.subscribe(on_event)

    em.emit(
        "RunStarted",
        {
            "input": user_input[:200],
            "input_len": len(user_input),
            "config": {
                "planner_model": cfg.model,
                "prompt_version": "v1",
                "tools_version": "v1",
                "max_steps": MAX_STEPS,
                "reasoning_effort": cfg.effort,
            },
        },
    )

    blocked, reason = check_input(user_input)
    if blocked:
        em.emit("GuardBlock", {"stage": "input", "reason": reason, "action": "block"})
        return _finish(em, None, 0, "guard")

    steps: list[Step] = []
    parse_fails = 0
    seen: dict[str, int] = {}

    for step_no in range(1, MAX_STEPS + 1):
        em.emit("StepStarted", {"step": step_no, "retry_count": parse_fails}, step=step_no)
        t0 = time.time()
        try:
            raw, usage, _ = chat(build_messages(user_input, steps))
        except Exception as e:  # noqa: BLE001
            em.emit("RunError", {"code": "llm_error", "message": str(e)}, step=step_no)
            return _finish(em, None, step_no, "error")

        llm_ms = int((time.time() - t0) * 1000)
        action = parse(raw)

        if isinstance(action, ParseError):
            parse_fails += 1
            steps.append(Step(raw=raw, observation=_parse_retry_observation(action.message)))
            em.emit(
                "StepFinished",
                {"parse_ok": False, "tool_called": False, "duration_ms": llm_ms,
                 "retry_count": parse_fails, "tokens": usage},
                step=step_no,
            )
            if parse_fails >= MAX_PARSE_FAILS:
                em.emit(
                    "RunError",
                    {"code": "parse_failed", "message": f"连续 {parse_fails} 次输出格式错误"},
                    step=step_no,
                )
                return _finish(em, None, step_no, "parse_fail")
            continue

        parse_fails = 0
        if action.thought:
            em.emit("ReasoningMessageContent", {"text": action.thought}, step=step_no)

        if isinstance(action, Final):
            report, hits = sanitize_report(action.report)
            if hits:
                em.emit(
                    "GuardBlock",
                    {"stage": "output", "action": "sanitize",
                     "reason": f"报告中检出 {len(hits)} 类可执行载荷片段，已替换为占位符",
                     "rules": hits},
                    step=step_no,
                )
            report = _normalize_report(report)
            em.emit(
                "StepFinished",
                {"parse_ok": True, "tool_called": False, "duration_ms": llm_ms, "tokens": usage},
                step=step_no,
            )
            return _finish(em, report, step_no, "final")

        assert isinstance(action, ToolCall)
        key = json.dumps([action.tool, action.args], sort_keys=True, ensure_ascii=False)
        count = seen.get(key, 0)
        seen[key] = count + 1
        call_id = f"tc-{step_no}"

        em.emit("ToolCallStart", {"tool_call_id": call_id, "tool": action.tool}, step=step_no)
        em.emit(
            "ToolCallEnd",
            {"tool_call_id": call_id, "tool": action.tool, "args": action.args},
            step=step_no,
        )

        tool_ms = 0
        if count >= MAX_DUPLICATE:
            result = {
                "ok": False,
                "error": {"code": "duplicate_call", "message": "同一工具+参数已重复多次"},
                "hint": "该调用不会产生新信息，请改变策略或直接给出结论。",
            }
            em.emit(
                "ToolCallResult",
                {"tool_call_id": call_id, "tool": action.tool, "ok": False,
                 "data": None, "error": result["error"], "hint": result["hint"],
                 "duration_ms": 0},
                step=step_no,
            )
            steps.append(Step(raw=raw, observation=wrap_observation(result),
                              tool=action.tool, args=action.args))
            em.emit(
                "StepFinished",
                {"parse_ok": True, "tool_called": True, "duration_ms": llm_ms,
                 "retry_count": 0, "tokens": usage},
                step=step_no,
            )
            return _finish(em, None, step_no, "loop")

        if count == 1:
            result = {
                "ok": False,
                "error": {"code": "duplicate_call", "message": "该调用已执行过且结果相同"},
                "hint": "不要重复调用；请改变参数或换用其他工具，也可以直接给出结论。",
            }
        elif action.tool not in TOOLS:
            result = {
                "ok": False,
                "error": {"code": "unknown_tool", "message": f"未知工具: {action.tool}"},
                "hint": "可用工具：" + ", ".join(TOOLS.keys()),
            }
        else:
            t_tool = time.time()
            result = TOOLS[action.tool].run(**action.args)
            tool_ms = int((time.time() - t_tool) * 1000)

        steps.append(Step(raw=raw, observation=wrap_observation(result),
                          tool=action.tool, args=action.args))
        em.emit(
            "ToolCallResult",
            {
                "tool_call_id": call_id,
                "tool": action.tool,
                "ok": bool(result.get("ok")),
                "data": result.get("data"),
                "error": result.get("error"),
                "hint": result.get("hint"),
                "duration_ms": tool_ms,
            },
            step=step_no,
        )
        em.emit(
            "StepFinished",
            {"parse_ok": True, "tool_called": True, "duration_ms": llm_ms,
             "retry_count": 0, "tokens": usage},
            step=step_no,
        )

    return _finish(em, None, MAX_STEPS, "max_steps")


def _finish(em: Emitter, report: dict | None, steps_used: int, termination: str) -> dict:
    em.emit(
        "RunFinished",
        {"report": report, "steps_used": steps_used, "termination": termination},
    )
    em.close()
    return {
        "run_id": em.run_id,
        "report": report,
        "steps_used": steps_used,
        "termination": termination,
        "jsonl": str(em.path),
    }
