"""成本/指标统计（占位）：token 用量、耗时、费用。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RunMetrics:
    """一次运行的指标汇总：token、成本、耗时与按智能体的明细。"""

    total_tokens: int = 0
    total_cost_usd: float = 0.0
    elapsed_seconds: float = 0.0
    per_agent: dict = field(default_factory=dict)
