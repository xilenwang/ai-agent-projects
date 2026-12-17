"""长期记忆 / 向量检索（占位）。"""
from __future__ import annotations

from typing import Protocol


class VectorStore(Protocol):
    """长期记忆 / 向量检索接口（占位）。"""

    def add(self, text: str, metadata: dict | None = None) -> None:
        """写入一段文本及其元数据。"""

    def search(self, query: str, top_k: int = 5) -> list[dict]:
        """按查询返回最相关的若干条记忆。"""
