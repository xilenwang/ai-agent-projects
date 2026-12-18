# 多智能体协作框架 · 架构设计

> 本文档是「大框架」的权威蓝图：定义分层、模块职责、关键接口与数据流。
> 核心链路已可运行；MCP、向量记忆、多通道等仍未实现的部分保留了接口，后续可继续扩展。

## 1. 定位

一个属于你自己的、可扩展的**多智能体协作框架**：把任务**拆分并派发**给不同智能体，
同时保持**人机协同**（审批闸门、随时介入、改派）。纯 Python 标准库实现，零第三方依赖。

## 2. 分层架构总览

```
                         ┌──────────────────────────┐
                         │       入口 / 服务层 serve │  CLI · 可视化看板 · REST
                         └─────────────┬────────────┘
                                       │ 提交 task
                         ┌─────────────▼────────────┐
                         │    core.Orchestrator     │  组合下面两层
                         └──────┬──────────────┬────┘
                    planning │（拆分）        │ execution（派发执行）
          ┌──────────────────▼──┐      ┌─────▼─────────────────┐
          │  规划层 planning     │      │  执行层 execution      │
          │  LLMPlanner          │      │  SequentialScheduler  │
          │  Reflect / SOP       │      │  DAGScheduler（并行）│
          │  Recursive（占位）   │      │  Retry（已实现）         │
          └──────────────────┬──┘      └─────┬─────────────────┘
                             │   list[Step]  │  逐个 agent.run()
                             └───────┬───────┘
                                     ▼
        ┌──────────┬──────────┬──────────────┬───────────────┐
        │ core.Agent│  tools   │   memory     │     hitl      │
        │ 工具循环   │ 工具注册 │  短期/向量    │  ControlPlane │
        └─────┬────┴────┬─────┴──────┬───────┴───────┬───────┘
              │         │            │               │ 审批/介入/改派
              ▼         ▼            ▼               ▼
        ┌──────────────────────────────────────────────────────┐
        │ 横向能力：observability（追踪/指标） · evaluation（评估）│
        └──────────────────────────────────────────────────────┘
```

## 3. 各层职责与关键接口

| 层 | 职责 | 关键类 / 接口 | 状态 |
| --- | --- | --- | --- |
| **core** | 模型、智能体、编排、组合根 | `LLMClient`、`Agent`、`Orchestrator`、`AgentSpec`、`Framework`、`Registry` | ✅ 已实现 |
| **planning** | 任务拆分（策略可插拔） | `Step`、`Planner`、`LLMPlanner`、`ReflectPlanner`、`SopPlanner`；`RecursivePlanner` | 🟡 Recursive 占位 |
| **execution** | 派发执行、失败处理 | `SequentialScheduler`、`DAGScheduler`（逐层并行）、`RetryPolicy` | ✅ 顺序 + DAG 并行已实现 |
| **tools** | 工具注册与连接 | `ToolRegistry`、`build_registry`、`MCPClient` | ✅ 注册/内置 + 本地 MCP stdio 客户端 |
| **memory** | 记忆 | `Memory`（短期）；`VectorStore`（长期） | 🟡 短期已实现，向量占位 |
| **hitl** | 人机协同 | `ControlPlane`（审批/介入/改派）；`Channel`（多通道） | 🟡 控制面已实现，多通道占位 |
| **serve** | 服务暴露 | `DashboardServer`；REST API | 🟡 看板已实现，REST 占位 |
| **observability** | 追踪与指标 | `Tracer`、`Span`、`RunMetrics` | ✅ 已实现并接入 Agent |
| **evaluation** | 评估与质量 | `Evaluator` | ⬜ 占位 |

> ✅ 已实现 · 🟡 部分实现（骨架 + 占位）· ⬜ 待实现

## 4. 一次运行的生命周期（数据流）

```
1. 入口把 task 交给 Orchestrator.run(task)
2. Orchestrator.planner.plan(task)         → list[Step]（拆分 + 派发）
3. Orchestrator.scheduler.run(steps, task) → 逐个 step 派发
4.   agent.run(prompt, context=前置结果)     → 工具循环
5.     llm.chat(messages, tools)            → content / tool_calls
6.     工具 human_approval                  → ControlPlane.request_approval（阻塞）
7.       人类在看板/终端批准/拒绝            → ControlPlane.resolve_approval
8.     循环直到无工具调用                    → 返回最终文本
9. 汇总 results = {step.id: 文本}
```

## 5. 关键数据模型

- **Step**：计划中的子任务 `{id, title, agent, task, depends_on[]}`，是拆分与派发的契约。
- **AgentSpec**：智能体声明式规格 `{name, role, system_prompt, capabilities[], tools[], model}`，运行时由 `Framework` 实例化。
- **Tool schema**：OpenAI function calling 格式 `{name, description, parameters}`。
- **ApprovalRecord**：审批闸门的挂起项 `{id, question, context, source, status}`。
- **Memory**：单智能体短期消息历史 + 长期笔记。

## 6. 当前实现边界（诚实清单）

| 项 | 现状 |
| --- | --- |
| 规划 | 单次 LLM 规划（角色/能力花名册 + JSON 解析重试）+ 顺序回退 |
| 派发 | 顺序 或 DAG 并行（逐层并行、环检测、可选重试） |
| 组合根 | `Framework` 从 `FrameworkConfig` 装配；`AgentSpec` 声明智能体；`Registry` 可插拔 |
| 记忆 | 短期，无长期/向量 |
| 可观测 | 事件日志 + Span 追踪 + token/工具调用指标（`Framework.tracer` / `Framework.metrics`） |
| MCP | 本地 stdio：initialize / tools/list / tools/call；SSE/远程传输未实现 |

这些是**后续「具体改进」的清单**，接口已就位，不阻塞大框架。

## 7. 后续里程碑（按优先级）

1. 长期记忆 + 向量检索
2. ✅ 追踪与 token/成本指标
3. MCP 工具接入
4. ✅ 反思重规划 / SOP 规划；递归分解（`RecursivePlanner`）待实现
5. 评估与输出自检
6. 扩展测试矩阵（当前已有标准库单元测试，覆盖核心执行链路）
