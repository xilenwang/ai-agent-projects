"""工作流、引用来源校验与报告生成测试。"""
from __future__ import annotations

import json
import unittest

from agent_framework import MockLLM
from main import build_mock_workflow
from research_agent import ResearchWorkflow
from research_agent.config import ResearchConfig
from research_agent.tools import MockSearch, SearchResult


class MockWorkflowTests(unittest.TestCase):
    def test_mock_workflow_end_to_end(self):
        report = build_mock_workflow().run("多智能体协作")
        self.assertEqual(report.claim_count(), 3)
        self.assertEqual(report.citation_count(), 3)
        self.assertEqual(report.source_count(), 2)
        self.assertIn("Multi-agent system", report.to_markdown())


class CitationProvenanceTests(unittest.TestCase):
    def test_researcher_and_synthesizer_filter_unknown_urls(self):
        valid_url = "https://example.test/valid"
        fake_url = "https://example.test/fake"
        search = MockSearch(
            results={"q": [SearchResult("Valid", valid_url, "valid snippet")]},
            pages={"Valid": "valid page"},
        )
        researcher_llm = MockLLM([
            {
                "content": "",
                "tool_calls": [
                    {"id": "1", "name": "web_search", "arguments": {"query": "q"}}
                ],
            },
            {
                "content": "",
                "tool_calls": [
                    {
                        "id": "2",
                        "name": "submit_findings",
                        "arguments": {
                            "question": "q",
                            "claims": [
                                {
                                    "text": "结论",
                                    "citations": [
                                        {"url": valid_url, "title": "Valid", "snippet": "valid snippet"},
                                        {"url": fake_url, "title": "Fake", "snippet": "fake"},
                                    ],
                                }
                            ],
                        },
                    }
                ],
            },
        ])
        report_json = {
            "title": "T",
            "sections": [
                {
                    "heading": "S",
                    "claims": [
                        {
                            "text": "最终结论",
                            "citations": [
                                {"url": valid_url, "title": "Valid", "snippet": "valid snippet"},
                                {"url": fake_url, "title": "Fake", "snippet": "fake"},
                            ],
                        }
                    ],
                }
            ],
        }
        wf = ResearchWorkflow(
            search,
            config=ResearchConfig(max_questions=1, max_workers=1),
            decomposer_llm=MockLLM([{"content": json.dumps(["q"])}]),
            synthesizer_llm=MockLLM([{"content": json.dumps(report_json)}]),
            researcher_llm_factory=lambda i, q: researcher_llm,
        )
        report = wf.run("topic")
        citations = report.sections[0].claims[0].citations
        self.assertEqual([c.url for c in citations], [valid_url])
        self.assertEqual(report.source_count(), 1)


if __name__ == "__main__":
    unittest.main()
