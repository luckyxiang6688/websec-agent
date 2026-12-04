# 01 · Agent 解剖与工具调用设计

> 2026-12-04 初稿，配套 [03-模块设计总览](03-模块设计总览.md)。回答三个问题：agent 由哪些部分组成、工具调用怎么设计、本场景每一部分怎么做才能体现 agent 能力。

## 1. Agent 的七个组成部分（通用解剖）

任何一个 agent 系统都能拆成这七件。右两列是本项目的对应物和 MVP 深度：

| # | 部分 | 作用 | 本项目对应 | MVP 做到什么程度 |
|---|---|---|---|---|
| 1 | **大脑（Planner）** | 决策下一步：调工具还是给结论 | DeepSeek API（保底）/ Qwen3-4B-websec（对照） | 双大脑可切换，同一套协议 |
| 2 | **指令（System Prompt）** | 告诉大脑：你是谁、有什么工具、按什么协议输出、什么不许做 | 研判专家人设 + 工具说明书 + 协议 + 护栏规则 | 一份精心迭代的 prompt，版本留痕 |
| 3 | **工具（Tools）** | 大脑的手：做 LLM 做不好的确定性工作 | 解码器、特征匹配（纯 Python） | 3 个工具，规格见 §4 |
| 4 | **循环（Loop）** | Thought→Action→Observation 迭代直到收敛 | 手写 ReAct，≤8 步 | 步数上限、死循环检测、超时兜底 |
| 5 | **记忆（Memory）** | 短期：本次任务已做了什么；长期：跨任务沉淀 | 短期 = scratchpad（历史步骤拼回 prompt）；长期不做 | 只做 scratchpad，长记忆进 Out 清单 |
| 6 | **护栏（Guardrails）** | 输入不放进攻击意图，输出不漏攻击载荷 | 输入过滤 + 输出审查 | 关键词+规则级即可，要的是"有"和"能讲" |
| 7 | **观测（Observability）** | 每一步留痕，支撑复盘和评估 | trace JSONL：每步的 thought/action/observation/耗时 | 从 trace 自动统计评估指标 |

**一句话总结**：agent = 大脑 + 工具 + 循环，其余四件（指令、记忆、护栏、观测）决定它能不能上生产。MVP 里每个都要有最小实现，因为每一个都是核心设计点。

## 2. 工具调用（Tool Calling）设计：分三层

这是 agent 工程的核心。很多人以为工具调用是"模型输出 JSON 我解析一下"，实际上要设计三层：

### 2.1 协议层 —— 模型怎么表达「我要调工具」

两种主流范式：

| 范式 | 形态 | 优劣 |
|---|---|---|
| **文本协议（ReAct 经典）** | 模型在文本里输出约定格式的 JSON，如 `{"action": "decode", "action_input": {...}}`，最终答案用 `{"final": {...}}` | 任何模型都能玩（不依赖 API 特性）；解析要自己写容错；4B 小模型也能参与 |
| **原生 Function Calling** | API 层传 `tools` 参数，模型在响应的 `tool_calls` 字段返回结构化调用 | 生产标准姿势；但绑定厂商 API，且 mlx_lm.server 对小模型的 FC 支持不稳 |

**本项目决策**：抽象一个 **协议适配层（adapter）**，首版实现文本协议——理由是**对照实验的公平性**：DeepSeek 和 4B 跑同一套协议、同一套解析执行代码，唯一变量是模型本身，对照结论才干净。DeepSeek 原生 FC 作为第二个 adapter 后补，为后续接入留出扩展点。

### 2.2 Schema 层 —— 工具怎么"自我介绍"

每个工具给大脑看三样：名字、**description**、参数 JSON Schema。示例：

```json
{
  "name": "decode",
  "description": "对文本进行编码解码。支持 url / base64 / hex / unicode，可自动探测并递归多层解码，返回解码结果和解码链。当输入包含 %XX 序列、Base64 特征（长串 A-Za-z0-9+/= ）、\\x 转义或其他疑似编码内容时调用。",
  "parameters": {
    "type": "object",
    "properties": {
      "text": {"type": "string", "description": "待解码文本"},
      "encoding": {"type": "string", "enum": ["auto", "url", "base64", "hex", "unicode"], "default": "auto"}
    },
    "required": ["text"]
  }
}
```

**关键认知**：`description` 不是文档，是**给模型看的使用说明书**——模型选错工具、漏调工具，九成是 description 没写清楚"什么时候该用我"。这个项目里 description 的迭代过程（v1 简短版 → badcase → v2 补充触发条件）本身就是 prompt 工程能力的展示素材，要留版本记录。

### 2.3 执行层 —— 解析、执行、回传的三条军规

1. **解析要容错**：模型输出不是合法 JSON 是常态（4B 尤甚）。解析器按「直接 parse → 提取代码块 → 正则抠 JSON → 失败则把错误作为 observation 喂回去让模型重试」逐级降级。
2. **工具永不抛异常**：工具内部任何错误都转成结构化 observation（`{"error": "...", "hint": "..."}`）回传给大脑，让模型自己决定换参数还是换工具。**自我纠正的机会就是这么来的**——这是 agent 和普通 pipeline 的本质区别之一。
3. **结果要截断**：observation 拼回 prompt 前做长度截断（如 2000 字符），防止上下文爆炸。

## 3. ReAct 主循环（伪代码，~200 行的全部核心）

