"""规划器与计划校验测试。"""
from __future__ import annotations

import unittest

from agent_framework import (
    AgentSpec,
    ControlPlane,
    LLMPlanner,
    MockLLM,
    ReflectPlanner,
    SopPlanner,
    Step,
    validate_plan,
)
from agent_framework.planning import parse_plan


def spec(name: str = "worker") -> AgentSpec:
    return AgentSpec(name, "工人", "x", capabilities=["执行"])


class PlanValidationTests(unittest.TestCase):
    def test_valid_and_duplicate_ids(self):
        ok = [Step("a", "A", "worker"), Step("b", "B", "worker", depends_on=["a"])]
        self.assertTrue(validate_plan(ok))
        dup = [Step("a", "A", "worker"), Step("a", "B", "worker")]
        self.assertFalse(validate_plan(dup))
        missing = [Step("a", "A", "worker", depends_on=["missing"])]
        self.assertFalse(validate_plan(missing))
        cycle = [Step("a", "A", "worker", depends_on=["b"]), Step("b", "B", "worker", depends_on=["a"])]
        self.assertFalse(validate_plan(cycle))
        self.assertFalse(validate_plan([]))

    def test_parse_plan_accepts_code_fence(self):
        raw = '```json\n[{"id":"a","title":"A","agent":"worker","depends_on":[]}]\n```'
        steps = parse_plan(raw)
        self.assertIsNotNone(steps)
        self.assertEqual(steps[0].id, "a")

    def test_parse_plan_rejects_bad_json(self):
        self.assertIsNone(parse_plan("not json"))


class PlannerTests(unittest.TestCase):
    def test_llm_planner_retry_and_success(self):
        llm = MockLLM([
            {"content": "not json"},
            {"content": '[{"id":"a","title":"A","agent":"worker","depends_on":[]}]'},
        ])
        planner = LLMPlanner(llm, [spec()], ControlPlane(), max_retries=1)
        steps = planner.plan("do")
        self.assertEqual([s.id for s in steps], ["a"])

    def test_llm_planner_fallback(self):
        llm = MockLLM([{"content": "not json"}])
        planner = LLMPlanner(llm, [spec()], ControlPlane(), max_retries=0)
        steps = planner.plan("do")
        self.assertEqual(steps[0].agent, "worker")
        self.assertEqual(steps[0].id, "s1")

    def test_sop_planner_expands_task_and_validates(self):
        sop = {
            "steps": [
                {"id": "a", "title": "A", "agent": "worker", "depends_on": [], "task": "研究 {task}"},
                {"id": "b", "title": "B", "agent": "worker", "depends_on": ["a"]},
            ]
        }
        steps = SopPlanner(sop).plan("主题X")
        self.assertEqual(steps[0].task, "研究 主题X")
        self.assertEqual(steps[1].depends_on, ["a"])
        with self.assertRaises(ValueError):
            SopPlanner({"steps": []}).plan("x")

    def test_reflect_planner_uses_reviewed_plan(self):
        initial = '[{"id":"a","title":"A","agent":"worker","depends_on":[]}]'
        refined = '[{"id":"a","title":"A","agent":"worker","depends_on":[]},{"id":"b","title":"B","agent":"worker","depends_on":["a"]}]'
        llm = MockLLM([{"content": initial}, {"content": refined}])
        planner = ReflectPlanner(
            llm, [spec()], ControlPlane(), max_retries=0
        )
        steps = planner.plan("do")
        self.assertEqual([s.id for s in steps], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
