"""单次 LLM 规划器：带角色/能力花名册 + JSON 解析失败重试。"""
from __future__ import annotations

import json

from .base import Step, validate_plan


class LLMPlanner:
    """单次 LLM 规划器：让模型根据 AgentSpec 花名册生成 JSON 形式的执行计划。"""

    def __init__(self, llm, specs, control, max_retries: int = 2):
        """保存规划模型、智能体规格、控制面与最大重试次数。"""
        self.llm = llm
        self.specs = list(specs)
        self.control = control
        self.max_retries = max_retries

    def _roster_text(self) -> str:
        """把智能体规格格式化成花名册文本，供系统提示词使用。"""
        parts = [getattr(s, "describe", lambda: str(s))() for s in self.specs]
        return "；".join(parts)

    def _system_prompt(self) -> str:
        """构造规划系统提示，要求模型只输出特定字段的 JSON 数组。"""
        return (
            "你是任务规划器。把任务拆解成多个子任务，并分派给指定智能体。\n"
            f"可用智能体（含角色与能力）：{self._roster_text()}。\n"
            "只输出 JSON 数组，每个元素含字段：id、title、agent、"
            "depends_on（字符串数组，可为空）、task（给该智能体的具体指令）。\n"
            "agent 字段必须从上面的智能体名单中选择。不要输出任何解释文字或代码围栏。"
        )

    def _parse(self, raw: str) -> list[Step] | None:
        """去掉 Markdown 代码围栏后解析 JSON，并校验计划是否合法；失败返回 None。"""
        try:
            text = raw.strip()
            if text.startswith("```"):
                text = text.strip("`")
                if text.startswith("json"):
                    text = text[4:]
            steps = [Step.from_dict(d) for d in json.loads(text)]
            return steps if validate_plan(steps) else None
        except Exception:  # noqa: BLE001
            return None

    def plan(self, task: str) -> list[Step]:
        """生成执行计划；解析失败时把错误反馈给模型重试，最终回退为顺序执行。"""
        messages = [
            {"role": "system", "content": self._system_prompt()},
            {"role": "user", "content": task},
        ]
        # 总尝试次数为 1 + max_retries；每次失败都把模型的原始输出与纠正提示追加到对话中。
        for attempt in range(self.max_retries + 1):
            resp = self.llm.chat(messages)
            raw = resp["content"].strip()
            steps = self._parse(raw)
            if steps is not None:
                self.control.log(
                    "planner", "plan",
                    json.dumps([s.to_dict() for s in steps], ensure_ascii=False),
                )
                return steps
            self.control.log("planner", "warn", f"第 {attempt + 1} 次解析失败，重试")
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {
                    "role": "user",
                    "content": "你刚才的输出无法解析为合法 JSON。请只输出 JSON 数组，"
                               "不要任何解释文字或代码围栏。",
                }
            )
        # 多次解析失败：退化为每个智能体按注册顺序各执行一步，保证流程仍可完成。
        fallback = [
            Step(id=f"s{i + 1}", title=s.name, agent=s.name)
            for i, s in enumerate(self.specs)
        ]
        self.control.log(
            "planner", "plan",
            json.dumps([s.to_dict() for s in fallback], ensure_ascii=False),
        )
        return fallback
