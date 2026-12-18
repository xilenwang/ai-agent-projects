"""MCP（Model Context Protocol）标准输入输出客户端适配。

支持：
- 启动一个本地 MCP server（stdio JSON-RPC）
- initialize / notifications/initialized
- tools/list 枚举工具并注册进 ToolRegistry
- tools/call 调用工具

这是最小可用实现，覆盖本地 stdio server 的常用路径；不依赖第三方 SDK。
"""
from __future__ import annotations

import json
import shlex
import subprocess
import threading
from typing import Any

from .registry import ToolRegistry


class MCPError(RuntimeError):
    """MCP 通信或协议错误。"""


class MCPClient:
    """连接本地 MCP stdio server，并把其 tools 注册到 ToolRegistry。"""

    def __init__(
        self,
        server_command: str | list[str],
        registry: ToolRegistry,
        protocol_version: str = "2024-11-05",
    ):
        """保存启动命令、目标注册表与协议版本。"""
        self.server_command = server_command
        self.registry = registry
        self.protocol_version = protocol_version
        self._process: subprocess.Popen | None = None
        self._id = 0
        self._lock = threading.RLock()
        self.server_info: dict = {}

    def _argv(self) -> list[str]:
        """把字符串或列表形式的启动命令转换为 argv。"""
        if isinstance(self.server_command, str):
            return shlex.split(self.server_command)
        return [str(x) for x in self.server_command]

    def _send(self, payload: dict) -> None:
        """向 server stdin 发送一行 JSON-RPC 消息。"""
        assert self._process is not None and self._process.stdin is not None
        self._process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._process.stdin.flush()

    def _read_response(self, request_id: int) -> dict:
        """读取 stdout，直到得到与 request_id 匹配的响应。"""
        assert self._process is not None and self._process.stdout is not None
        while True:
            line = self._process.stdout.readline()
            if not line:
                raise MCPError("MCP server 已关闭 stdout，未收到响应")
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                # 有些 server 会把启动日志写到 stdout；忽略非 JSON 行。
                continue
            if message.get("id") == request_id:
                return message

    def _request(self, method: str, params: dict | None = None) -> dict:
        """发送 JSON-RPC 请求并等待匹配响应。"""
        with self._lock:
            if self._process is None:
                raise MCPError("MCP client 尚未 connect")
            self._id += 1
            request_id = self._id
            payload: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "method": method}
            if params is not None:
                payload["params"] = params
            self._send(payload)
            message = self._read_response(request_id)
            if "error" in message:
                raise MCPError(f"MCP {method} 失败: {message['error']}")
            return message.get("result") or {}

    def _notify(self, method: str, params: dict | None = None) -> None:
        """发送不需要响应的 JSON-RPC 通知。"""
        with self._lock:
            if self._process is None:
                raise MCPError("MCP client 尚未 connect")
            payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                payload["params"] = params
            self._send(payload)

    def connect(self) -> None:
        """启动 server、完成 initialize，并把 tools/list 的工具注册到 registry。"""
        if self._process is not None:
            return
        self._process = subprocess.Popen(
            self._argv(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        result = self._request(
            "initialize",
            {
                "protocolVersion": self.protocol_version,
                "capabilities": {},
                "clientInfo": {"name": "agent-framework", "version": "0.2.0"},
            },
        )
        self.server_info = result.get("serverInfo") or {}
        self._notify("notifications/initialized")
        tools = self._request("tools/list").get("tools") or []
        for tool in tools:
            name = str(tool.get("name") or "").strip()
            if not name:
                continue
            schema = {
                "name": name,
                "description": str(tool.get("description") or ""),
                "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
            }
            self.registry.register(name, schema, self._make_tool(name))

    def _make_tool(self, name: str):
        """为指定 MCP tool 生成 ToolRegistry 回调。"""
        def _call(arguments: dict, **_: Any) -> str:
            return json.dumps(self.call_tool(name, arguments or {}), ensure_ascii=False)

        return _call

    def call_tool(self, name: str, arguments: dict | None = None) -> dict:
        """调用 MCP server 的工具。"""
        return self._request("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self) -> None:
        """停止 server 并清理进程资源。"""
        with self._lock:
            proc = self._process
            self._process = None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:  # noqa: BLE001
            proc.kill()
        try:
            if proc.stdout:
                proc.stdout.close()
        except Exception:  # noqa: BLE001
            pass

    def __enter__(self) -> "MCPClient":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
