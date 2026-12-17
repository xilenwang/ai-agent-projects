"""通用组件注册表：按名字注册/创建可替换组件（规划器、调度器等）。"""
from __future__ import annotations

from typing import Callable


class Registry:
    """按名字保存工厂函数的注册表，用于按配置创建可替换组件。"""

    def __init__(self):
        """初始化空注册表。"""
        self._entries: dict[str, Callable] = {}

    def register(self, name: str, factory: Callable) -> None:
        """注册一个组件工厂；调用方之后可用名字创建它。"""
        self._entries[name] = factory

    def create(self, name: str, **kwargs):
        """根据名字取出工厂并创建组件；名字不存在时抛出带可用列表的 KeyError。"""
        if name not in self._entries:
            raise KeyError(f"未知组件 {name!r}，可用: {list(self._entries)}")
        return self._entries[name](**kwargs)

    def names(self) -> list[str]:
        """返回已注册组件的名字列表。"""
        return list(self._entries)

    def __contains__(self, name: str) -> bool:
        """支持 `name in registry` 判断。"""
        return name in self._entries
