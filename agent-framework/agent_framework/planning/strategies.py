"""更多规划策略的占位（待实现）。"""
from __future__ import annotations

from .base import Step


class RecursivePlanner:
    """TODO: 分层递归分解——大任务先拆高层子任务，再对每个子任务继续拆，形成树。"""

    def plan(self, task: str) -> list[Step]:
        """TODO: 待实现的递归分解规划。"""
        raise NotImplementedError("递归分解待实现")


class ReflectPlanner:
    """TODO: 规划-执行-反思——执行过程中根据结果重新规划。"""

    def plan(self, task: str) -> list[Step]:
        """TODO: 待实现的反思重规划。"""
        raise NotImplementedError("反思重规划待实现")


class SopPlanner:
    """TODO: 基于预定义标准流程(SOP)的确定性规划，不依赖 LLM，稳定可复现。"""

    def __init__(self, sop: dict):
        """保存 SOP 模板定义。"""
        self.sop = sop

    def plan(self, task: str) -> list[Step]:
        """TODO: 待实现的 SOP 模板规划。"""
        raise NotImplementedError("SOP 模板规划待实现")
