# AI Agent Projects

两个以纯 Python 标准库实现的多智能体项目：一个可复用的协作框架，以及建立在它之上的深度调研 Agent。

## 项目一览

| 项目 | 目录 | 核心能力 |
| --- | --- | --- |
| 多智能体协作框架 | [`agent-framework/`](agent-framework/) | 任务拆解、DAG 并行调度、工具调用、人机协作（审批/介入/改派）、Web 看板 |
| 深度调研 Agent | [`deep-research/`](deep-research/) | 拆解 → 并行调研 → 引用溯源 → 结构化报告，内置评测 |

## 1. 多智能体协作框架

- 分层架构：`core / planning / execution / tools / memory / hitl / serve / observability / evaluation`
- `Planner` 与 `Scheduler` 解耦，支持 **DAG 依赖调度**、环检测与顺序调度两种模式
- 声明式 `AgentSpec` + `Registry`，规划器、调度器等组件可按名字替换
- 人机协作控制面：审批闸门、实时介入、改派指令
- 零依赖 Web 看板，可直接在浏览器查看智能体状态和事件日志
- 运行追踪与指标：LLM/工具 Span、token 用量与按智能体统计
- 可插拔规划：LLM 规划、反思审阅、SOP 模板规划
- 本地 MCP stdio 客户端，可把外部 MCP server 的工具注册进工具层

```bash
cd agent-framework
python demo.py --mock --auto         # 无密钥端到端演示
python demo.py --mock --dashboard    # 查看 Web 看板
```

```bash
# 接入真实模型（DeepSeek / OpenAI / Qwen 等 OpenAI 兼容接口）
export LLM_BASE_URL=https://api.deepseek.com
export LLM_API_KEY=sk-...
export LLM_MODEL=deepseek-chat
python demo.py --dashboard
```

## 2. 深度调研 Agent

- 多智能体流水线：`Decomposer`（拆解）→ 多个 `Researcher`（并行搜索/抓取）→ `Synthesizer`（综合）
- 基于 Function Calling 实现工具循环：`web_search`、`fetch_page`、`submit_findings`
- 引用溯源：通过 JSON Schema 要求每条结论附来源 URL 与原文片段，报告自动生成编号引用表
- 评测：引用覆盖率、事实覆盖率、忠实度（反幻觉），支持多次运行取平均
- 中英文 Wikipedia 搜索后端；mock 模式可无密钥、无网络验证全链路
- 来源门禁：引用 URL 必须来自本轮搜索/抓取接触过的来源；综合员不能新增来源
- 结构化 JSON 报告输出（`--json`）

```bash
cd deep-research
python main.py "多智能体协作" --mock
python eval/run_eval.py --mock
```

真实模式只需要设置 `LLM_API_KEY`（可同时设置 `LLM_BASE_URL`、`LLM_MODEL`）：

```bash
python main.py "图灵测试是什么"
python eval/run_eval.py --runs 2 --save
```

评测结果与样例报告见 [`deep-research/README.md`](deep-research/README.md) 和 [`deep-research/output/`](deep-research/output/)。

## 环境要求

- Python 3.10 及以上
- 两个项目均只使用 Python 标准库；真实运行需要可访问的 OpenAI 兼容 LLM API
- 无需 `pip install`

## 测试

```bash
cd agent-framework && python -m unittest discover -s tests -v
cd ../deep-research && python -m unittest discover -s tests -v
```

当前测试覆盖 LLM 重试/配置、智能体循环、Span/指标、计划校验、DAG 并行/环检测、审批控制面、工具安全、MCP stdio 客户端、规划器、来源过滤、mock 工作流和评测指标。

## 结构

```
.
├── agent-framework/   # 多智能体协作框架
└── deep-research/     # 基于框架实现的深度调研 Agent
```

## 开发说明

本仓库的代码在 DeepSeek、ChatGPT 等 AI 编程工具辅助下完成；作者负责需求定义、方案选择、测试验证与文档整理。

更多细节：

- 框架设计：[`agent-framework/docs/architecture.md`](agent-framework/docs/architecture.md)
- 深度调研设计与评测：[`deep-research/README.md`](deep-research/README.md)
- 测试：两个项目均提供 `tests/`，使用标准库 `unittest`，无需安装测试依赖。
