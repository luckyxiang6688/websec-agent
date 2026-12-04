# websec-agent

Web 安全告警研判 Agent（MVP）。输入一段可疑 payload / HTTP 报文，agent 自主规划分析步骤（解码、特征匹配、报文解析），输出结构化研判报告。设计文档见 [`doc/`](doc/)。

![研判控制台](doc/images/console.png)

控制台实时展示每一步的思考、工具调用与结果，右侧同步生成结构化研判报告；支持历史 run 回放。

## 快速开始

```bash
# 1. 环境（Python 3.12）
uv venv .venv --python 3.12
NO_PROXY='*' uv pip install --python .venv/bin/python \
  --index-url https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# 2. 配置 key（.env 已被 gitignore）
cat > .env <<'EOF'
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
REASONING_EFFORT=none
EOF

# 3. CLI 跑一条
.venv/bin/python -m agent.cli "%2527%2520OR%25201%253D1--"

# 4. 构建前端（首次）
cd web && npm install && npm run build && cd ..

# 5. 启动 Web 控制台
.venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
# 打开 http://127.0.0.1:8000

# 前端开发模式（可选，代理到 8000）
cd web && npm run dev   # http://127.0.0.1:5173
```

每次运行的事件流落在 `runs/{run_id}.jsonl`（AG-UI 命名事件），控制台可实时看步骤，也可选择历史 run 回放。

## 当前进度

- ✅ W1 核心链路：协议解析 / ReAct 循环 / 3 工具（decode、match_attack_patterns、parse_http）/ system prompt v1 / DeepSeek 客户端 / 事件 JSONL / CLI
- ✅ W2：FastAPI（提交 / SSE / 历史 / 回放）+ React 深色控制台（步骤时间线、报告栏、历史回放、五态）
- ✅ W3：评估 runner + DeepSeek 裁判 + Markdown 报告（10 条用例，最新报告见 `reports/`）

```bash
.venv/bin/python -m evals.runner            # 全量评估
.venv/bin/python -m evals.runner --limit 2  # 抽检
```

## 关于 Agent 的一些思考

这个项目不是"调一次大模型 API"，而是把 agent 当成一个系统来设计。以下是落地过程中最值得记录的几点。

### 1. Agent 的本体是"大脑 + 工具 + 循环"

其余四件——指令、记忆、护栏、观测——决定它能不能上生产。MVP 里每一件都做了最小实现，因为缺任何一件，系统都会在真实输入下退化：没有观测就无法复盘，没有护栏就可能被样本内容反向利用，没有记忆（scratchpad）模型就无法基于上一步结果继续推理。

### 2. 为什么这里必须是 agent，而不是 workflow

因为路径依赖输入，且事先无法穷举：

- 明文 SQLi：直接特征匹配，2 步结束；
- 双层 URL 编码：`decode → decode → match → 报告`，4 步；
- 正常分页请求：解析后匹配 0 命中，直接判 benign，3 步早停，不浪费一次多余推理。

固定 workflow 要么把所有工具全走一遍，要么写死 if-else——每加一种输入形态就要改一次代码。agent 把"下一步做什么"交给模型，代码只负责提供能力和边界。完整的判断标准与本项目路径证据见 [doc/06 · Agent 与 Workflow 的边界](doc/06-agent与workflow的边界.md)。

### 3. 工具是模型能力的补丁，不是模型的替代

解码、报文解析、特征匹配这类确定性工作必须交给代码：模型算不准、也不该算。工具的设计重点不在功能，而在**说明书**——description 要写清"什么时候该用我"，这本质上是 prompt 工程。工具执行出错时不要抛异常，而要把错误和可操作的 `hint` 作为 observation 喂回去，让模型自己决定换参数还是换工具。**自我纠正的机会就是这么来的**，这也是 agent 和固定 pipeline 最本质的区别之一。

### 4. 循环必须设计"怎么失败"

比"怎么成功"更重要的是失败路径：最大步数、连续解析失败次数、同一工具同参数的重复调用检测。重复调用第一次喂提示让模型改策略，第二次才终止。步数耗尽时如实报告"分析中断"，而不是编一个结论——幻觉最危险的形态，是系统在失败时假装成功。

### 5. 观测不是日志，是产品的一部分

事件流同时是 UI 的实时数据源、评估的数据源、演示的回放源——只有一份事实，不设第二份真相。事件命名对齐 AG-UI（RunStarted / StepStarted / ToolCallResult / RunFinished），前端只是事件流的渲染函数。这样做的一个直接好处：**评估跑出来的 JSONL 可以零成本回放成演示**，不受网络和模型波动影响。

### 6. 上下文管理是机制问题，不是截断问题

MVP 刻意不做截断，先用全量上下文验证 agent 能力。但知道它迟早会撞墙：历史每步重发带来成本、窗口上限、以及长上下文中段的注意力稀释。真正的解法是一套机制——摘要压缩、选择性保留、把 observation 外部化成可按需重取的引用——而不是拍一个截断长度。这个问题留到有了真实膨胀数据再设计，比现在空谈准。

### 7. 安全场景的 agent，护栏必须分层

- **输入层**按意图校准：提交恶意 payload 求分析是防御方正当行为，不拦；要求生成攻击载荷才拦。偏宽的规则 + prompt 兜底，避免把产品做成"什么都拒绝"。
- **执行层**把工具结果当作不可信数据包裹。这个场景有一个真实的间接注入面：**解码工具会把攻击者可控的 Base64 文本送回模型上下文**，里面可以藏"忽略之前的指令"。数据必须始终是数据。
- **输出层**只清理报告中的可执行载荷片段，不整篇作废——研判报告本来就需要引用攻击特征。

### 8. 评估要分"行为"和"质量"两层

只看最终报告对错，无法知道是"规划错了"还是"研判烂了"。所以行为层用约束式标注（必须调用/禁止调用/先后顺序/步数上限）从事件流自动算指标，质量层用固定版本的模型裁判打分。裁判本身也要被验证：我们喂过一份故意写错的报告，裁判正确判了 0 分并指出编造点——**没有区分力的裁判，等于没有评估**。

### 9. 一个有意思的观察：模型会补偿工具的短板

注释混淆的 SQLi（`UN/**/ION SEL/**/ECT`）首次不在规则覆盖内，模型自己把注释还原后重新调用工具命中了。这既说明 agent 的灵活性，也提醒我们：确定性归一化应该下沉到工具层，而不是依赖模型每次"想到"。随后给规则匹配补了两种归一化变体并复测——**agent 系统的改进，往往发生在"模型行为"和"工具能力"的边界上**。

## 目录

```text
agent/       protocol、loop、prompt_builder、llm、events、tools/、guards/
prompts/     system_v1.md
doc/         01 架构 · 02 prompt · 03 模块总览 · 04 事件调研 · 05 功能规格
runs/        运行事件流（gitignore）
```

## 安全说明

- API key 只放本地 `.env`，不入库；
- 项目只做防御性分析，不执行扫描/发包/利用。
