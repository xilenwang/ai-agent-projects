"""单个智能体：系统提示 + 工具循环 + 人机介入。"""
from __future__ import annotations

import json
import time

from ..memory.base import Memory
from ..observability.metrics import RunMetrics
from ..observability.trace import Tracer
from ..tools.registry import ToolRegistry


class Agent:
    """带角色、工具与记忆的单个智能体，负责一次任务内的工具调用循环。"""

    def __init__(
        self,
        name: str,
        role: str,
        system_prompt: str,
        llm,
        tools: ToolRegistry,
        control,
        max_steps: int = 12,
        tracer: Tracer | None = None,
        metrics: RunMetrics | None = None,
    ):
        """保存智能体配置，并把自身注册到人机协作控制面。"""
        self.name = name
        self.role = role
        self.system_prompt = system_prompt
        self.llm = llm
        self.tools = tools
        self.control = control
        self.max_steps = max_steps
        self.memory = Memory()
        self.tracer = tracer or Tracer()
        self.metrics = metrics or RunMetrics()
        self.control.register_agent(name)

    def run(self, task: str, context: dict | None = None) -> str:
        """执行一次任务：注入前置结果、处理人类介入，并反复调用工具直到产出最终文本。"""
        ctx_lines = [f"- {k}: {v}" for k, v in (context or {}).items()]
        user_msg = task
        if ctx_lines:
            user_msg += "\n\n【前置步骤结果】\n" + "\n".join(ctx_lines)
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_msg},
        ]
        self.control.set_status(self.name, "working")
        last_text = ""
        try:
            for step in range(self.max_steps):
                # 1) 读取人类介入 / 改派指令
                for kind, text in self.control.drain_inbox(self.name):
                    if kind == "redirect":
                        messages.append(
                            {"role": "user", "content": f"[人类改派指令，请据此调整工作] {text}"}
                        )
                        self.control.log(self.name, "redirect", text)
                    else:
                        messages.append({"role": "user", "content": f"[人类介入] {text}"})
                        self.control.log(self.name, "message", text)

                # 2) 调用 LLM（记录耗时、追踪与 token）
                schemas = self.tools.schemas()
                started = time.perf_counter()
                with self.tracer.span("llm.chat", agent=self.name, step=step) as span:
                    resp = self.llm.chat(messages, tools=schemas or None)
                    span.metadata["tool_calls"] = len(resp.get("tool_calls") or [])
                self.metrics.record_llm(
                    self.name,
                    resp.get("usage") or {},
                    elapsed_seconds=time.perf_counter() - started,
                )
                content = resp["content"]
                tool_calls = resp["tool_calls"]
                self.control.log(
                    self.name, "llm", (content or "(调用工具)").strip()[:120]
                )

                # 3) 没有工具调用 => 输出最终结果
                if not tool_calls:
                    last_text = content
                    self.memory.remember({"result": content})
                    break

                # 4) 构造 assistant 消息并执行工具
                assistant_msg = {"role": "assistant", "content": content, "tool_calls": []}
                for tc in tool_calls:
                    assistant_msg["tool_calls"].append(
                        {
                            "id": tc.get("id") or "call_0",
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                            },
                        }
                    )
                messages.append(assistant_msg)

                for tc in tool_calls:
                    started = time.perf_counter()
                    with self.tracer.span("tool.execute", agent=self.name, tool=tc["name"]) as span:
                        result = self.tools.execute(
                            tc["name"], tc["arguments"], agent=self, control=self.control
                        )
                        span.metadata["result_preview"] = result[:120]
                    self.metrics.record_tool(
                        self.name, tc["name"], elapsed_seconds=time.perf_counter() - started
                    )
                    self.control.log(self.name, "tool", f"{tc['name']} -> {result[:120]}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.get("id") or "call_0",
                            "content": result,
                        }
                    )
            else:
                last_text = last_text or "(达到最大步数，未产出最终文本)"
        except Exception as exc:  # noqa: BLE001
            self.control.set_status(self.name, "error")
            self.control.log(self.name, "error", str(exc))
            raise
        self.control.set_status(self.name, "done")
        return last_text or "(空结果)"
