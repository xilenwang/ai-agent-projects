"""评测指标测试。"""
from __future__ import annotations

import unittest

from research_agent.models import Citation, Claim, Report, Section  # 先触发 agent-framework 路径注入
from agent_framework import MockLLM
from eval.metrics import citation_coverage, judge_coverage, judge_faithfulness


def sample_report() -> Report:
    return Report(
        "T",
        [
            Section(
                "S",
                [
                    Claim("a", [Citation("https://x.test", "x", "support")]),
                    Claim("b", []),
                ],
            )
        ],
    )


class EvalMetricTests(unittest.TestCase):
    def test_citation_coverage(self):
        result = citation_coverage(sample_report())
        self.assertEqual(result["total_claims"], 2)
        self.assertEqual(result["cited_claims"], 1)
        self.assertAlmostEqual(result["citation_coverage"], 0.5)
        self.assertEqual(citation_coverage(Report("empty"))["citation_coverage"], 0.0)

    def test_judge_coverage_handles_fenced_json(self):
        llm = MockLLM([{"content": "```json\n[1, 0]\n```"}])
        self.assertAlmostEqual(judge_coverage(sample_report(), ["f1", "f2"], llm), 0.5)
        self.assertEqual(judge_coverage(sample_report(), [], llm), 0.0)
        self.assertEqual(judge_coverage(sample_report(), ["f1", "f2"], None), 0.0)

    def test_judge_faithfulness(self):
        llm = MockLLM([{"content": "1"}])
        self.assertAlmostEqual(judge_faithfulness(sample_report(), llm), 1.0)
        llm = MockLLM([{"content": "0"}])
        self.assertAlmostEqual(judge_faithfulness(sample_report(), llm), 0.0)
        self.assertEqual(judge_faithfulness(sample_report(), None), 0.0)


if __name__ == "__main__":
    unittest.main()
