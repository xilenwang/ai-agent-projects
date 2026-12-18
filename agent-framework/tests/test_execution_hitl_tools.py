"""调度、审批、工具与重试测试。"""
from __future__ import annotations

import json
import os
import shutil
import threading
import unittest

from agent_framework import (
    ControlPlane,
    DAGScheduler,
    RetryPolicy,
    SequentialScheduler,
    Step,
    ToolRegistry,
    build_registry,
    run_with_retry,
)


class FakeAgent:
    def __init__(self, barrier: threading.Barrier | None = None):
        self.barrier = barrier
        self.seen_context = None

    def run(self, task: str, context=None) -> str:
        self.seen_context = context
        if self.barrier is not None:
            self.barrier.wait(timeout=2)
        return f"ok:{task}"


class SchedulerTests(unittest.TestCase):
    def test_dag_parallel_wave(self):
        barrier = threading.Barrier(2)
        agents = {"a": FakeAgent(barrier), "b": FakeAgent(barrier), "c": FakeAgent()}
        steps = [
            Step("left", "Left", "a"),
            Step("right", "Right", "b"),
            Step("join", "Join", "c", depends_on=["left", "right"]),
        ]
        results = DAGScheduler(agents, ControlPlane(), max_workers=2).run(steps, "task")
        self.assertEqual(results["left"], "ok:完成子任务「Left」。\n总体目标：task")
        self.assertEqual(set(results), {"left", "right", "join"})

    def test_dag_rejects_cycle(self):
        steps = [
            Step("a", "A", "x", depends_on=["b"]),
            Step("b", "B", "x", depends_on=["a"]),
        ]
        with self.assertRaises(ValueError):
            DAGScheduler({"x": FakeAgent()}, ControlPlane()).run(steps, "task")

    def test_sequential_runs_in_order_and_passes_context(self):
        agents = {"worker": FakeAgent()}
        steps = [
            Step("a", "A", "worker"),
            Step("b", "B", "worker", depends_on=["a"]),
        ]
        results = SequentialScheduler(agents, ControlPlane()).run(steps, "task")
        self.assertEqual(set(results), {"a", "b"})
        self.assertEqual(agents["worker"].seen_context, {"a": results["a"]})

    def test_unknown_agent_is_skipped(self):
        results = SequentialScheduler({"x": FakeAgent()}, ControlPlane()).run(
            [Step("a", "A", "missing")], "task"
        )
        self.assertEqual(results, {"a": ""})


class ControlPlaneTests(unittest.TestCase):
    def test_inject_and_drain(self):
        control = ControlPlane()
        control.inject("worker", "hello", "message")
        control.inject("worker", "redo", "redirect")
        self.assertEqual(control.drain_inbox("worker"), [("message", "hello"), ("redirect", "redo")])
        self.assertEqual(control.drain_inbox("worker"), [])

    def test_approval_blocking_and_resolution(self):
        control = ControlPlane()
        result = {}
        thread = threading.Thread(
            target=lambda: result.setdefault("approved", control.request_approval("ok?", "ctx", "agent"))
        )
        thread.start()
        for _ in range(100):
            pending = control.pending_approvals()
            if pending:
                break
            thread.join(0.01)
        self.assertEqual(len(pending), 1)
        self.assertTrue(control.resolve_approval(pending[0]["id"], True))
        thread.join(2)
        self.assertTrue(result["approved"])
        self.assertFalse(control.resolve_approval("missing", True))

    def test_snapshot_contains_agents_and_log(self):
        control = ControlPlane()
        control.register_agent("a")
        control.set_status("a", "working")
        snap = control.snapshot()
        self.assertEqual(snap["agents"]["a"], "working")
        self.assertTrue(snap["log"])


class ToolTests(unittest.TestCase):
    def test_calculator_and_registry_errors(self):
        reg = build_registry("calculator")
        out = json.loads(reg.execute("calculator", {"expression": "2+3*4"}))
        self.assertEqual(out["result"], 14)
        self.assertIn("error", json.loads(reg.execute("unknown", {})))
        with self.assertRaises(KeyError):
            build_registry("not-a-tool")

    def test_write_file_contains_inside_workdir_and_blocks_escape(self):
        rel = os.path.join("tests", "_write_tmp", "b.txt")
        base = os.getcwd()
        try:
            out = json.loads(
                build_registry("write_file").execute("write_file", {"path": rel, "content": "hi"})
            )
            self.assertTrue(out["ok"])
            with open(os.path.join(base, rel), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "hi")
            out = json.loads(
                build_registry("write_file").execute("write_file", {"path": "../escape.txt", "content": "x"})
            )
            self.assertIn("error", out)
        finally:
            shutil.rmtree(os.path.join(base, "tests", "_write_tmp"), ignore_errors=True)

    def test_retry_policy(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise ValueError("no")
            return "ok"

        self.assertEqual(run_with_retry(flaky, RetryPolicy(max_attempts=3)), "ok")
        self.assertEqual(calls["n"], 3)


if __name__ == "__main__":
    unittest.main()
