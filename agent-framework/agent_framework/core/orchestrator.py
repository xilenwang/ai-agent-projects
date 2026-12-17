"""编排器：纯协调器，组合「规划器」与「调度器」完成 拆分 → 派发 → 汇总。"""
from __future__ import annotations

from ..planning.base import Step


class Orchestrator:
    """协调器：只负责按「规划 → 调度」串联流程，不直接依赖具体模型或调度策略。"""

    def __init__(self, planner, scheduler, control):
        """注入规划器、调度器与控制面，方便替换不同实现。"""
        self.planner = planner
        self.scheduler = scheduler
        self.control = control

    def plan(self, task: str) -> list[Step]:
        """调用规划器，把任务拆成带依赖关系的 Step 列表。"""
        return self.planner.plan(task)

    def run(self, task: str) -> dict[str, str]:
        """先规划、再执行调度，返回 {step_id: 文本结果}。"""
        self.control.log("orchestrator", "task", task)
        return self.scheduler.run(self.plan(task), task)
