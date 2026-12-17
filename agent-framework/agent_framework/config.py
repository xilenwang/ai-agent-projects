"""LLM 与运行时配置。"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class LLMConfig:
    """通过环境变量配置，默认指向 DeepSeek 的 OpenAI 兼容端点。"""

    base_url: str = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com")
    api_key: str = os.environ.get("LLM_API_KEY", "")
    model: str = os.environ.get("LLM_MODEL", "deepseek-chat")
    temperature: float = 0.2
    timeout: int = 120

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """从环境变量构造配置（LLM_BASE_URL / LLM_API_KEY / LLM_MODEL）。"""
        return cls()
