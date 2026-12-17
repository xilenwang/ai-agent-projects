"""执行追踪（占位）：记录每一步的输入/输出/工具调用/耗时。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Span:
    """一次可观测事件（如一次 LLM 调用或工具调用）的时间范围与元数据。"""

    name: str
    started_at: str
    ended_at: str = ""
    metadata: dict = field(default_factory=dict)


class Tracer:
    """TODO: 收集 Span，形成一次运行的完整调用链，供可观测层消费。"""

    def __init__(self):
        """初始化 Span 列表。"""
        self.spans: list[Span] = []

    def start(self, name: str, **meta) -> Span:
        """创建一个 Span 并记录开始时间。"""
        span = Span(
            name=name,
            started_at=datetime.now().isoformat(timespec="seconds"),
            metadata=dict(meta),
        )
        self.spans.append(span)
        return span

    def end(self, span: Span) -> None:
        """记录 Span 的结束时间。"""
        span.ended_at = datetime.now().isoformat(timespec="seconds")
