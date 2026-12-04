"""CLI 入口：python -m agent.cli "<待研判内容>"（或从 stdin 读入）。"""
from __future__ import annotations

import json
import sys

from .loop import run_agent


def _dump(obj, limit=500) -> str:
    text = json.dumps(obj, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "…"


def printer(ev: dict):
    t = ev["type"]
    p = ev.get("payload") or {}
    step = ev.get("step")
    if t == "RunStarted":
        print(f"[run] {ev['run_id']} model={p.get('config', {}).get('planner_model')}")
    elif t == "StepStarted":
        print(f"\n== 第 {p.get('step', step)} 步 ==")
    elif t == "ReasoningMessageContent":
        print(f"[思考] {p.get('text', '')}")
    elif t == "ToolCallEnd":
        print(f"[调用] {p.get('tool')}  args={_dump(p.get('args'))}")
    elif t == "ToolCallResult":
        body = p.get("data") if p.get("ok") else p.get("error")
        print(f"[结果] ok={p.get('ok')}  {_dump(body)}")
        if p.get("hint"):
            print(f"[提示] {p.get('hint')}")
    elif t == "GuardBlock":
        print(f"[护栏] {_dump(p)}")
    elif t == "RunError":
        print(f"[错误] {_dump(p)}")
    elif t == "RunFinished":
        print("\n[完成]", json.dumps(p, ensure_ascii=False, indent=2))


def main():
    text = " ".join(sys.argv[1:]).strip()
    if not text:
        if sys.stdin.isatty():
            print("请输入待研判内容（Ctrl-D 结束）：")
        text = sys.stdin.read().strip()
    if not text:
        print("输入为空")
        return 1
    result = run_agent(text, on_event=printer)
    print(f"\nrun_id={result['run_id']} termination={result['termination']}")
    print(f"jsonl={result['jsonl']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
