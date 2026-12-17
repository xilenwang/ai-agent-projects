"""一个属于你自己的、可扩展的多智能体协作框架（分层 + 组合根）。

分层：
- core          —— 模型、智能体、编排器、组合根（Framework / AgentSpec / Registry）
- planning      —— 任务拆分（LLMPlanner 带重试，其余策略占位）
- execution     —— 调度（顺序 + DAG 并行）、重试
- tools / memory / hitl / serve / observability / evaluation
"""
from .config import LLMConfig
from .core import (
    Agent,
    AgentSpec,
    Framework,
    FrameworkConfig,
    LLMClient,
    LLMError,
    MockLLM,
    Orchestrator,
    Registry,
)
from .execution import (
    DAGScheduler,
    RetryPolicy,
    Scheduler,
    SequentialScheduler,
    run_with_retry,
)
from .hitl import ControlPlane
from .memory import Memory
from .planning import LLMPlanner, Planner, Step, validate_plan
from .serve import DashboardServer
from .tools import ToolRegistry, build_registry

__all__ = [
    "Agent",
    "AgentSpec",
    "Framework",
    "FrameworkConfig",
    "LLMClient",
    "LLMError",
    "MockLLM",
    "Orchestrator",
    "Registry",
    "LLMConfig",
    "DAGScheduler",
    "RetryPolicy",
    "Scheduler",
    "SequentialScheduler",
    "run_with_retry",
    "ControlPlane",
    "Memory",
    "LLMPlanner",
    "Planner",
    "Step",
    "validate_plan",
    "DashboardServer",
    "ToolRegistry",
    "build_registry",
]
