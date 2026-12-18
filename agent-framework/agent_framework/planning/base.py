"""规划层的公共数据结构与接口。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Step:
    """计划中的一个子任务。"""

    id: str
    title: str
    agent: str
    task: str = ""
    depends_on: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Step":
        """从模型返回的计划字典构造 Step，并对字段做基本清洗。"""
        return cls(
            id=str(d.get("id", "")).strip(),
            title=str(d.get("title", "")).strip(),
            agent=str(d.get("agent", "")).strip(),
            task=str(d.get("task") or "").strip(),
            depends_on=[str(x) for x in (d.get("depends_on") or [])],
        )

    def to_dict(self) -> dict:
        """序列化为 JSON 友好的字典，便于日志输出与调试。"""
        return {
            "id": self.id,
            "title": self.title,
            "agent": self.agent,
            "task": self.task,
            "depends_on": list(self.depends_on),
        }


def has_cycle(steps: list[Step]) -> bool:
    """检测依赖中是否存在环（含自依赖）。"""
    ids = {s.id for s in steps}
    edges = {s.id: [d for d in s.depends_on if d in ids] for s in steps}
    state: dict[str, int] = {}

    def dfs(node: str) -> bool:
        """深度优先搜索：state 0=未访问，1=访问中，2=已完成。"""
        state[node] = 1
        for nxt in edges.get(node, []):
            if state.get(nxt, 0) == 1:
                return True
            if state.get(nxt, 0) == 0 and dfs(nxt):
                return True
        state[node] = 2
        return False

    for s in steps:
        if state.get(s.id, 0) == 0 and dfs(s.id):
            return True
    return False


def validate_plan(steps: list[Step]) -> bool:
    """校验计划是否合法：非空、id 唯一、id/agent 非空、依赖存在、无环。"""
    if not steps:
        return False
    ids = {s.id for s in steps}
    if len(ids) != len(steps):
        return False
    if any(not s.id or not s.agent for s in steps):
        return False
    if any(not set(s.depends_on) <= ids for s in steps):
        return False
    if has_cycle(steps):
        return False
    return True


def parse_plan(raw: str) -> list[Step] | None:
    """从模型文本中解析计划；支持 Markdown 代码围栏，并校验计划合法性。"""
    try:
        text = raw.strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[4:]
        steps = [Step.from_dict(d) for d in json.loads(text)]
        return steps if validate_plan(steps) else None
    except Exception:  # noqa: BLE001
        return None


class Planner(Protocol):
    """规划器接口：输入主题，输出子任务列表。"""

    def plan(self, task: str) -> list[Step]:
        """把主题拆解为带依赖关系的子任务列表。"""
