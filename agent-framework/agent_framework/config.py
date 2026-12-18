"""LLM 与运行时配置。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    """读取当前进程环境变量（在实例创建时读取，便于测试与运行时切换）。"""
    return os.environ.get(name, default)


@dataclass
class LLMConfig:
    """通过环境变量配置，默认指向 DeepSeek 的 OpenAI 兼容端点。

    环境变量在实例创建时读取，而不是模块导入时冻结。
    """

    base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", "https://api.deepseek.com"))
    api_key: str = field(default_factory=lambda: _env("LLM_API_KEY", ""))
    model: str = field(default_factory=lambda: _env("LLM_MODEL", "deepseek-chat"))
    temperature: float = 0.2
    timeout: int = 120
    max_retries: int = field(default_factory=lambda: int(_env("LLM_MAX_RETRIES", "1")))
    retry_backoff_seconds: float = field(
        default_factory=lambda: float(_env("LLM_RETRY_BACKOFF_SECONDS", "0.5"))
    )

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """从环境变量构造配置（LLM_BASE_URL / LLM_API_KEY / LLM_MODEL 等）。"""
        return cls(
            base_url=_env("LLM_BASE_URL", "https://api.deepseek.com"),
            api_key=_env("LLM_API_KEY", ""),
            model=_env("LLM_MODEL", "deepseek-chat"),
            max_retries=int(_env("LLM_MAX_RETRIES", "1")),
            retry_backoff_seconds=float(_env("LLM_RETRY_BACKOFF_SECONDS", "0.5")),
        )
