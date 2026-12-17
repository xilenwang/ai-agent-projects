"""智能体声明式规格：把「智能体是什么」从「怎么运行」中解耦出来。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentSpec:
    """智能体的声明式描述，同时供规划器匹配和运行时创建使用。"""

    name: str
    role: str
    system_prompt: str
    capabilities: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    model: str | None = None
    llm: object | None = None
    max_steps: int = 12

    def describe(self) -> str:
        """输出供规划器使用的一行角色与能力描述，例如：researcher｜角色：调研员｜擅长：检索。"""
        caps = "、".join(self.capabilities) if self.capabilities else "通用能力"
        return f"{self.name}｜角色：{self.role}｜擅长：{caps}"
