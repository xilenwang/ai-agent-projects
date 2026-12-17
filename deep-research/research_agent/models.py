"""核心数据结构：引用、结论、调研产出、报告，以及 Markdown 渲染。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Citation:
    """一条结论引用的来源。"""
    url: str
    title: str = ""
    snippet: str = ""  # 支撑该结论的原文片段

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {"url": self.url, "title": self.title, "snippet": self.snippet}

    @classmethod
    def from_dict(cls, d: dict) -> "Citation":
        """从 JSON 字典重建 Citation，并清洗字符串字段。"""
        return cls(
            url=str(d.get("url", "")).strip(),
            title=str(d.get("title", "")).strip(),
            snippet=str(d.get("snippet", "")).strip(),
        )


@dataclass
class Claim:
    """报告中的一条结论，附引用。"""
    text: str
    citations: list[Citation] = field(default_factory=list)

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {"text": self.text, "citations": [c.to_dict() for c in self.citations]}

    @classmethod
    def from_dict(cls, d: dict) -> "Claim":
        """从 JSON 字典重建 Claim 及其引用列表。"""
        return cls(
            text=str(d.get("text", "")).strip(),
            citations=[Citation.from_dict(c) for c in (d.get("citations") or [])],
        )


@dataclass
class Finding:
    """一个调研员针对某个子问题的产出。"""
    question: str
    claims: list[Claim] = field(default_factory=list)
    raw: str = ""  # 结构化提交失败时的兜底文本

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典，便于传给综合员。"""
        return {"question": self.question, "claims": [c.to_dict() for c in self.claims]}

    @classmethod
    def from_submission(cls, question: str, args: dict) -> "Finding":
        """根据 submit_findings 工具调用的参数构造 Finding。"""
        return cls(
            question=str(args.get("question") or question).strip(),
            claims=[Claim.from_dict(c) for c in (args.get("claims") or [])],
        )


@dataclass
class Section:
    """报告中的一个章节。"""

    heading: str
    claims: list[Claim] = field(default_factory=list)

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {"heading": self.heading, "claims": [c.to_dict() for c in self.claims]}

    @classmethod
    def from_dict(cls, d: dict) -> "Section":
        """从 JSON 字典重建 Section。"""
        return cls(
            heading=str(d.get("heading", "")).strip(),
            claims=[Claim.from_dict(c) for c in (d.get("claims") or [])],
        )


@dataclass
class Report:
    """结构化调研报告：标题 + 若干章节。"""

    title: str
    sections: list[Section] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Report":
        """从综合员输出的 JSON 重建报告。"""
        return cls(
            title=str(d.get("title", "")).strip(),
            sections=[Section.from_dict(s) for s in (d.get("sections") or [])],
        )

    def to_markdown(self) -> str:
        """渲染带引用编号的 Markdown 报告。"""
        refs: list[dict] = []  # 有序去重 URL

        def cite_index(url: str) -> int:
            """返回 URL 对应的引用编号（1-based），首次出现时分配新编号。"""
            for i, r in enumerate(refs):
                if r["url"] == url:
                    return i + 1
            refs.append({"url": url, "title": ""})
            return len(refs)

        lines = [f"# {self.title}", ""]
        for sec in self.sections:
            lines.append(f"## {sec.heading}")
            for c in sec.claims:
                if c.citations:
                    marks = "".join(f"[{cite_index(ci.url)}]" for ci in c.citations)
                else:
                    marks = " ⚠️[未标注来源]"
                lines.append(f"- {c.text} {marks}".rstrip())
            lines.append("")
        if refs:
            lines.append("## 参考来源")
            for i, r in enumerate(refs):
                lines.append(f"[{i + 1}] {r['url']}")
        lines.append("")
        return "\n".join(lines)

    def citation_count(self) -> int:
        """统计报告中的引用总次数。"""
        return sum(len(c.citations) for s in self.sections for c in s.claims)

    def claim_count(self) -> int:
        """统计报告中的结论总条数。"""
        return sum(len(s.claims) for s in self.sections)
