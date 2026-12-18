"""深度调研工作流：拆解 → 并行调研 → 综合成带引用的报告。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from .agents import Decomposer, Researcher, Synthesizer
from .config import ResearchConfig
from .models import Finding, Report
from .tools import build_research_tools


class ResearchWorkflow:
    """深度调研工作流：拆解 → 并行调研 → 综合。各角色可使用不同的 LLM 实例。"""

    def __init__(
        self,
        search_backend,
        llm=None,
        config: ResearchConfig | None = None,
        decomposer_llm=None,
        synthesizer_llm=None,
        researcher_llm_factory=None,
    ):
        """注入搜索后端与各角色 LLM；未指定时回落到共享 llm。"""
        self.config = config or ResearchConfig()
        d_llm = decomposer_llm or llm
        s_llm = synthesizer_llm or llm
        if d_llm is None or s_llm is None:
            raise ValueError("需要提供 llm，或分别提供 decomposer_llm / synthesizer_llm")
        self.decomposer = Decomposer(d_llm, self.config.max_questions, self.config.max_retries)
        self.synthesizer = Synthesizer(s_llm, self.config.max_retries)
        self.researcher_llm_factory = researcher_llm_factory or (lambda idx, q: llm)
        self.tools = build_research_tools(search_backend, config=self.config)

    def run(self, topic: str) -> Report:
        """运行完整流程，返回结构化报告。"""
        questions = self.decomposer.run(topic)
        findings = self._research(questions)
        return self.synthesizer.run(topic, findings)

    def _research(self, questions: list[str]) -> list[Finding]:
        """并行调研所有子问题，并按原问题顺序返回 Findings。"""
        indexed: dict[int, Finding] = {}
        with ThreadPoolExecutor(max_workers=self.config.max_workers) as ex:
            futures = {ex.submit(self._research_one, i, q): i for i, q in enumerate(questions)}
            for fut in as_completed(futures):
                i = futures[fut]
                try:
                    indexed[i] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    raise RuntimeError(f"子问题「{questions[i]}」调研失败: {exc}") from exc
        return [indexed[i] for i in sorted(indexed)]

    def _research_one(self, idx: int, question: str) -> Finding:
        """为单个子问题创建调研员并执行。"""
        rllm = self.researcher_llm_factory(idx, question)
        return Researcher(rllm, self.tools, max_steps=self.config.researcher_max_steps).run(question)