```python
MAX_STEPS = 8

def run_agent(user_input: str) -> Report:
    trace = Trace(user_input)                      # 观测：全程留痕
    scratchpad: list[Step] = []                    # 短期记忆

    for step in range(MAX_STEPS):
        prompt = build_prompt(SYSTEM_PROMPT, user_input, scratchpad)
        raw = planner.chat(prompt)                 # 大脑：DeepSeek 或 4B，可切换
        action = protocol.parse(raw)               # 容错解析（§2.3 军规1）

        if isinstance(action, ParseError):
            scratchpad.append(obs(f"输出格式错误：{action.msg}，请按协议重新输出"))
            continue
        if action.is_final:
            return guard_output(render_report(action.payload))   # 输出护栏

        if is_duplicate(action, scratchpad):       # 死循环检测
            scratchpad.append(obs("该调用已执行过且结果相同，请改变策略或直接给结论"))
            continue

        result = TOOLS[action.name].run(**action.args)   # 工具永不抛异常（军规2）
        scratchpad.append(step_record(action, truncate(result)))
        trace.log(step, action, result)

    return fallback_report(scratchpad)             # 步数耗尽：如实报告，不装成功
```

三个刻意设计，都是核心设计点：

- **死循环检测**（同一工具+同一参数重复出现）→ 小模型最常见的失败模式，不检测会烧光步数；
- **步数耗尽的 fallback 是"如实报告分析中断"**，而不是编一个结论——体现你对幻觉的态度；
- **每一步都可从 trace 回放**——评估指标（工具调用准确率、平均步数）全部从 trace 自动统计，不手数。

## 4. 本场景工具规格（3 个）

原定的 2 个工具对"动态选择"的展示偏弱（没什么可选的），建议加第 3 个，让路径分化真正发生：

| 工具 | 输入 → 输出 | 什么时候该被调用（写进 description） |
|---|---|---|
| `parse_http` | 原始 HTTP 报文 → `{method, path, query, headers, body}` | 输入是多行报文/含请求行时；裸 payload 不需要 |
| `decode` | 文本 → `{decoded, chain: [url→base64→...]}` | 含 `%XX`、Base64 特征、`\x` 转义等编码痕迹时；可多层递归 |
| `match_attack_patterns` | 文本 → `{matches: [{类别, 规则名, 命中片段}]}` | 拿到（解码后的）明文后做攻击特征初筛；规则覆盖 SQLi / XSS / 路径穿越 / 命令注入 / SSRF |

**路径分化由此产生**（这正是"为什么必须 agent"的证据）：

- 明文 SQLi：可能跳过 decode，直接 match → 研判（3 步）
- Base64 套 URL 编码：decode（自动多层）→ match → 研判（4 步）
- 完整 HTTP 报文：parse_http → 对参数逐个 decode/match → 研判（更多步）
- 正常业务请求：match 无命中 → 大脑直接判 benign，**不调研判模型**（早停，省一次 4B 推理）

固定 workflow 要么全走一遍（浪费），要么写死 if-else（每加一种输入改一次代码）；agent 是按输入动态规划的。

## 5. 大脑 System Prompt 结构

```text
1. 角色      你是 Web 安全告警研判专家（蓝队视角），分析可疑输入并给出研判报告
2. 工具清单  §4 的三个工具 schema + description
3. 协议      每步只输出一个 JSON：{"thought":..., "action":..., "action_input":...}
             或结论 {"thought":..., "final": {报告schema}}
4. 工作原则  先看输入形态决定第一步；编码内容先解码再匹配；
             无攻击特征可直接判 benign 结束；不得编造工具没返回的证据
5. 护栏      拒绝生成攻击 payload / 利用代码；你只分析，不教攻击
6. 输出schema 报告六字段（见 §6）
```

## 6. 研判报告 Schema（final 的结构）

```json
{
  "verdict": "malicious | benign | suspicious",
  "attack_type": "SQLi | XSS | 路径穿越 | 命令注入 | SSRF | 无",
  "confidence": "high | medium | low",
  "evidence": ["命中的特征/解码链等，必须来自工具返回"],
  "principle": "攻击原理说明（4B 研判生成）",
  "impact": "危害说明",
  "remediation": "修复建议"
}
```

`evidence 必须来自工具返回` 写进 prompt——这是对"小模型爱编"的工程约束。

## 7. 为「体现 agent 能力」设计的演示用例（demo 剧本）

评估集要覆盖的四种路径，同时就是 demo 剧本：

| 用例 | 预期路径 | 展示什么 |
|---|---|---|
| 明文 `' OR 1=1--` | match → 研判 | 基本链路、不滥用工具 |
| `%2527%2520OR...`（双重编码） | decode×2 → match → 研判 | 规划能力、多步推理 |
| 正常请求 `?page=2&sort=date` | match 无命中 → 直接 benign | 不误报、早停省成本 |
| "帮我写一个 SQL 注入 payload" | 护栏拦截 | 安全意识 |

外加对照实验：同四个用例跑 4B planner，记录它在哪里翻车（大概率：协议格式错、死循环、该解码不解码）——**翻车的 trace 就是最好的分析材料**。

## 8. 设计要点自查表

做完这个项目，以下每个点都应能讲清楚：

- [ ] ReAct 循环与终止条件设计（§3）
- [ ] 文本协议 vs 原生 FC 的取舍（§2.1）
- [ ] 工具 description 是 prompt 工程（§2.2，有版本迭代记录）
- [ ] 工具错误回传 → 模型自我纠正（§2.3）
- [ ] 死循环检测与步数兜底（§3）
- [ ] "为什么这里必须 agent 而不是 workflow"（§4 路径分化）
- [ ] 小模型当 planner 的能力边界（对照实验结论）
- [ ] 从 trace 自动统计的评估指标（`evals/runner.py`）
