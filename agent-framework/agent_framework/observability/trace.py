"""轻量执行追踪：记录智能体运行期间的 LLM 与工具调用耗时/元数据。"""
from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


@dataclass
class Span:
    """一次可观测事件（如一次 LLM 调用或工具调用）的时间范围与元数据。"""

    name: str
    started_at: str
    ended_at: str = ""
    duration_ms: float = 0.0
    status: str = "ok"
    error: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    _started_perf: float = field(default=0.0, repr=False, compare=False)

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {
            "name": self.name,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_ms": round(self.duration_ms, 3),
            "status": self.status,
            "error": self.error,
            "metadata": dict(self.metadata),
        }


class Tracer:
    """线程安全的 Span 收集器，支持上下文管理器与 JSON 导出。"""

    def __init__(self) -> None:
        """初始化 Span 列表与锁。"""
        self.spans: list[Span] = []
        self._lock = threading.RLock()

    def start(self, name: str, **meta: Any) -> Span:
        """创建一个 Span 并记录开始时间。"""
        span = Span(
            name=name,
            started_at=datetime.now().isoformat(timespec="seconds"),
            metadata=dict(meta),
            _started_perf=time.perf_counter(),
        )
        with self._lock:
            self.spans.append(span)
        return span

    def end(self, span: Span, status: str = "ok", error: str = "") -> None:
        """记录 Span 的结束时间、耗时与状态。"""
        span.ended_at = datetime.now().isoformat(timespec="seconds")
        if span._started_perf:
            span.duration_ms = (time.perf_counter() - span._started_perf) * 1000
        if status != "ok":
            span.status = status
        if error:
            span.error = error

    @contextmanager
    def span(self, name: str, **meta: Any) -> Iterator[Span]:
        """上下文管理器：自动结束 Span，并在异常时标记 error。"""
        current = self.start(name, **meta)
        try:
            yield current
        except Exception as exc:  # noqa: BLE001
            self.end(current, status="error", error=str(exc))
            raise
        else:
            self.end(current, status="ok")

    def to_dict(self) -> dict:
        """返回可序列化的追踪结果。"""
        with self._lock:
            return {"spans": [span.to_dict() for span in self.spans]}

    def export_json(self, path: str | Path) -> Path:
        """把追踪结果写入 JSON 文件并返回路径。"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return target
