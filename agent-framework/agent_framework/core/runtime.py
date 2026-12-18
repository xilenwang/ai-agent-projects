"""组合根（composition root）：从声明式配置装配整个框架。

这是「模块化、便于维护与升级」的核心：智能体用 AgentSpec 声明、规划器/调度器
按名字从注册表创建、组件全部依赖注入。替换或新增一个组件无需改动其余代码。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..execution.scheduler import DAGScheduler, SequentialScheduler
from ..hitl.control import ControlPlane
from ..observability.metrics import RunMetrics
from ..observability.trace import Tracer
from ..planning.llm_planner import LLMPlanner
from ..planning.strategies import ReflectPlanner, SopPlanner
from ..tools.registry import build_registry
from .agent import Agent
from .orchestrator import Orchestrator
from .registry import Registry
from .spec import AgentSpec

# 可替换组件注册表：升级 = 在此 register 新组件，或在 config 里换一个 type 名字。
PLANNERS = Registry()
PLANNERS.register("llm", LLMPlanner)
PLANNERS.register("reflect", ReflectPlanner)
PLANNERS.register("sop", SopPlanner)

SCHEDULERS = Registry()
SCHEDULERS.register("sequential", SequentialScheduler)
SCHEDULERS.register("dag", DAGScheduler)


@dataclass
class FrameworkConfig:
    """框架的声明式配置：智能体、LLM 与可替换组件类型。"""

    agents: list[AgentSpec]
    llm: object
    shared_tools: list[str] = field(default_factory=list)
    planner_type: str = "llm"
    scheduler_type: str = "sequential"
    planner_kwargs: dict = field(default_factory=dict)
    scheduler_kwargs: dict = field(default_factory=dict)
    tracer: object | None = None
    metrics: object | None = None


class Framework:
    """装配好的可运行框架：control + 智能体 + 规划器 + 调度器 + 编排器。"""

    def __init__(self, config: FrameworkConfig):
        """根据配置装配控制面、智能体、规划器、调度器与编排器。"""
        self.config = config
        self.control = ControlPlane()
        self.tracer = config.tracer or Tracer()
        self.metrics = config.metrics or RunMetrics()
        self.tool_registry = build_registry(*config.shared_tools)
        self.agents = {s.name: self._build_agent(s) for s in config.agents}
        self.planner = PLANNERS.create(
            config.planner_type,
            llm=config.llm,
            specs=config.agents,
            control=self.control,
            **config.planner_kwargs,
        )
        self.scheduler = SCHEDULERS.create(
            config.scheduler_type,
            agents=self.agents,
            control=self.control,
            **config.scheduler_kwargs,
        )
        self.orchestrator = Orchestrator(self.planner, self.scheduler, self.control)

    def _build_agent(self, spec: AgentSpec) -> Agent:
        """把 AgentSpec 实例化为运行时 Agent，并按需构建其私有工具集。"""
        tool_names = list(dict.fromkeys([*self.config.shared_tools, *spec.tools]))
        tools = build_registry(*tool_names)
        return Agent(
            spec.name,
            spec.role,
            spec.system_prompt,
            self._llm_for(spec),
            tools,
            self.control,
            spec.max_steps,
            tracer=self.tracer,
            metrics=self.metrics,
        )

    def _llm_for(self, spec: AgentSpec):
        """每个智能体可用自己的 llm 实例（测试/异构），或用共享模型 + 模型名覆盖。"""
        if spec.llm is not None:
            return spec.llm
        llm = self.config.llm
        if spec.model and hasattr(llm, "config"):
            from ..config import LLMConfig

            c = llm.config
            return type(llm)(
                LLMConfig(
                    base_url=c.base_url,
                    api_key=c.api_key,
                    model=spec.model,
                    temperature=c.temperature,
                    timeout=c.timeout,
                )
            )
        return llm

    def run(self, task: str) -> dict[str, str]:
        """对外入口：运行一次完整的多智能体任务。"""
        return self.orchestrator.run(task)
