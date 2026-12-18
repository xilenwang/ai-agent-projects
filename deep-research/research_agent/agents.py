"""三个角色：拆解员 Decomposer、调研员 Researcher、综合员 Synthesizer。"""
from __future__ import annotations

import json

from .models import Finding, Report, normalize_url


def chat_json(llm, messages: list[dict], max_retries: int = 2):
    """调用 LLM 并解析 JSON；解析失败把错误回传重试，仍失败返回 None。"""
    for attempt in range(max_retries + 1):
        resp = llm.chat(messages)
        raw = (resp.get("content") or "").strip()
        text = raw
        # 模型可能仍会用 Markdown 代码围栏包住 JSON，先剥离再解析。
        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[4:]
        try:
            return json.loads(text)
        except Exception:  # noqa: BLE001
            if attempt >= max_retries:
                return None
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": "你刚才的输出不是合法 JSON，请只输出 JSON。"})
    return None


DECOMPOSER_PROMPT = (
    "你是研究课题拆解员。把给定主题拆成 {n} 个相互独立、可分别调研的子问题。"
    "只输出 JSON 字符串数组，例如 [\"子问题1\", \"子问题2\"]。不要输出任何解释文字。"
)


class Decomposer:
    """拆解员：把主题拆成 n 个可独立调研的子问题。"""

    def __init__(self, llm, n: int = 3, max_retries: int = 2):
        """保存模型、子问题数量与 JSON 解析重试次数。"""
        self.llm = llm
        self.n = n
        self.max_retries = max_retries

    def run(self, topic: str) -> list[str]:
        """返回子问题列表；失败时退回为直接研究原主题。"""
        messages = [
            {"role": "system", "content": DECOMPOSER_PROMPT.format(n=self.n)},
            {"role": "user", "content": topic},
        ]
        data = chat_json(self.llm, messages, self.max_retries)
        if isinstance(data, list) and data:
            return [str(q) for q in data[: self.n]]
        return [topic]  # 兜底：直接研究原主题


RESEARCHER_PROMPT = (
    "你是调研员。针对给定子问题进行调研并提交结论。\n\n"
    "流程（严格按此执行，不要无限搜索）：\n"
    "1) 用 web_search 搜索——请分别用中文和英文关键词各搜一次（搜索后端覆盖中英文 Wikipedia）；\n"
    "2) 用 fetch_page 抓取 1~2 个最相关的页面并阅读；\n"
    "3) 提炼 2~4 条结论，每条结论必须附 citations（来源 url、title、支撑结论的原文 snippet）；\n"
    "4) 调用 submit_findings 提交（question + claims）。\n\n"
    "硬性约束：\n"
    "- 最多搜索 2 次、抓取 2 次，之后必须 submit_findings；\n"
    "- 搜索无结果时，换一个关键词再试一次即可，不要反复重试；\n"
    "- 不得编造来源；citations 的 url 必须来自实际搜索/抓取到的结果，snippet 必须来自原文；\n"
    "- 结论用中文输出。"
)


class Researcher:
    """调研员：搜索 → 抓取阅读 → 结构化提交（submit_findings）。"""

    def __init__(self, llm, tools, max_steps: int = 12):
        """保存模型、工具注册表与最大工具循环步数。"""
        self.llm = llm
        self.tools = tools
        self.max_steps = max_steps

    def run(self, question: str) -> Finding:
        """对单个子问题执行调研循环，直到调用 submit_findings 或达到步数上限。"""
        messages = [
            {"role": "system", "content": RESEARCHER_PROMPT},
            {"role": "user", "content": f"子问题：{question}"},
        ]
        tool_rounds = 0
        nudged = False
        allowed_urls: set[str] = set()
        for _ in range(self.max_steps):
            # 到预算上限后强制提醒提交，避免陷入无限搜索
            if tool_rounds >= 4 and not nudged:
                messages.append(
                    {"role": "user",
                     "content": "你已经搜索/抓取了足够多材料，请立即调用 submit_findings 提交结论。"}
                )
                nudged = True
            resp = self.llm.chat(messages, tools=self.tools.schemas())
            content = resp["content"]
            tcs = resp["tool_calls"]
            assistant: dict = {"role": "assistant", "content": content}
            if tcs:
                assistant["tool_calls"] = [
                    {
                        "id": tc.get("id") or f"call_{i}",
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                        },
                    }
                    for i, tc in enumerate(tcs)
                ]
            messages.append(assistant)
            if not tcs:
                return Finding(question=question, raw=content)
            tool_rounds += 1
            for tc in tcs:
                if tc["name"] == "submit_findings":
                    finding = Finding.from_submission(question, tc["arguments"])
                    # 只允许引用本轮真正通过 web_search / fetch_page 接触到的来源，
                    # 防止模型凭空写出 URL。
                    finding.sources = sorted(allowed_urls)
                    return finding.filter_citations(allowed_urls)
                result = self.tools.execute(tc["name"], tc["arguments"])
                if tc["name"] == "web_search":
                    try:
                        rows = json.loads(result)
                        if isinstance(rows, list):
                            for row in rows:
                                if isinstance(row, dict) and row.get("url"):
                                    allowed_urls.add(normalize_url(str(row["url"])))
                    except (TypeError, ValueError):
                        pass
                elif tc["name"] == "fetch_page":
                    url = tc["arguments"].get("url")
                    if url:
                        allowed_urls.add(normalize_url(str(url)))
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id") or "call_0",
                        "content": result,
                    }
                )
        return Finding(question=question, raw="(达到最大步数，未提交)")


SYNTHESIZER_PROMPT = (
    "你是研究报告综合员。根据调研材料，把零散结论组织成一篇结构化报告。只输出 JSON，结构如下：\n"
    '{"title": "报告标题", "sections": [{"heading": "小节标题", '
    '"claims": [{"text": "结论", "citations": [{"url": "...", "title": "...", "snippet": "..."}]}]}]}\n\n'
    "硬性要求：1) 每条结论必须来自调研材料，不得编造事实或引用；"
    "2) citations 只能从调研材料中已有的来源里选取，不得新增 url；"
    "3) 相同主题的结论合并到同一小节；报告用中文。"
)


class Synthesizer:
    """综合员：将多个调研员的结论组织成结构化报告，且只允许复用已有引用。"""

    def __init__(self, llm, max_retries: int = 2):
        """保存模型与 JSON 解析重试次数。"""
        self.llm = llm
        self.max_retries = max_retries

    def run(self, topic: str, findings: list[Finding]) -> Report:
        """根据调研材料生成报告；解析失败时返回只含标题的空报告。"""
        material = json.dumps([f.to_dict() for f in findings], ensure_ascii=False)
        messages = [
            {"role": "system", "content": SYNTHESIZER_PROMPT},
            {"role": "user", "content": f"主题：{topic}\n\n调研材料：\n{material}"},
        ]
        data = chat_json(self.llm, messages, self.max_retries)
        if isinstance(data, dict):
            report = Report.from_dict(data)
            # 综合员只能在调研员已收集到的来源中选引用；过滤掉新增 URL。
            allowed_urls = {
                normalize_url(url)
                for finding in findings
                for url in (
                    list(finding.sources)
                    + [citation.url for claim in finding.claims for citation in claim.citations]
                )
                if normalize_url(url)
            }
            return report.filter_citations(allowed_urls)
        return Report(title=topic)
