"""评估与质量（占位）：评测集、输出自检、打分。"""
from __future__ import annotations

from typing import Protocol


class Evaluator(Protocol):
    """评估器接口：用于评测 Agent 输出质量（当前为占位）。"""

    def evaluate(self, result: dict, criteria: list[str]) -> dict:
        """评估 result 是否满足 criteria；返回评分或诊断信息。"""
