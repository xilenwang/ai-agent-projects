"""调度执行：顺序调度 + DAG 并行调度。"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Protocol

from ..planning.base import Step, validate_plan
from .retry import RetryPolicy, run_with_retry


class Scheduler(Protocol):
    """调度器接口：把计划中的 Step 派发给对应智能体并汇总结果。"""

    def run(self, steps: list[Step], task: str) -> dict[str, str]:
        """执行所有步骤并返回 {step_id: 文本结果}。"""


def topological_order(steps: list[Step]) -> list[str] | None:
    """返回按依赖排序的 id 列表；若存在环则返回 None。"""
    ids = {s.id for s in steps}
    indegree = {s.id: sum(1 for d in s.depends_on if d in ids) for s in steps}
    dependents: dict[str, list[str]] = {s.id: [] for s in steps}
    for s in steps:
        for d in s.depends_on:
            if d in ids:
                dependents[d].append(s.id)
    ready = [s.id for s in steps if indegree[s.id] == 0]
    order: list[str] = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for nxt in dependents.get(node, []):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
    return order if len(order) == len(steps) else None


class SequentialScheduler:
    """顺序执行：按计划列表逐个派发。"""

    def __init__(self, agents: dict, control):
        """保存智能体注册表与控制面。"""
        self.agents = agents
        self.control = control

    def run(self, steps: list[Step], task: str) -> dict[str, str]:
        """按计划顺序执行所有步骤，返回 {step_id: 文本结果}。"""
        if not validate_plan(steps):
            raise ValueError("计划无效（重复 id / 缺少依赖 / 环）")
        results: dict[str, str] = {}
        for step in steps:
            results[step.id] = self._run_step(step, results, task)
        self.control.log("orchestrator", "done", "全部子任务完成")
        return results

    def _run_step(self, step: Step, results: dict, task: str) -> str:
        """执行单个步骤：提取依赖上下文、更新状态并调用目标智能体。"""
        if step.agent not in self.agents:
            self.control.log("orchestrator", "warn", f"未知智能体 {step.agent}，跳过")
            return ""
        deps = {d: results.get(d, "") for d in step.depends_on}
        agent = self.agents[step.agent]
        self.control.set_status(step.agent, "queued")
        self.control.log("orchestrator", "dispatch", f"{step.id} -> {step.agent}")
        prompt = step.task or f"完成子任务「{step.title or step.id}」。\n总体目标：{task}"
        return agent.run(prompt, context=deps)


class DAGScheduler:
    """依赖图调度：逐层执行，每一层无依赖的子任务并行跑。"""

    def __init__(
        self,
        agents: dict,
        control,
        max_workers: int = 8,
        retry_policy: RetryPolicy | None = None,
    ):
        """保存智能体注册表、控制面、线程池大小与可选的节点重试策略。"""
        self.agents = agents
        self.control = control
        self.max_workers = max_workers
        self.retry_policy = retry_policy

    def run(self, steps: list[Step], task: str) -> dict[str, str]:
        """按依赖分层执行：每一轮只运行依赖已完成的节点，同层节点并行执行。"""
        if not validate_plan(steps):
            raise ValueError("计划无效（重复 id / 缺少依赖 / 环）")
        by_id = {s.id: s for s in steps}
        results: dict[str, str] = {}
        remaining = set(by_id)
        while remaining:
            # 本轮可执行的节点：所有 depends_on 都已在 results 中。
            wave = [
                by_id[i]
                for i in remaining
                if all(d in results for d in by_id[i].depends_on)
            ]
            if not wave:
                raise RuntimeError("计划存在循环依赖或缺失依赖，无法调度")
            for s in wave:
                remaining.remove(s.id)
            if len(wave) == 1:
                s = wave[0]
                results[s.id] = self._run_step(s, results, task)
            else:
                # 同一层的多个节点互不依赖，提交线程池并行执行。
                with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
                    futs = {ex.submit(self._run_step, s, results, task): s for s in wave}
                    for fut in as_completed(futs):
                        s = futs[fut]
                        results[s.id] = fut.result()
        self.control.log("orchestrator", "done", "全部子任务完成")
        return results

    def _run_step(self, step: Step, results: dict, task: str) -> str:
        """执行单个 DAG 节点；配置了 retry_policy 时会自动重试。"""
        if step.agent not in self.agents:
            self.control.log("orchestrator", "warn", f"未知智能体 {step.agent}，跳过")
            return ""
        deps = {d: results.get(d, "") for d in step.depends_on}
        agent = self.agents[step.agent]
        self.control.set_status(step.agent, "queued")
        self.control.log("orchestrator", "dispatch", f"{step.id} -> {step.agent}")
        prompt = step.task or f"完成子任务「{step.title or step.id}」。\n总体目标：{task}"
        return run_with_retry(lambda: agent.run(prompt, context=deps), self.retry_policy)
