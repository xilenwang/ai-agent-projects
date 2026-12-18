"""运行指标：token、调用次数、工具次数与耗时（线程安全）。"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RunMetrics:
    """一次运行的指标汇总：token、调用次数、耗时与按智能体的明细。"""

    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_cost_usd: float = 0.0
    elapsed_seconds: float = 0.0
    llm_calls: int = 0
    tool_calls: int = 0
    per_agent: dict[str, dict[str, Any]] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    def _agent_entry(self, agent: str) -> dict[str, Any]:
        """获取或创建某个智能体的指标条目（调用方需已持有锁）。"""
        return self.per_agent.setdefault(
            agent,
            {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "llm_calls": 0,
                "tool_calls": 0,
                "elapsed_seconds": 0.0,
                "cost_usd": 0.0,
            },
        )

    def record_llm(
        self,
        agent: str,
        usage: dict | None = None,
        *,
        elapsed_seconds: float = 0.0,
        cost_usd: float = 0.0,
    ) -> None:
        """记录一次 LLM 调用的 token 用量与耗时。"""
        usage = usage or {}
        prompt = int(usage.get("prompt_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        total = int(usage.get("total_tokens") or prompt + completion)
        with self._lock:
            entry = self._agent_entry(agent)
            self.prompt_tokens += prompt
            self.completion_tokens += completion
            self.total_tokens += total
            self.llm_calls += 1
            entry["prompt_tokens"] += prompt
            entry["completion_tokens"] += completion
            entry["total_tokens"] += total
            entry["llm_calls"] += 1
            entry["elapsed_seconds"] += float(elapsed_seconds)
            self.elapsed_seconds += float(elapsed_seconds)
            if cost_usd:
                self.total_cost_usd += float(cost_usd)
                entry["cost_usd"] += float(cost_usd)

    def record_tool(
        self,
        agent: str,
        name: str,
        *,
        elapsed_seconds: float = 0.0,
    ) -> None:
        """记录一次工具调用（工具名计入日志便于后续扩展按工具统计）。"""
        with self._lock:
            entry = self._agent_entry(agent)
            self.tool_calls += 1
            entry["tool_calls"] += 1
            entry["elapsed_seconds"] += float(elapsed_seconds)
            self.elapsed_seconds += float(elapsed_seconds)

    def to_dict(self) -> dict:
        """返回可序列化的指标摘要。"""
        with self._lock:
            return {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "llm_calls": self.llm_calls,
                "tool_calls": self.tool_calls,
                "elapsed_seconds": round(self.elapsed_seconds, 3),
                "total_cost_usd": self.total_cost_usd,
                "per_agent": {k: dict(v) for k, v in self.per_agent.items()},
            }
