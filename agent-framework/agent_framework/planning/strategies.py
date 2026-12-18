"""更多规划策略：SOP 确定性规划、反思重规划，以及递归分解占位。"""
from __future__ import annotations

import json

from .base import Step, parse_plan, validate_plan
from .llm_planner import LLMPlanner


class RecursivePlanner:
    """TODO: 分层递归分解——大任务先拆高层子任务，再对每个子任务继续拆，形成树。"""

    def plan(self, task: str) -> list[Step]:
        """TODO: 待实现的递归分解规划。"""
        raise NotImplementedError("递归分解待实现")


class ReflectPlanner:
    """规划 + 审阅：先生成初始计划，再让 LLM 审阅并返回更清晰的计划。"""

    def __init__(self, llm, specs, control=None, max_retries: int = 1):
        """保存规划/审阅模型、智能体花名册与重试次数。"""
        self.llm = llm
        self.specs = list(specs)
        self.control = control
        self.max_retries = max_retries
        self.base_planner = LLMPlanner(llm, self.specs, control, max_retries=max_retries)

    def _log(self, level: str, message: str) -> None:
        """在配置了控制面时记录日志。"""
        if self.control is not None:
            self.control.log("planner", level, message)

    def _roster(self) -> str:
        """返回智能体花名册文本。"""
        return "；".join(getattr(s, "describe", lambda: str(s))() for s in self.specs)

    def plan(self, task: str) -> list[Step]:
        """生成初始计划后做一次审阅；审阅输出非法时回退到初始计划。"""
        initial = self.base_planner.plan(task)
        prompt = (
            "你是任务规划审阅员。下面是一个多智能体计划。请检查："
            "1) 是否有遗漏或重复；2) depends_on 是否最小且无环；"
            "3) 子任务是否应由最合适的智能体承担。"
            "如果有改进空间，返回修订后的完整 JSON 数组；如果无需修改，原样返回。"
            "数组元素字段仍为：id、title、agent、depends_on、task。"
            f"可用智能体：{self._roster()}。"
            "只输出 JSON 数组，不要解释。\n\n初始计划："
            + json.dumps([s.to_dict() for s in initial], ensure_ascii=False)
        )
        messages = [{"role": "user", "content": prompt}]
        for attempt in range(self.max_retries + 1):
            resp = self.llm.chat(messages)
            refined = parse_plan(resp.get("content", ""))
            if refined is not None:
                self._log("plan", json.dumps([s.to_dict() for s in refined], ensure_ascii=False))
                return refined
            self._log("warn", f"第 {attempt + 1} 次反思计划解析失败，重试")
            messages.append({"role": "assistant", "content": resp.get("content", "")})
            messages.append(
                {"role": "user", "content": "请只输出合法的计划 JSON 数组，不要代码围栏或解释。"}
            )
        self._log("warn", "反思计划最终无法解析，保留初始计划")
        return initial


class SopPlanner:
    """基于预定义标准流程(SOP)的确定性规划，不依赖 LLM，稳定可复现。"""

    def __init__(self, sop: dict | list, **_: object):
        """保存 SOP 模板定义（字典含 steps，或直接是步骤列表）。"""
        self.sop = sop

    def plan(self, task: str) -> list[Step]:
        """把 SOP 模板展开为计划；task 会替换步骤中的 {task} 占位符。"""
        raw_steps = self.sop.get("steps", []) if isinstance(self.sop, dict) else self.sop
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("SOP 至少需要一个步骤")
        steps: list[Step] = []
        for item in raw_steps:
            if not isinstance(item, dict):
                raise ValueError("SOP 步骤必须是字典")
            data = dict(item)
            if "task" in data:
                data["task"] = str(data["task"]).replace("{task}", task)
            steps.append(Step.from_dict(data))
        if not validate_plan(steps):
            raise ValueError("SOP 计划无效（重复 id / 缺少依赖 / 环）")
        return steps
