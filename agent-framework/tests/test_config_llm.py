"""LLM 配置与客户端测试。"""
from __future__ import annotations

import json
import os
import io
import unittest
import urllib.error
from unittest.mock import patch

from agent_framework import LLMClient, LLMConfig, LLMError, MockLLM


class FakeResponse:
    """模拟 urllib 响应对象。"""

    def __init__(self, payload: dict):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps(self._payload).encode("utf-8")


def response_payload(content: str = "ok", *, tool_calls: list | None = None) -> dict:
    """构造 OpenAI 风格的响应。"""
    return {
        "choices": [
            {
                "message": {
                    "content": content,
                    "tool_calls": tool_calls or [],
                }
            }
        ],
        "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
    }


class LLMConfigTests(unittest.TestCase):
    """环境变量应在实例创建时读取，而不是在模块导入时冻结。"""

    def test_defaults_and_env_override(self):
        old = os.environ.copy()
        try:
            with patch.dict(
                os.environ,
                {
                    "LLM_BASE_URL": "https://example.test/v1",
                    "LLM_API_KEY": "test-key",
                    "LLM_MODEL": "test-model",
                    "LLM_MAX_RETRIES": "3",
                    "LLM_RETRY_BACKOFF_SECONDS": "0",
                },
                clear=False,
            ):
                config = LLMConfig.from_env()
                self.assertEqual(config.base_url, "https://example.test/v1")
                self.assertEqual(config.api_key, "test-key")
                self.assertEqual(config.model, "test-model")
                self.assertEqual(config.max_retries, 3)
                self.assertEqual(config.retry_backoff_seconds, 0.0)
                # 直接实例化也应读取当前环境。
                self.assertEqual(LLMConfig().model, "test-model")
        finally:
            os.environ.clear()
            os.environ.update(old)


class LLMClientTests(unittest.TestCase):
    """客户端应重试可重试错误，并保留 usage 信息。"""

    def test_retry_on_network_error_and_usage(self):
        with patch("agent_framework.core.llm.urllib.request.urlopen") as urlopen:
            urlopen.side_effect = [
                urllib.error.URLError("temporary"),
                FakeResponse(response_payload("hello")),
            ]
            client = LLMClient(
                LLMConfig(
                    base_url="https://example.test/v1",
                    api_key="k",
                    model="m",
                    max_retries=1,
                    retry_backoff_seconds=0,
                )
            )
            result = client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(result["content"], "hello")
        self.assertEqual(result["usage"]["total_tokens"], 18)
        self.assertEqual(urlopen.call_count, 2)

    def test_http_400_is_not_retried(self):
        with patch("agent_framework.core.llm.urllib.request.urlopen") as urlopen:
            urlopen.side_effect = urllib.error.HTTPError(
                "https://example.test", 400, "bad request", {}, io.BytesIO(b"bad")
            )
            client = LLMClient(
                LLMConfig(api_key="k", max_retries=3, retry_backoff_seconds=0)
            )
            with self.assertRaises(LLMError):
                client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(urlopen.call_count, 1)

    def test_tool_call_arguments_are_parsed(self):
        payload = response_payload(
            "",
            tool_calls=[
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "calculator",
                        "arguments": json.dumps({"expression": "2+3"}),
                    },
                }
            ],
        )
        with patch("agent_framework.core.llm.urllib.request.urlopen", return_value=FakeResponse(payload)):
            client = LLMClient(LLMConfig(api_key="k", max_retries=0))
            result = client.chat([{"role": "user", "content": "hi"}], tools=[{"name": "calculator"}])
        self.assertEqual(result["tool_calls"][0]["name"], "calculator")
        self.assertEqual(result["tool_calls"][0]["arguments"], {"expression": "2+3"})


class MockLLMTests(unittest.TestCase):
    """MockLLM 保持脚本顺序并返回默认 usage。"""

    def test_script_sequence_and_usage(self):
        llm = MockLLM([
            {"content": "first", "usage": {"total_tokens": 3}},
            {"content": "second"},
            {"content": "third"},
        ])
        first = llm.chat([])
        second = llm.chat([])
        third = llm.chat([])
        self.assertEqual(first["content"], "first")
        self.assertEqual(first["usage"]["total_tokens"], 3)
        self.assertEqual(second["content"], "second")
        self.assertEqual(second["usage"]["total_tokens"], 0)
        self.assertEqual(third["content"], "third")
        self.assertEqual(llm.chat([])["content"], "(mock) 没有更多脚本响应")


if __name__ == "__main__":
    unittest.main()
