"""MCP stdio 客户端测试（使用本地 fake server）。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from agent_framework import MCPClient, ToolRegistry


class MCPClientTests(unittest.TestCase):
    def test_initialize_list_and_call(self):
        server = Path(__file__).with_name("fake_mcp_server.py")
        registry = ToolRegistry()
        client = MCPClient([sys.executable, str(server)], registry)
        try:
            client.connect()
            self.assertEqual(client.server_info.get("name"), "fake")
            self.assertIn("echo", registry.names())
            result = client.call_tool("echo", {"text": "hi"})
            self.assertEqual(result["content"][0]["text"], "echo:hi")
            tool_result = json.loads(registry.execute("echo", {"text": "via-registry"}))
            self.assertEqual(tool_result["content"][0]["text"], "echo:via-registry")
        finally:
            client.close()

    def test_context_manager(self):
        server = Path(__file__).with_name("fake_mcp_server.py")
        registry = ToolRegistry()
        with MCPClient([sys.executable, str(server)], registry):
            self.assertIn("echo", registry.names())


if __name__ == "__main__":
    unittest.main()
