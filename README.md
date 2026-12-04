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
