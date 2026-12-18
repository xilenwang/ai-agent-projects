"""Agent 工具循环、追踪与指标测试。"""
from __future__ import annotations

import unittest

from agent_framework import (
    AgentSpec,
    ControlPlane,
    Framework,
    FrameworkConfig,
    MockLLM,
)
from agent_framework.core.agent import Agent
from agent_framework.observability import RunMetrics, Tracer
from agent_framework.tools import build_registry


class AgentObservabilityTests(unittest.TestCase):
    """Agent 应记录 LLM/tool span、token 和调用次数。"""

    def test_tool_loop_metrics_and_trace(self):
        control = ControlPlane()
        metrics = RunMetrics()
        tracer = Tracer()
        llm = MockLLM([
            {
                "content": "",
                "tool_calls": [
                    {"id": "c1", "name": "calculator", "arguments": {"expression": "2+3"}}
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
            },
            {
                "content": "done",
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        ])
        agent = Agent(
            "calc",
            "计算助手",
            "你会使用工具。",
            llm,
            build_registry("calculator"),
            control,
            max_steps=4,
            tracer=tracer,
            metrics=metrics,
        )
        result = agent.run("计算 2+3")
        self.assertEqual(result, "done")
        self.assertEqual(metrics.total_tokens, 21)
        self.assertEqual(metrics.llm_calls, 2)
        self.assertEqual(metrics.tool_calls, 1)
        self.assertEqual(metrics.per_agent["calc"]["llm_calls"], 2)
        self.assertEqual(
            [span.name for span in tracer.spans],
            ["llm.chat", "tool.execute", "llm.chat"],
        )
        self.assertEqual(control.snapshot()["agents"]["calc"], "done")
        self.assertTrue(any("calculator" in str(span.metadata) for span in tracer.spans))

    def test_error_marks_agent_error_status(self):
        class FailingLLM:
            def chat(self, messages, tools=None):
                raise RuntimeError("boom")

        control = ControlPlane()
        agent = Agent(
            "bad", "失败", "x", FailingLLM(), build_registry(), control, max_steps=1
        )
        with self.assertRaises(RuntimeError):
            agent.run("x")
        self.assertEqual(control.snapshot()["agents"]["bad"], "error")
        self.assertEqual(control.snapshot()["log"][-1]["level"], "error")

    def test_framework_shares_tools_and_observability(self):
        spec = AgentSpec("worker", "工人", "x", capabilities=["执行"], tools=[])
        fw = Framework(
            FrameworkConfig(
                agents=[spec],
                llm=MockLLM([{"content": "ok"}]),
                shared_tools=["calculator"],
            )
        )
        self.assertIn("calculator", fw.agents["worker"].tools.names())
        self.assertIs(fw.agents["worker"].tracer, fw.tracer)
        self.assertIs(fw.agents["worker"].metrics, fw.metrics)
        self.assertIsInstance(fw.tracer, Tracer)
        self.assertIsInstance(fw.metrics, RunMetrics)

    def test_framework_sop_planner(self):
        spec = AgentSpec(
            "worker", "工人", "x", llm=MockLLM([{"content": "done"}])
        )
        fw = Framework(
            FrameworkConfig(
                agents=[spec],
                llm=MockLLM([]),
                planner_type="sop",
                planner_kwargs={
                    "sop": {
                        "steps": [
                            {
                                "id": "s1",
                                "title": "one",
                                "agent": "worker",
                                "task": "do {task}",
                            }
                        ]
                    }
                },
            )
        )
        self.assertEqual(fw.run("task"), {"s1": "done"})

    def test_tracer_export(self):
        from pathlib import Path

        tracer = Tracer()
        with tracer.span("demo", foo="bar"):
            pass
        with self.assertRaises(ValueError):
            with tracer.span("broken"):
                raise ValueError("bad")
        payload = tracer.to_dict()
        self.assertEqual(payload["spans"][0]["name"], "demo")
        self.assertEqual(payload["spans"][1]["status"], "error")
        path = Path(__file__).with_name("_trace_test.json")
        try:
            written = tracer.export_json(path)
            self.assertTrue(written.exists())
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
