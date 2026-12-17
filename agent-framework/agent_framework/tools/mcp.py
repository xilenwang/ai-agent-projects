"""MCP 协议适配（占位）：把外部 MCP 服务器暴露成 ToolRegistry 工具。"""
from __future__ import annotations

from .registry import ToolRegistry


class MCPClient:
    """TODO: 连接 MCP 服务器，枚举其 tools 并注册进 ToolRegistry。"""

    def __init__(self, server_command: str, registry: ToolRegistry):
        """保存 MCP 服务器启动命令与目标工具注册表。"""
        self.server_command = server_command
        self.registry = registry

    def connect(self) -> None:
        """连接 MCP 服务器并把其工具注册到 ToolRegistry（TODO）。"""
        raise NotImplementedError("MCP 适配待实现")
