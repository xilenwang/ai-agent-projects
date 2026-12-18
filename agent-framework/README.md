# 极简多智能体协作框架（人机协同版）

一个「属于你自己」的、可扩展的多智能体协作框架：任务被**拆分并派发**给不同智能体（支持 **DAG 并行调度**），关键节点由**人类把关、随时介入与改派**，组件**声明式、可插拔**（`AgentSpec` + `Framework` + `Registry`），并带一个零依赖可视化看板。

纯 Python 标准库实现，**无需安装任何第三方依赖**，接 DeepSeek / OpenAI / Qwen 等任意 OpenAI 兼容 API。

附带本地 MCP stdio 客户端、运行追踪/指标、LLM/反思/SOP 三种规划策略，以及标准库单元测试。

## 架构

```
                    ┌─────────────────────────────┐
                    │       Orchestrator 编排器     │  规划 → 按依赖派发 → 汇总
                    └──────────────┬──────────────┘
          ┌────────────────────────┼────────────────────────┐
          ▼                        ▼                        ▼
   ┌────────────┐          ┌────────────┐          ┌────────────┐
   │ researcher │          │   writer   │          │  reviewer  │   每个 Agent = 角色 + 工具 + 记忆
   └─────┬──────┘          └─────┬──────┘          └─────┬──────┘
         │        工具/记忆        │                        │ human_approval
         └────────────────────────┼────────────────────────┘
                                  ▼
                    ┌─────────────────────────────┐
                    │     ControlPlane 控制面      │  审批闸门 · 介入 · 改派 · 状态/日志
                    └──────────────┬──────────────┘
                     ┌─────────────┴─────────────┐
                     ▼                           ▼
              终端控制台 (stdin)            可视化看板 (HTTP)
```

## 目录结构

```
agent-framework/
├── demo.py                       # 可运行的示例入口
├── requirements.txt
├── tests/                        # 标准库 unittest 单元测试
├── docs/
│   └── architecture.md           # 架构设计文档（大框架蓝图）
└── agent_framework/
    ├── __init__.py               # 顶层 API
    ├── config.py                 # 全局配置（LLM 等）
    ├── core/                     # 核心层：模型 / 智能体 / 编排器
    ├── planning/                 # 规划层：任务拆分策略
    ├── execution/                # 执行层：调度派发 / 重试
    ├── tools/                    # 工具层：注册 / MCP
    ├── memory/                   # 记忆层：短期 / 向量
    ├── hitl/                     # 人机协作层：审批 / 介入 / 改派
    ├── serve/                    # 服务层：看板 / REST
    ├── observability/            # 可观测层：追踪 / 指标
    └── evaluation/               # 评估层
```

## 快速开始

```bash
cd agent-framework

# 1) 无密钥端到端验证（mock 模型 + 自动审批 + 演示介入）
python demo.py --mock --auto

# 2) 交互式（终端手动批准/拒绝/介入）
python demo.py --mock

# 3) 带可视化看板（浏览器打开 http://127.0.0.1:8765）
python demo.py --mock --dashboard
```

接入真实模型（PowerShell）：

```powershell
$env:LLM_BASE_URL="https://api.deepseek.com"
$env:LLM_API_KEY="sk-..."
$env:LLM_MODEL="deepseek-chat"
python demo.py --dashboard
```

| 环境变量 | 说明 | 默认 |
| --- | --- | --- |
| `LLM_BASE_URL` | OpenAI 兼容端点 | `https://api.deepseek.com` |
| `LLM_API_KEY` | 密钥 | 空 |
| `LLM_MODEL` | 模型名 | `deepseek-chat` |
| `LLM_MAX_RETRIES` | 网络/5xx/429 重试次数 | `1` |
| `LLM_RETRY_BACKOFF_SECONDS` | 重试退避基数（秒，指数增长） | `0.5` |

## 三种人机协作

