"""运行评测：对每个主题跑 N 遍，输出三项指标的平均值并可选存盘。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from research_agent import ResearchWorkflow  # noqa: E402  先导入以注入 agent-framework 路径
from research_agent.config import ResearchConfig  # noqa: E402
from research_agent.tools import WikipediaSearch  # noqa: E402
from agent_framework import LLMClient, LLMConfig  # noqa: E402
from eval.dataset import EVAL_TOPICS  # noqa: E402
from eval.metrics import citation_coverage, judge_coverage, judge_faithfulness  # noqa: E402


def run_once(topic: str, facts, make_workflow, judge) -> dict:
    """运行单次评测并返回各项指标（平均前的一次样本）。"""
    report = make_workflow().run(topic)
    cc = citation_coverage(report)
    return {
        "claims": cc["total_claims"],
        "cited": cc["cited_claims"],
        "cc": cc["citation_coverage"],
        "cov": judge_coverage(report, facts, judge),
        "faith": judge_faithfulness(report, judge),
    }


def avg(xs) -> float:
    """计算列表平均值，空列表返回 0.0。"""
    return sum(xs) / len(xs) if xs else 0.0


def main():
    """命令行入口：对每个评测主题运行 N 次，输出平均指标并可保存结果。"""
    ap = argparse.ArgumentParser(description="深度调研 Agent 评测")
    ap.add_argument("--mock", action="store_true", help="mock 模式（跳过 LLM 判断）")
    ap.add_argument("--runs", type=int, default=1, help="每个主题运行次数（取平均，降低非确定性）")
    ap.add_argument("--save", action="store_true", help="把结果保存到 output/eval-results.md")
    args = ap.parse_args()

    judge = None
    if not args.mock:
        config = LLMConfig.from_env()
        if not config.api_key:
            print("真实评测需要 LLM_API_KEY。或加 --mock 只看引用覆盖。")
            sys.exit(1)
        judge = LLMClient(config)

    def make_workflow():
        """按模式构造工作流（mock 或真实）。"""
        if args.mock:
            from main import build_mock_workflow

            return build_mock_workflow()
        return ResearchWorkflow(WikipediaSearch(), llm=judge, config=ResearchConfig())

    header = f"{'主题':<26} {'结论':>5} {'引用':>5} {'引用覆盖':>8} {'事实覆盖':>8} {'忠实度':>8}"
    print(header)
    print("-" * len(header))
    rows = []
    for t in EVAL_TOPICS:
        samples = [run_once(t["topic"], t["facts"], make_workflow, judge)
                   for _ in range(max(1, args.runs))]
        r = {k: avg([s[k] for s in samples]) for k in ("claims", "cited", "cc", "cov", "faith")}
        rows.append((t["topic"], r))
        print(f"{t['topic']:<26} {r['claims']:>5.1f} {r['cited']:>5.1f} "
              f"{r['cc']:>8.0%} {r['cov']:>8.0%} {r['faith']:>8.0%}")

    if args.save:
        out = Path("output")
        out.mkdir(parents=True, exist_ok=True)
        lines = [
            "# 深度调研 Agent 评测结果", "",
            f"（每个主题运行 {args.runs} 次取平均；模型 deepseek-chat；搜索 en/zh Wikipedia）", "",
            "| 主题 | 结论 | 有引用 | 引用覆盖 | 事实覆盖 | 忠实度 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for topic, r in rows:
            lines.append(
                f"| {topic} | {r['claims']:.1f} | {r['cited']:.1f} | "
                f"{r['cc']:.0%} | {r['cov']:.0%} | {r['faith']:.0%} |"
            )
        (out / "eval-results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n结果已保存: output/eval-results.md")


if __name__ == "__main__":
    main()
