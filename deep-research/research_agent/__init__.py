"""Deep Research Mini —— 深度调研 Agent（简历项目）。

复用同仓库的 agent-framework 作为引擎（模型层 / 工具层 / 控制面），
在其上实现「拆解 → 并行调研 → 结构化引用 → 综合成报告」的深度调研工作流。
"""
import os
import sys

# 让本项目能 import 同仓库的 agent-framework（也可用 pip install -e ../agent-framework 替代）
_PARENT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "agent-framework"))
if _PARENT not in sys.path:
    sys.path.insert(0, _PARENT)

from .models import Citation, Claim, Finding, Report, Section, normalize_url  # noqa: E402
from .workflow import ResearchWorkflow  # noqa: E402

__all__ = [
    "Citation",
    "Claim",
    "Finding",
    "Report",
    "Section",
    "normalize_url",
    "ResearchWorkflow",
]
