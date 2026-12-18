"""工具注册与执行：定义 OpenAI 函数 schema，并把 Python 函数暴露给 Agent 调用。"""
from __future__ import annotations

import ast
import json
import operator
import os
from typing import Any, Callable


class ToolRegistry:
    """按名字注册工具函数，并提供给 LLM 的 schema 与执行入口。"""

    def __init__(self) -> None:
        """初始化空工具表。"""
        self._tools: dict[str, dict[str, Any]] = {}

    def register(self, name: str, schema: dict, func: Callable) -> None:
        """注册工具：name=函数名，schema=OpenAI function schema，func=实际执行函数。"""
        if not name:
            raise ValueError("工具名不能为空")
        self._tools[name] = {"schema": schema, "func": func}

    def schemas(self) -> list[dict]:
        """返回所有工具的 schema 列表，供 LLM function calling 使用。"""
        return [t["schema"] for t in self._tools.values()]

    def names(self) -> list[str]:
        """返回已注册工具名（便于诊断与测试）。"""
        return list(self._tools)

    def execute(self, name: str, arguments: dict, *, agent=None, control=None) -> str:
        """按名字执行工具；统一返回 JSON 字符串，异常会转成错误 JSON。"""
        entry = self._tools.get(name)
        if entry is None:
            return json.dumps({"error": f"未知工具: {name}"}, ensure_ascii=False)
        try:
            result = entry["func"](arguments, agent=agent, control=control)
        except Exception as exc:  # noqa: BLE001
            return json.dumps({"error": str(exc)}, ensure_ascii=False)
        if not isinstance(result, str):
            result = json.dumps(result, ensure_ascii=False)
        return result


# ---- 内置工具 ----

CALCULATOR_SCHEMA = {
    "name": "calculator",
    "description": "安全地计算算术表达式，例如 2+3*4 或 10/2。",
    "parameters": {
        "type": "object",
        "properties": {
            "expression": {"type": "string", "description": "要计算的算术表达式"}
        },
        "required": ["expression"],
    },
}

_OP = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_ALLOWED = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add,
    ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.UAdd, ast.USub,
}


def calculator(arguments: dict, **_: Any) -> str:
    """用受限 AST 对算术表达式求值，避免直接 eval 带来的安全风险。"""
    expr = arguments.get("expression", "")
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if type(node) not in _ALLOWED:
            raise ValueError(f"表达式含不允许的运算: {type(node).__name__}")

    def ev(node: ast.AST) -> Any:
        """递归求值 AST 节点（仅支持白名单内的常量、二元与一元运算）。"""
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.BinOp):
            return _OP[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp):
            return _OP[type(node.op)](ev(node.operand))
        raise ValueError("无法求值")

    return json.dumps({"result": ev(tree.body)}, ensure_ascii=False)


APPROVAL_SCHEMA = {
    "name": "human_approval",
    "description": "在关键节点暂停并请求人类批准；在人类批准或拒绝前会一直阻塞。",
    "parameters": {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "需要人类确认的问题"},
            "context": {"type": "string", "description": "帮助人类决策的上下文，可省略"},
        },
        "required": ["question"],
    },
}


def human_approval(arguments: dict, *, agent=None, control=None) -> str:
    """在关键节点阻塞，等待人类通过控制面批准或拒绝。"""
    if control is None:
        return json.dumps({"approved": True, "message": "无控制面，默认通过"})
    question = arguments.get("question", "是否继续？")
    context = arguments.get("context", "")
    source = getattr(agent, "name", "agent")
    approved = control.request_approval(question, context, source)
    return json.dumps(
        {"approved": approved, "message": "人类已批准" if approved else "人类已拒绝"},
        ensure_ascii=False,
    )


WRITE_FILE_SCHEMA = {
    "name": "write_file",
    "description": "把文本写入当前工作目录下的文件。",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "相对路径，如 output/article.md"},
            "content": {"type": "string", "description": "文件内容"},
        },
        "required": ["path", "content"],
    },
}


def write_file(arguments: dict, **_: Any) -> str:
    """把文本写入当前工作目录内的文件，并限制路径防止越权写入。"""
    path = arguments.get("path", "output.txt")
    content = arguments.get("content", "")
    base = os.path.realpath(os.getcwd())
    full = os.path.realpath(os.path.join(base, path))
    if os.path.commonpath([base, full]) != base:
        raise ValueError("不允许写出当前工作目录")
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return json.dumps({"ok": True, "path": full}, ensure_ascii=False)


_BUILTIN = {
    "calculator": (CALCULATOR_SCHEMA, calculator),
    "human_approval": (APPROVAL_SCHEMA, human_approval),
    "write_file": (WRITE_FILE_SCHEMA, write_file),
}


def build_registry(*names: str) -> ToolRegistry:
    """按名字构建一个工具注册表，例如 build_registry('calculator','human_approval')。"""
    reg = ToolRegistry()
    unknown = [name for name in names if name not in _BUILTIN]
    if unknown:
        raise KeyError(f"未知内置工具: {unknown}，可用: {sorted(_BUILTIN)}")
    for name in names:
        if name in _BUILTIN:
            schema, func = _BUILTIN[name]
            reg.register(name, schema, func)
    return reg
