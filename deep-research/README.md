# Deep Research Mini —— 带引用溯源的深度调研 Agent

给定一个主题，自动完成 **拆解 → 并行调研 → 交叉综合 → 产出带引用来源的结构化报告**。
这是「Deep Research」方向的 mini 复现，核心卖点是**引用溯源**：报告里每一条结论都能回溯到来源 URL 和原文片段，并配有可量化的评测（引用覆盖率 / 事实覆盖率 / 忠实度）。

> 纯 Python 标准库实现，搜索走免费、无需密钥的 Wikipedia API；仅需一个 LLM API Key（DeepSeek/OpenAI/Qwen 等任意 OpenAI 兼容接口）即可完整运行。

## 特性

- **多智能体分工**：拆解员把主题拆成子问题，多个调研员**并行**搜索/抓取/提炼，综合员合并成文。
- **引用溯源**：结论用结构化 `submit_findings` 强制提交，每条结论必须带 `url + title + snippet`，报告末尾自动生成编号引用表。
- **可插拔搜索后端**：`WikipediaSearch`（免费）已实现，`MockSearch` 用于无网络测试，可扩展 Tavily/Serper 等。
- **可量化评测**：引用覆盖率、事实覆盖率、忠实度（反幻觉）三项指标，一键出汇总表。
- **复用自研 `agent-framework`**：模型层、工具层、控制面来自同仓库的多智能体框架。

## 快速开始

```bash
cd deep-research

# 1) 无密钥、无网络验证整条链路
python main.py "多智能体协作" --mock

# 2) 真实模式（需 LLM_API_KEY）
$env:LLM_BASE_URL="https://api.deepseek.com"
$env:LLM_API_KEY="sk-..."
$env:LLM_MODEL="deepseek-chat"
python main.py "图灵测试是什么"

# 3) 跑评测（真实模式会输出三项指标）
python eval/run_eval.py
```

## 工作流

```
主题 topic
   │  Decomposer（拆解员）
   ▼
子问题 [q1, q2, q3]
   │  Researcher × N（并行）
   │   web_search → fetch_page → submit_findings(claims + citations)
   ▼
Finding[]（带引用的结论）
   │  Synthesizer（综合员，只允许复用已有引用）
   ▼
Report（结构化） ──► Markdown 报告 + 编号引用表
```

## 评测指标

| 指标 | 含义 | 是否需要 LLM |
| --- | --- | --- |
| 引用覆盖率 | 有引用的结论占比（溯源完整度） | 否 |
| 事实覆盖率 | 参考事实被报告覆盖的比例 | 是（LLM 判官） |
| 忠实度 | 结论是否真被其引用片段支撑（反幻觉） | 是（LLM 判官） |

## 实验结果（真实运行：DeepSeek-chat + 中英 Wikipedia，每主题 2 次取平均）

| 主题 | 结论数 | 有引用 | 引用覆盖 | 事实覆盖 | 忠实度 |
| --- | --- | --- | --- | --- | --- |
| 图灵测试是什么 | 9.5 | 9.0 | 93% | 100% | 83% |
| Transformer 架构的核心思想 | 7.5 | 5.5 | 60% | 83% | 100% |
| 强化学习中的探索与利用权衡 | 6.5 | 0.5 | 12% | 0% | 50% |

> 完整评测数据见 [`output/eval-results.md`](output/eval-results.md)；样例报告见 [`output/图灵测试是什么.md`](output/图灵测试是什么.md)。
> **已知短板**：「强化学习」主题事实覆盖低——中文术语到英文词条的映射命中差，是后续重点改进项。

## 设计决策

1. **为什么用结构化工具调用来强制引用**：让调研员通过 `submit_findings` 的 function-call 提交结论，把「必须有引用」从提示词约束变成**结构化契约**，从机制上降低幻觉。
2. **为什么搜索后端可插拔**：搜索是易变依赖（Wikipedia 免费但覆盖窄、Tavily 质量高但收费），抽象成 `SearchBackend` 后按需切换。
3. **为什么并行调研 + 顺序综合**：调研是独立、可并行的 I/O 密集阶段；综合必须等全部材料到齐，是收敛阶段。
4. **为什么要评测**：Agent 类项目的可靠性靠「能说出准确率」证明，而不是「看起来能跑」。

## 目录结构

```
deep-research/
├── main.py                   # CLI 入口（mock / 真实）
├── research_agent/
│   ├── models.py             # Citation/Claim/Finding/Report + Markdown 渲染
│   ├── tools.py              # 搜索后端 + 抓取 + 工具注册
│   ├── agents.py             # Decomposer / Researcher / Synthesizer
│   ├── workflow.py           # 编排（并行调研）
│   └── config.py             # 配置
├── eval/
│   ├── dataset.py            # 评测集（主题 + 参考事实）
│   ├── metrics.py            # 三项指标
│   └── run_eval.py           # 评测入口
└── output/                   # 生成的报告
```

## 路线图

- [ ] 搜索后端扩展（Tavily / DuckDuckGo / 多源聚合）
- [ ] 多轮深度：对子问题递归下钻（`max_depth`）
- [ ] 忠实度评测自动化 + 评测报告导出
- [ ] 引用片段与结论的对齐校验（NLI 模型）
- [ ] Web 界面（复用 agent-framework 的看板）