1. **审批闸门**：Agent 调用 `human_approval` 工具 → 在 `ControlPlane.request_approval` 阻塞 → 看板/终端点「批准/拒绝」后才继续。
2. **随时介入**：向某 Agent 注入 `message`，它在下一轮循环以 `[人类介入] ...` 形式收到并据此调整。
3. **改派**：注入 `redirect`，Agent 以 `[人类改派指令] ...` 形式收到。

## 模块化组装（声明式）

智能体用 `AgentSpec` 声明，组件按名字从注册表创建，全部由 `Framework` 依赖注入装配：

```python
from agent_framework import AgentSpec, Framework, FrameworkConfig, LLMClient, LLMConfig

llm = LLMClient(LLMConfig.from_env())   # 读 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL

fw = Framework(FrameworkConfig(
    agents=[
        AgentSpec("researcher", "调研员", "你是调研员……",
                  capabilities=["信息收集", "要点提炼"], tools=["calculator"]),
        AgentSpec("writer", "写手", "你是写手……",
                  capabilities=["写作", "润色"], tools=["write_file"]),
    ],
    llm=llm,
    scheduler_type="dag",               # "sequential" 或 "dag"
))
result = fw.run("写一篇……")
```

换规划器 / 调度器 / 智能体 = 改 `FrameworkConfig` 或 `Registry.register(...)`，无需改动框架代码。

## 可观测性

`Framework` 默认创建 `tracer` 与 `metrics`，`Agent` 会记录每次 LLM/工具调用的 Span、耗时与 token 用量：

```python
result = fw.run("分析某个问题")
print(fw.metrics.to_dict())          # LLM/tool 次数、token、按 agent 明细
fw.tracer.export_json("trace.json")  # 可选：导出完整 Span 追踪
```

也可以通过 `FrameworkConfig(tracer=..., metrics=...)` 传入外部收集器。`shared_tools` 现在会合并进每个智能体的工具集；`human_approval` 仍通过控制面阻塞等待审批。

## 如何扩展

- **加一个智能体**：往 `agents` 列表加一个 `AgentSpec(...)`，规划器会自动拿到它的角色/能力描述。
- **加一个工具**：在 `tools/registry.py` 里定义 schema + 函数，注册进 `build_registry`。
- **接 MCP**：用 `MCPClient([命令, ...], registry).connect()` 启动本地 MCP server，自动注册其 `tools/list` 工具。
- **换调度器 / 规划器**：改 `FrameworkConfig` 的 `scheduler_type` / `planner_type`，或 `Registry.register(...)` 新增组件。
- **换场景**：改 `demo.py` 里的 `TASK`、`PLAN` 和智能体阵容即可。
- **加记忆**：`Agent.memory` 已预留 `history` / `notes`，可扩展为长期向量记忆。

## 规划策略

- `LLMPlanner`（默认）：一次 LLM 规划 + JSON 解析重试 + 顺序回退。
- `ReflectPlanner`：先生成初始计划，再让模型审阅依赖与分工并返回修订计划。
- `SopPlanner`：按预定义 SOP 模板做确定性规划，不依赖 LLM，适合稳定可复现的流程。

通过 `FrameworkConfig(planner_type="reflect")` 或 `planner_type="sop"` 切换；SOP 模式需要传 `planner_kwargs={"sop": ...}`。

## 测试

```bash
cd agent-framework
python -m unittest discover -s tests -v
```

测试覆盖 LLM 配置/重试、智能体工具循环、Span/指标、计划校验、DAG 并行与环检测、审批控制面、工具安全、MCP stdio 客户端、重试策略、LLM/反思/SOP 规划器。

## 下一步路线图

- [x] 依赖图（DAG）并行执行 + 环检测
- [x] 规划器花名册携带角色 / 能力描述
- [x] JSON 解析失败重试
- [x] 追踪与 token / 成本指标
- [x] SOP 模板规划 + 反思重规划
- [x] 本地 MCP stdio 客户端
- [ ] 长期记忆 + 向量检索
- [ ] 递归分解（RecursivePlanner）
- [ ] 多用户看板 + 审批历史
