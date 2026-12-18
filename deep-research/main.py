"""Deep Research Mini —— CLI 入口。

用法：
  python main.py "多智能体协作是什么"            # 真实模式（需 LLM_API_KEY + 网络）
  python main.py "多智能体协作是什么" --mock     # mock 模式（无密钥、无网络验证整条链路）
  python main.py "主题" --lang zh                # 用中文 Wikipedia
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from research_agent import ResearchWorkflow  # noqa: E402  先导入以注入 agent-framework 路径
from research_agent.config import ResearchConfig  # noqa: E402
from research_agent.tools import MockSearch, SearchResult, WikipediaSearch  # noqa: E402
from agent_framework import LLMClient, LLMConfig, MockLLM  # noqa: E402


# ---- mock 模式的确定性脚本 ----
MOCK_QUESTIONS = ["什么是多智能体系统", "多智能体协作常用哪些协议", "多智能体协作有哪些落地应用"]

MOCK_REPORT = {
    "title": "多智能体协作：概念、协议与应用",
    "sections": [
        {"heading": "基本概念", "claims": [
            {"text": "多智能体系统由多个相互交互的自治智能体组成，通过协作完成单个智能体难以完成的任务。",
             "citations": [{"url": "https://en.wikipedia.org/wiki/Multi-agent_system",
                            "title": "Multi-agent system",
                            "snippet": "A multi-agent system is a computerized system composed of multiple interacting intelligent agents."}]},
        ]},
        {"heading": "协作协议", "claims": [
            {"text": "MCP 用于连接智能体与工具，A2A 用于智能体之间的通信与协作。",
             "citations": [{"url": "https://en.wikipedia.org/wiki/Agent_communication_language",
                            "title": "Agent communication language",
                            "snippet": "Agent communication languages enable agents to exchange messages."}]},
        ]},
        {"heading": "落地应用", "claims": [
            {"text": "多智能体协作已应用于软件工程、机器人、调度等领域。",
             "citations": [{"url": "https://en.wikipedia.org/wiki/Multi-agent_system",
                            "title": "Multi-agent system",
                            "snippet": "Applications include robotics, software engineering and scheduling."}]},
        ]},
    ],
}


def make_mock_researcher_llm(question: str) -> MockLLM:
    """构造 mock 调研员脚本：依次调用 web_search、fetch_page、submit_findings。"""
    return MockLLM([
        {"content": "", "tool_calls": [{"id": "1", "name": "web_search",
                                        "arguments": {"query": question}}]},
        {"content": "", "tool_calls": [{"id": "2", "name": "fetch_page",
                                        "arguments": {"url": "https://en.wikipedia.org/wiki/Multi-agent_system",
                                                      "title": "Multi-agent system"}}]},
        {"content": "", "tool_calls": [{"id": "3", "name": "submit_findings", "arguments": {
            "question": question,
            "claims": [
                {"text": f"针对「{question}」的调研结论。",
                 "citations": [{"url": "https://en.wikipedia.org/wiki/Multi-agent_system",
                                "title": "Multi-agent system",
                                "snippet": "A multi-agent system is a computerized system composed of multiple interacting intelligent agents."}]},
            ],
        }}]},
    ])


def build_mock_workflow() -> ResearchWorkflow:
    """构造无密钥/无网络的 mock 工作流，用于验证完整链路。"""
    search = MockSearch(
        results={q: [
                    SearchResult("Multi-agent system",
                                 "https://en.wikipedia.org/wiki/Multi-agent_system",
                                 "A multi-agent system is a computerized system..."),
                    SearchResult("Agent communication language",
                                 "https://en.wikipedia.org/wiki/Agent_communication_language",
                                 "Agent communication languages enable agents to exchange messages."),
                ]
                 for q in MOCK_QUESTIONS},
        pages={
            "Multi-agent system": "A multi-agent system is a computerized system composed of multiple interacting intelligent agents.",
            "Agent communication language": "Agent communication languages enable agents to exchange messages.",
        },
    )
    return ResearchWorkflow(
        search,
        config=ResearchConfig(max_questions=3, max_workers=3),
        decomposer_llm=MockLLM([{"content": json.dumps(MOCK_QUESTIONS, ensure_ascii=False)}]),
        synthesizer_llm=MockLLM([{"content": json.dumps(MOCK_REPORT, ensure_ascii=False)}]),
        researcher_llm_factory=lambda i, q: make_mock_researcher_llm(q),
    )


def build_real_workflow(args) -> ResearchWorkflow:
    """根据环境变量与命令行参数构造真实模式工作流。"""
    config = LLMConfig.from_env()
    if not config.api_key:
        print("请先设置 LLM_API_KEY（以及可选的 LLM_BASE_URL / LLM_MODEL），或使用 --mock。")
        sys.exit(1)
    langs = [x.strip() for x in args.langs.split(",") if x.strip()]
    return ResearchWorkflow(
        WikipediaSearch(langs=langs),
        llm=LLMClient(config),
        config=ResearchConfig(max_questions=args.questions, max_workers=args.workers,
                              search_langs=langs, output_dir=args.output),
    )


def slugify(text: str) -> str:
    """把主题转换成适合作为文件名的 slug，保留中英文与数字。"""
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "-", text.strip()).strip("-")
    return s[:60] or "report"


def main():
    """命令行入口：解析参数、运行调研流程并保存 Markdown 报告。"""
    ap = argparse.ArgumentParser(description="Deep Research Mini")
    ap.add_argument("topic", nargs="?", default="多智能体协作是什么")
    ap.add_argument("--mock", action="store_true", help="用 mock 后端无密钥验证")
    ap.add_argument("--langs", default="en,zh", help="Wikipedia 语种，逗号分隔，默认 en,zh")
    ap.add_argument("--questions", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--output", default="output")
    ap.add_argument("--json", action="store_true", help="同时保存结构化报告 JSON")
    args = ap.parse_args()

    wf = build_mock_workflow() if args.mock else build_real_workflow(args)

    print(f"主题: {args.topic}")
    print(f"模式: {'mock' if args.mock else '真实'} | 拆解 {args.questions} 个子问题 | 并行 {args.workers} 路\n")

    t0 = time.time()
    report = wf.run(args.topic)
    elapsed = time.time() - t0

    md = report.to_markdown()
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{slugify(args.topic)}.md"
    path.write_text(md, encoding="utf-8")
    json_path = None
    if args.json:
        json_path = out_dir / f"{slugify(args.topic)}.json"
        json_path.write_text(report.to_json(), encoding="utf-8")

    print(md)
    print(
        f"\n统计: {report.claim_count()} 条结论 / {report.citation_count()} 处引用 / "
        f"{report.source_count()} 个来源 / 耗时 {elapsed:.2f}s"
    )
    print(f"报告已保存: {path}")
    if json_path:
        print(f"JSON 已保存: {json_path}")


if __name__ == "__main__":
    main()
