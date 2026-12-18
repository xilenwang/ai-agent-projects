"""评测指标：引用覆盖率、事实覆盖率、忠实度（反幻觉）。"""
from __future__ import annotations

import json

from research_agent.models import Report


def _strip_fence(text: str) -> str:
    """去掉 LLM 输出可能带有的 Markdown 代码围栏。"""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:]
    return raw.strip()


def citation_coverage(report: Report) -> dict:
    """有引用的结论占比（无需 LLM，衡量溯源完整度）。"""
    claims = [c for s in report.sections for c in s.claims]
    if not claims:
        return {"total_claims": 0, "cited_claims": 0, "citation_coverage": 0.0}
    cited = sum(1 for c in claims if c.citations)
    return {
        "total_claims": len(claims),
        "cited_claims": cited,
        "citation_coverage": cited / len(claims),
    }


def judge_coverage(report: Report, facts: list[str], llm) -> float:
    """用 LLM 判断参考事实有多少被报告覆盖（0~1）。llm 为 None 时返回 0。"""
    if llm is None or not facts:
        return 0.0
    text = "\n".join(f"- {c.text}" for s in report.sections for c in s.claims)
    prompt = (
        "下面是报告要点和一组参考事实。对每条参考事实，判断是否被报告要点覆盖（同义即可）。"
        f"只输出 JSON 数组，长度 {len(facts)}，元素为 1(覆盖) 或 0(未覆盖)。\n\n"
        f"报告要点：\n{text}\n\n参考事实：\n"
        + "\n".join(f"{i + 1}. {f}" for i, f in enumerate(facts))
    )
    try:
        raw = llm.chat([{"role": "user", "content": prompt}]).get("content", "")
        raw = _strip_fence(raw)
        arr = json.loads(raw)
        if not isinstance(arr, list) or len(arr) != len(facts):
            return 0.0
        return sum(1 for x in arr if str(x).strip() in ("1", "true", "True")) / len(facts)
    except Exception:  # noqa: BLE001
        return 0.0


def judge_faithfulness(report: Report, llm) -> float:
    """用 LLM 判断带引用的结论是否真被其引用片段支撑（忠实度，反幻觉）。"""
    cited = [c for s in report.sections for c in s.claims if c.citations]
    if llm is None or not cited:
        return 0.0
    scores = []
    for c in cited:
        refs = " ".join(ci.snippet for ci in c.citations if ci.snippet)
        prompt = f"结论：{c.text}\n引用片段：{refs}\n该结论是否被引用片段支撑？只输出 1(是) 或 0(否)。"
        try:
            raw = (llm.chat([{"role": "user", "content": prompt}]).get("content") or "").strip()
            scores.append(1 if raw.startswith("1") else 0)
        except Exception:  # noqa: BLE001
            scores.append(0)
    return sum(scores) / len(scores)
