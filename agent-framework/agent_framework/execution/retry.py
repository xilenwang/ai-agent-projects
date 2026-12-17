"""失败重试与回滚策略。"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, TypeVar

T = TypeVar("T")


@dataclass
class RetryPolicy:
    """重试策略配置：最多尝试次数、退避时间与可重试的异常类型。"""

    max_attempts: int = 1
    backoff_seconds: float = 0.0
    retry_on: tuple = (Exception,)


def run_with_retry(fn: Callable[[], T], policy: RetryPolicy | None = None) -> T:
    """按策略重试 fn；policy 为 None 或 max_attempts<=1 时直接执行一次。"""
    if policy is None or policy.max_attempts <= 1:
        return fn()
    last: Exception | None = None
    for attempt in range(policy.max_attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if not isinstance(exc, policy.retry_on):
                raise
            if attempt < policy.max_attempts - 1 and policy.backoff_seconds > 0:
                time.sleep(policy.backoff_seconds)
    assert last is not None
    raise last
