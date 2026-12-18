"""搜索与抓取工具：可插拔的搜索后端 + 注册进 agent-framework 的 ToolRegistry。"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

from agent_framework import ToolRegistry

_UA = {"User-Agent": "deep-research-demo/0.1 (educational)"}


@dataclass
class SearchResult:
    """一条搜索结果：标题、链接与摘要。"""

    title: str
    url: str
    snippet: str

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {"title": self.title, "url": self.url, "snippet": self.snippet}


def _get_json(url: str, params: dict) -> dict:
    """GET 请求并解析 JSON；用于 Wikipedia Web API。"""
    qs = urllib.parse.urlencode(params)
    req = urllib.request.Request(f"{url}?{qs}", headers=_UA)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _strip_tags(text: str) -> str:
    """去掉 Wikipedia 摘要中的 HTML 标签。"""
    return re.sub(r"<[^>]+>", "", text or "")


class WikipediaSearch:
    """免费、无需密钥、稳定的搜索后端，支持多语种（默认中英文，按 URL 去重）。"""

    def __init__(self, langs: list[str] | str = ("en", "zh")):
        """设置要搜索的 Wikipedia 语种列表。"""
        self.langs = [langs] if isinstance(langs, str) else list(langs)
        self.apis = {lang: f"https://{lang}.wikipedia.org/w/api.php" for lang in self.langs}

    def search(self, query: str, k: int = 3) -> list[SearchResult]:
        """按语种顺序搜索并合并结果（按 URL 去重），最多返回 k 条。"""
        results: list[SearchResult] = []
        seen: set[str] = set()
        for lang in self.langs:
            data = _get_json(self.apis[lang], {
                "action": "query", "list": "search", "srsearch": query,
                "srlimit": str(k), "format": "json",
            })
            for it in data.get("query", {}).get("search", []):
                title = it.get("title", "")
                slug = urllib.parse.quote(title.replace(" ", "_"))
                url = f"https://{lang}.wikipedia.org/wiki/{slug}"
                if url in seen:
                    continue
                seen.add(url)
                results.append(SearchResult(
                    title=title, url=url, snippet=_strip_tags(it.get("snippet", "")),
                ))
            if len(results) >= k:
                break
        return results[:k]

    def extract(self, title: str, max_chars: int = 4000) -> str:
        """按语种顺序尝试获取条目正文，返回第一个非空结果。"""
        for lang in self.langs:
            data = _get_json(self.apis[lang], {
                "action": "query", "prop": "extracts", "explaintext": "1",
                "titles": title, "format": "json",
            })
            for page in data.get("query", {}).get("pages", {}).values():
                text = page.get("extract", "") or ""
                if text:
                    return text[:max_chars]
        return ""


class MockSearch:
    """确定性搜索后端，用于无密钥、无网络地验证整条链路。"""

    def __init__(self, results: dict[str, list[SearchResult]] | None = None,
                 pages: dict[str, str] | None = None):
        """保存预置的搜索结果与页面正文。"""
        self.results = results or {}
        self.pages = pages or {}

    def search(self, query: str, k: int = 3) -> list[SearchResult]:
        """返回预置的确定性搜索结果。"""
        return self.results.get(query, [])[:k]

    def extract(self, title: str, max_chars: int = 4000) -> str:
        """返回预置的网页正文。"""
        return (self.pages.get(title, "") or "")[:max_chars]


def _validate_http_url(url: str) -> None:
    """抓取前校验 URL 协议，避免 file:// 等非 HTTP URL。"""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError(f"仅支持 http/https URL: {url!r}")


def fetch_text(url: str, max_chars: int = 4000) -> str:
    """通用网页正文抓取（简单版：去脚本/样式/标签）。"""
    _validate_http_url(url)
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", "replace")
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    return text.strip()[:max_chars]


def build_research_tools(search_backend, config=None) -> ToolRegistry:
    """把搜索 / 抓取 / 结构化提交注册成 LLM 可调用的工具。"""
    reg = ToolRegistry()
    default_k = getattr(config, "sources_per_query", 3)
    default_chars = getattr(config, "page_chars", 4000)

    def web_search(args: dict, **_) -> str:
        """工具实现：调用搜索后端并 JSON 序列化结果。"""
        k = max(1, int(args.get("k", default_k)))
        results = search_backend.search(args.get("query", ""), k)
        return json.dumps([r.to_dict() for r in results], ensure_ascii=False)

    def fetch_page(args: dict, **_) -> str:
        """工具实现：优先用后端的正文提取能力，否则抓取网页并提取文本。"""
        url = args.get("url", "")
        title = args.get("title", "")
        if hasattr(search_backend, "extract"):
            text = search_backend.extract(title or url, max_chars=default_chars)
            if text:
                return text
        return fetch_text(url, max_chars=default_chars)

    def submit_findings(args: dict, **_) -> str:
        """工具实现：记录提交的结论数量；结构化数据由 Researcher 捕获。"""
        return json.dumps({"recorded": len(args.get("claims", []))}, ensure_ascii=False)

    reg.register("web_search", {
        "name": "web_search",
        "description": "搜索与主题相关的结果，返回标题、URL 和摘要。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "k": {"type": "integer", "description": "返回结果数，默认 3"},
            },
            "required": ["query"],
        },
    }, web_search)

    reg.register("fetch_page", {
        "name": "fetch_page",
        "description": "抓取某个 URL 的正文内容（用于阅读和提炼）。",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "要抓取的页面 URL"},
                "title": {"type": "string", "description": "页面标题（Wikipedia 时可加快抓取）"},
            },
            "required": ["url"],
        },
    }, fetch_page)

    reg.register("submit_findings", {
        "name": "submit_findings",
        "description": "提交调研结论。每条结论必须给出 text 和 citations（来源 url、title、snippet）。",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "本结论回答的子问题"},
                "claims": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "结论内容"},
                            "citations": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "url": {"type": "string"},
                                        "title": {"type": "string"},
                                        "snippet": {"type": "string", "description": "支撑结论的原文片段"},
                                    },
                                    "required": ["url"],
                                },
                            },
                        },
                        "required": ["text", "citations"],
                    },
                },
            },
            "required": ["question", "claims"],
        },
    }, submit_findings)

    return reg
