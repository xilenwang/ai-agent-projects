"""统一的 LLM 调用层。

用标准库 urllib 直接打 OpenAI 兼容的 /chat/completions，因此 DeepSeek / OpenAI /
Qwen(DashScope 兼容模式) / Moonshot 等只需换 base_url 与 model，无需任何第三方依赖。
另附 MockLLM，按脚本顺序返回确定性结果，用于无密钥地验证整条流水线。
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Iterable

from ..config import LLMConfig


class LLMError(RuntimeError):
    """调用云端模型失败时抛出。retryable 表示是否值得自动重试。"""

    def __init__(self, message: str, *, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


class LLMClient:
    """封装 OpenAI 兼容的 /chat/completions 接口，统一返回 content 与 tool_calls。"""

    def __init__(self, config: LLMConfig):
        """保存模型配置。"""
        self.config = config

    def _chat_once(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """发送一次请求并解析响应；不做重试。"""
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
        }
        if tools:
            # OpenAI function calling 约定：每个工具用 {"type":"function","function":schema} 包装。
            payload["tools"] = [{"type": "function", "function": t} for t in tools]
            payload["tool_choice"] = "auto"

        url = self.config.base_url.rstrip("/") + "/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            # 4xx（除限流 429）通常是请求本身有问题，不重试；5xx/429 可重试。
            retryable = exc.code == 429 or 500 <= exc.code < 600
            raise LLMError(f"HTTP {exc.code}: {body}", retryable=retryable) from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"网络错误: {exc.reason}", retryable=True) from exc
        except TimeoutError as exc:
            raise LLMError("请求超时", retryable=True) from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LLMError(f"响应不是合法 JSON: {exc}", retryable=True) from exc

        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError) as exc:
            raise LLMError(f"响应格式异常: {data}") from exc

        content = msg.get("content") or ""
        tool_calls = []
        # 模型返回的 arguments 是 JSON 字符串，这里解析成 Python dict 供后续执行。
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            try:
                arguments = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {"_raw": fn.get("arguments") or ""}
            tool_calls.append(
                {"id": tc.get("id"), "name": fn.get("name"), "arguments": arguments}
            )
        usage = data.get("usage") or {}
        usage = {
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
            "total_tokens": int(usage.get("total_tokens") or 0),
        }
        return {"content": content, "tool_calls": tool_calls, "usage": usage}

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """发送一轮对话，返回 {'content': str, 'tool_calls': [...], 'usage': {...}}。

        tool_calls 的每个元素形如 {'id','name','arguments'}；对可重试错误按
        LLMConfig.max_retries / retry_backoff_seconds 做指数退避重试。
        """
        attempts = 1 + max(0, int(getattr(self.config, "max_retries", 0)))
        last_error: LLMError | None = None
        for attempt in range(attempts):
            try:
                return self._chat_once(messages, tools)
            except LLMError as exc:
                last_error = exc
                if not exc.retryable or attempt >= attempts - 1:
                    raise
                backoff = float(getattr(self.config, "retry_backoff_seconds", 0.0))
                if backoff > 0:
                    time.sleep(backoff * (2 ** attempt))
        assert last_error is not None
        raise last_error


class MockLLM:
    """按脚本顺序返回确定性结果。

    script 的每个元素是 {'content': str} 或
    {'content': str, 'tool_calls': [{'id','name','arguments'}]}。
    """

    def __init__(self, script: Iterable[dict], delay: float = 0.0):
        """初始化脚本序列与可选延迟（delay 可用于测试并发耗时）。"""
        self._script = list(script)
        self._delay = delay
        self._i = 0

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """按脚本顺序返回下一条响应；脚本耗尽时返回占位文本。"""
        if self._delay > 0:
            time.sleep(self._delay)
        if self._i >= len(self._script):
            return {"content": "(mock) 没有更多脚本响应", "tool_calls": [],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
        item = self._script[self._i]
        self._i += 1
        usage = item.get("usage") or {}
        return {
            "content": item.get("content", ""),
            "tool_calls": item.get("tool_calls", []),
            "usage": {
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            },
        }
