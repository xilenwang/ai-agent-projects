"""模型、引用去重与 Markdown/JSON 渲染测试。"""
from __future__ import annotations

import json
import unittest

from research_agent.models import (
    Citation,
    Claim,
    Finding,
    Report,
    Section,
    normalize_url,
)


class ModelTests(unittest.TestCase):
    def test_normalize_url_removes_fragment_and_trailing_slash(self):
        self.assertEqual(
            normalize_url("HTTPS://Example.COM/a/#frag"),
            "https://example.com/a",
        )
        self.assertEqual(normalize_url("https://en.wikipedia.org/wiki/X"), "https://en.wikipedia.org/wiki/X")
        self.assertEqual(normalize_url(""), "")

    def test_report_markdown_includes_titles_snippets_and_uncited_warning(self):
        report = Report(
            title="T",
            sections=[
                Section(
                    heading="S",
                    claims=[
                        Claim(
                            "a",
                            [Citation("https://x.test/1#frag", "Title1", "snippet1")],
                        ),
                        Claim("b", []),
                    ],
                )
            ],
        )
        md = report.to_markdown()
        self.assertIn("# T", md)
        self.assertIn("a [1]", md)
        self.assertIn("b  ⚠️[未标注来源]", md)
        self.assertIn("[1] Title1 — https://x.test/1#frag", md)
        self.assertIn("> snippet1", md)
        self.assertEqual(report.claim_count(), 2)
        self.assertEqual(report.citation_count(), 1)
        self.assertEqual(report.source_count(), 1)

    def test_filter_citations_and_json_roundtrip(self):
        finding = Finding(
            "q",
            [Claim("c", [Citation("https://ok.test/#x", "ok"), Citation("https://bad.test", "bad")])],
            sources=["https://ok.test/"],
        )
        filtered = finding.filter_citations({"https://ok.test"})
        self.assertEqual([c.url for c in filtered.claims[0].citations], ["https://ok.test/#x"])
        self.assertEqual(filtered.sources, ["https://ok.test/"])
        report = Report("t", [Section("s", filtered.claims)])
        data = json.loads(report.to_json())
        self.assertEqual(data["sections"][0]["claims"][0]["text"], "c")
        self.assertEqual(Report.from_dict(data).title, "t")


if __name__ == "__main__":
    unittest.main()
