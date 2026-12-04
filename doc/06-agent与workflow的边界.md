# 06 · Agent 与 Workflow 的边界

> 2026-12-04。回答一个常被混用的问题：什么算 agent，什么只是 workflow？以及本项目为什么属于前者。

## 1. 权威定义

Anthropic《Building effective agents》（2024-12-19，anthropic.com/engineering/building-effective-agents）把两者都归入 *agentic systems*，但做了关键区分：

> **Workflows** are systems where LLMs and tools are orchestrated through **predefined code paths**.
> **Agents** are systems where LLMs **dynamically direct their own processes and tool usage**, maintaining control over how they accomplish tasks.

翻译：

- **Workflow**：LLM 和工具由**预先写死的代码路径**编排。开发者决定先做什么、后做什么、失败走哪个分支、什么时候结束；LLM 只负责填充某个节点。
- **Agent**：LLM 在运行时**动态决定自己的流程和工具使用**，掌握"怎么完成任务"的控制权；代码提供能力与边界，不规定路径。

一句话：**Workflow 是代码决定路径，Agent 是模型决定路径。**

## 2. 三个判断问题

| 问题 | 是 → Workflow | 是 → Agent |
|---|---|---|
| 下一步做什么，是否写死在代码里？ | 是 | 否，运行时由模型选 |
| 输入形态变化时，路径能否提前穷举？ | 能 | 不能，需要边看结果边决定 |
| 工具报错 / 无命中时，是否需要系统改变策略？ | 不需要 | 需要，模型自我纠正 |

只要"下一步"是模型根据上一步的 observation 决定的，就是 agent；如果"下一步"由 `if/else`、状态机或固定链决定，就是 workflow——即使里面调用了很多次 LLM。

## 3. 本项目的路径证据

同一入口，模型走出了不同路径（均来自 `runs/` 的真实 trace）：

| 输入 | 实际路径 | 步数 |
|---|---|---|
| 明文 SQLi | `match_attack_patterns → 报告` | 2 |
| 双层 URL 编码 | `decode → decode → match → 报告` | 4（层数事先未知） |
| HTTP 报文 | `parse_http → match → 报告` | 3 |
| 正常分页请求 | `parse_http → match 0 命中 → 直接判 benign` | 3（早停，不调用研判模型） |
| `parse_http` 失败 | 模型改用 `match_attack_patterns` | 3 |
| 注释混淆 SQLi | 规则未命中 → 模型自行归一化后重调工具 → 命中 | 3 |

这些路径不是 `if "%" in input: decode elif "HTTP/" in input: parse` 写出来的：

- 编码层数事先不知道，需要解一层、看结果、再决定要不要解第二层；
- 工具报错后要换策略，固定代码无法预知会报什么错；
- 正常请求要能主动早停，而不是把三个工具都跑一遍。

因此，控制流在模型手里，本项目是 agent。

## 4. 什么不算 agent

- 一次 LLM 调用（哪怕 prompt 很长）；
- 固定的 prompt chain / 固定顺序的工具调用；
- RAG 问答：检索 → 拼上下文 → 回答，路径固定，没有动态工具选择；
- 纯 `if/else` 编排的多步流程。

它们可以是"用了 LLM 的系统"，但不是 agent。区分标准始终是：**下一步由谁决定。**

## 5. 边界不是二元的：混合与约束

生产系统大多是混合体：

1. **外层 workflow + 内层 agent**：流程、审批、合规由代码保证，某个开放节点交给 agent；
2. **agent + 约束**：路径交给模型，但用最大步数、工具白名单、重复调用检测、分层护栏和终止条件把它关在盒子里。

本项目是第二种：`agent/loop.py` 只规定"最多 8 步、解析失败 3 次终止、同一调用重复 2 次终止"，不规定"先调哪个工具"；具体路径由模型在每一步根据 observation 选择。**自由度是设计出来的，不是放任的。**

## 6. 选型建议

| 场景特征 | 建议 |
|---|---|
| 步骤固定、合规要求高、成本敏感 | Workflow（可预测、易测试、便宜） |
| 输入形态开放、需要多步探索、需要自我纠正 | Agent（灵活，但必须配护栏与评估） |
| 大部分固定、少数节点开放 | 混合：外层 workflow，内层 agent |
| 单步就能完成 | 直接一次 LLM 调用，不必套 agent |

选 agent 的代价要提前算清：更高的 token 成本、更长的延迟、更难复现的行为，以及必须建立的事件流观测与评估体系。没有观测和评估的 agent，只是一个不可控的 prompt 循环。

## 7. 与本项目代码的对应

| 概念 | 代码位置 |
|---|---|
| 模型决定下一步 | `agent/loop.py`：每步调用 LLM，解析出 `action` 或 `final` |
| 工具能力边界 | `agent/tools/`：三个确定性工具，schema 即能力清单 |
| 约束与终止 | `agent/loop.py`：`MAX_STEPS`、`MAX_PARSE_FAILS`、`MAX_DUPLICATE` |
| 观测 | `agent/events.py`：AG-UI 命名事件流，JSONL + SSE 双写 |
| 评估 | `evals/runner.py`：行为层约束满足率 + 质量层裁判 |
