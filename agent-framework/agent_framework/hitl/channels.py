"""人机协作的多通道抽象（占位）：终端 / Web 看板 / IM 等。"""
from __future__ import annotations

from typing import Protocol


class Channel(Protocol):
    """人机协作的通道接口（终端 / 看板 / IM 等，当前为占位）。"""

    def notify(self, message: str) -> None:
        """向人类发送通知。"""

    def await_response(self) -> object:
        """等待并返回人类的响应。"""
