"""深度调研的运行时配置。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ResearchConfig:
    """深度调研的运行参数：子问题数量、并行度、重试与搜索设置等。"""

    max_questions: int = 3        # 拆解出的子问题数量
    max_workers: int = 4          # 并行调研线程数
    max_retries: int = 2          # JSON 解析失败重试次数
    sources_per_query: int = 3    # 每个搜索词返回的结果数
    page_chars: int = 4000        # 抓取网页截断长度
    researcher_max_steps: int = 12  # 单个调研员的最大工具循环步数
    search_langs: list[str] = field(default_factory=lambda: ["en", "zh"])  # Wikipedia 语种
    output_dir: str = "output"
