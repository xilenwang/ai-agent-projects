"""核心数据结构：引用、结论、调研产出、报告，以及 Markdown/JSON 渲染。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit


def normalize_url(url: str) -> str:
    """规范化 URL 用于去重/来源校验：小写协议与主机、去 fragment、去尾斜杠。"""
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/")
    if scheme and netloc and not path:
        path = "/"
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def _dedupe_citations(citations: list["Citation"], allowed: set[str] | None = None) -> list["Citation"]:
    """按规范化 URL 去重（可选仅保留 allowed 集合中的来源）。"""
    if allowed is not None:
        allowed = {normalize_url(url) for url in allowed if normalize_url(url)}
    seen: set[str] = set()
    result: list["Citation"] = []
    for citation in citations:
        key = normalize_url(citation.url)
        if not key or (allowed is not None and key not in allowed):
            continue
        if key in seen:
            continue
        seen.add(key)
        result.append(citation)
    return result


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
    sources: list[str] = field(default_factory=list)  # 本轮搜索/抓取实际接触过的来源 URL

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典，便于传给综合员。"""
        return {
            "question": self.question,
            "claims": [c.to_dict() for c in self.claims],
            "sources": list(self.sources),
        }

    @classmethod
    def from_submission(cls, question: str, args: dict) -> "Finding":
        """根据 submit_findings 工具调用的参数构造 Finding。"""
        return cls(
            question=str(args.get("question") or question).strip(),
            claims=[Claim.from_dict(c) for c in (args.get("claims") or [])],
        )

    def filter_citations(self, allowed_urls: set[str] | None) -> "Finding":
        """只保留来源 URL 在 allowed 集合内的引用；None 表示不限制。"""
        if allowed_urls is None:
            return Finding(
                question=self.question,
                claims=list(self.claims),
                raw=self.raw,
                sources=list(self.sources),
            )
        claims = [
            Claim(text=claim.text, citations=_dedupe_citations(claim.citations, allowed_urls))
            for claim in self.claims
        ]
        return Finding(question=self.question, claims=claims, raw=self.raw, sources=list(self.sources))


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

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {
            "title": self.title,
            "sections": [section.to_dict() for section in self.sections],
        }

    def to_json(self, indent: int = 2) -> str:
        """渲染结构化报告的 JSON 字符串。"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def filter_citations(self, allowed_urls: set[str]) -> "Report":
        """返回仅保留 allowed 来源引用的新报告（用于防止综合员新增幻觉来源）。"""
        return Report(
            title=self.title,
            sections=[
                Section(
                    heading=section.heading,
                    claims=[
                        Claim(
                            text=claim.text,
                            citations=_dedupe_citations(claim.citations, allowed_urls),
                        )
                        for claim in section.claims
                    ],
                )
                for section in self.sections
            ],
        )

    def to_markdown(self) -> str:
        """渲染带编号引用、标题与支撑片段的 Markdown 报告。"""
        refs: list[dict] = []  # 有序去重引用，保留首次出现的标题/片段

        def cite_index(citation: Citation) -> int:
            """返回 URL 对应的引用编号（1-based），首次出现时分配新编号。"""
            key = normalize_url(citation.url)
            for i, ref in enumerate(refs):
                if ref["key"] == key:
                    return i + 1
            refs.append(
                {
                    "key": key,
                    "url": citation.url,
                    "title": citation.title,
                    "snippet": citation.snippet,
                }
            )
            return len(refs)

        lines = [f"# {self.title}", ""]
        for sec in self.sections:
            lines.append(f"## {sec.heading}")
            for c in sec.claims:
                valid = [ci for ci in c.citations if normalize_url(ci.url)]
                if valid:
                    marks = "".join(f"[{cite_index(ci)}]" for ci in valid)
                else:
                    marks = " ⚠️[未标注来源]"
                lines.append(f"- {c.text} {marks}".rstrip())
            lines.append("")
        if refs:
            lines.append("## 参考来源")
            for i, ref in enumerate(refs):
                title = ref["title"] or "（无标题）"
                lines.append(f"[{i + 1}] {title} — {ref['url']}")
                if ref["snippet"]:
                    lines.append(f"    > {ref['snippet']}")
        lines.append("")
        return "\n".join(lines)

    def citation_count(self) -> int:
        """统计报告中的引用总次数。"""
        return sum(len(c.citations) for s in self.sections for c in s.claims)

    def claim_count(self) -> int:
        """统计报告中的结论总条数。"""
        return sum(len(s.claims) for s in self.sections)

    def source_count(self) -> int:
        """统计去重后的来源 URL 数量。"""
        return len(
            {
                normalize_url(citation.url)
                for s in self.sections
                for claim in s.claims
                for citation in claim.citations
                if normalize_url(citation.url)
            }
        )
