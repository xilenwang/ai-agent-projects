"""记忆：单个智能体的短期消息历史与长期笔记。"""
from __future__ import annotations

from typing import Any


class Memory:
    """单个智能体的短期消息历史与长期笔记。"""

    def __init__(self) -> None:
        """初始化空历史与笔记。"""
        self.history: list[dict[str, Any]] = []
        self.notes: list[Any] = []

    def append(self, message: dict) -> None:
        """追加一条消息历史。"""
        self.history.append(message)

    def remember(self, note: Any) -> None:
        """记录一条长期笔记。"""
        self.notes.append(note)
