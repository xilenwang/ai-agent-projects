"""最小可运行 Demo：多智能体协作 + DAG 并行调度 + 审批闸门 + 随时介入/改派 + 可视化看板。

纯标准库实现，无需 pip 安装任何东西。

用法：
  1) 无密钥端到端验证（mock + DAG 并行 + 自动审批 + 演示介入）：
       python demo.py --mock --auto
  2) 交互式（终端手动批准/拒绝/介入）：
       python demo.py --mock
  3) 打开浏览器看板（默认 http://127.0.0.1:8765）：
       python demo.py --mock --dashboard
  4) 改用顺序调度（而非默认 DAG 并行）：
       python demo.py --mock --sequential
  5) 接入真实模型（DeepSeek/OpenAI/Qwen 等 OpenAI 兼容 API）：
       $env:LLM_BASE_URL="https://api.deepseek.com"
       $env:LLM_API_KEY="sk-..."
       $env:LLM_MODEL="deepseek-chat"
       python demo.py --dashboard
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from agent_framework import (  # noqa: E402
    AgentSpec,
    DashboardServer,
    Framework,
    FrameworkConfig,
    LLMClient,
    LLMConfig,
    MockLLM,
)

TASK = "写一篇约 150 字的短文，介绍『多智能体协作工作流』，最后经人类批准后发布。"

# 含并行分支的计划：research 与 check 无依赖，可并行；draft 依赖两者。
PLAN = [
    {"id": "research", "title": "调研要点", "agent": "researcher", "depends_on": [],
     "task": "整理『多智能体协作工作流』的 3 个核心要点"},
    {"id": "check", "title": "事实核查", "agent": "checker", "depends_on": [],
     "task": "核查调研要点的准确性与完整性，给出核查结论"},
    {"id": "draft", "title": "撰写初稿", "agent": "writer", "depends_on": ["research", "check"],
     "task": "基于调研要点与核查结论写一段约 150 字的正文，可保存为文件"},
    {"id": "review", "title": "审校并发布", "agent": "reviewer", "depends_on": ["draft"],
     "task": "审校初稿、定稿，并在发布前调用 human_approval 请求批准"},
]


def build_mock_specs():
    """构造 mock 模式的 AgentSpec；每个智能体带确定性脚本，用于无密钥演示。"""
    return [
        AgentSpec(
            "researcher", "调研员",
            "你是调研员，负责收集并提炼事实要点，输出精炼的要点列表。",
            capabilities=["信息收集", "要点提炼"],
            llm=MockLLM([{"content": "要点：\n1) 多智能体协作把复杂任务拆成子任务并派发给专职智能体。\n"
                                       "2) 智能体通过工具调用与 MCP/A2A 等协议彼此协作。\n"
                                       "3) 人类在关键节点把关，保证结果可信可控。"}], delay=0.35),
        ),
        AgentSpec(
            "checker", "事实核查员",
            "你是事实核查员，负责核对要点准确性与完整性，给出核查结论。",
            capabilities=["事实核查", "准确性验证"],
            llm=MockLLM([{"content": "核查结论：3 条要点准确、完整，可进入写作。"}], delay=0.35),
        ),
        AgentSpec(
            "writer", "写手",
            "你是写手，负责把要点改写成流畅正文，可用 write_file 保存。",
            capabilities=["写作", "润色"], tools=["write_file"],
            llm=MockLLM([{"content": "初稿：多智能体协作工作流把一个大任务拆成若干子任务，"
                                      "交给各自专长的智能体接力完成；它们通过工具与协议彼此衔接，"
                                      "而人类在发布等关键节点保留最终决定权，兼顾效率与可控性。"}]),
        ),
        AgentSpec(
            "reviewer", "审校",
            "你是审校，负责定稿。发布前必须调用 human_approval 工具请求人类批准。",
            capabilities=["审校", "质量把关"], tools=["human_approval"],
            llm=MockLLM([
                {"content": "审校完成，等待人类批准后发布。",
                 "tool_calls": [{"id": "call_1", "name": "human_approval",
                                 "arguments": {"question": "是否发布这篇《多智能体协作工作流》短文？",
                                               "context": "Demo 流程"}}]},
                {"content": "已发布：多智能体协作工作流把复杂任务拆解、派发给专职智能体，"
                            "智能体通过工具与协议协作，人类在关键节点审批把关，"
                            "最终高效且可控地产出结果。"},
            ]),
        ),
    ]


def build_real_specs():
    """构造真实模式的 AgentSpec；多个智能体共享同一个 LLMClient。"""
    return [
        AgentSpec("researcher", "调研员",
                  "你是调研员，负责收集并提炼事实要点，输出精炼的要点列表。",
                  capabilities=["信息收集", "要点提炼"], tools=["calculator"]),
        AgentSpec("checker", "事实核查员",
                  "你是事实核查员，负责核对要点准确性与完整性，给出核查结论。",
                  capabilities=["事实核查", "准确性验证"]),
        AgentSpec("writer", "写手",
                  "你是写手，负责把要点改写成流畅正文，可用 write_file 保存。",
                  capabilities=["写作", "润色"], tools=["write_file"]),
        AgentSpec("reviewer", "审校",
                  "你是审校，负责定稿。发布前必须调用 human_approval 工具请求人类批准。",
                  capabilities=["审校", "质量把关"], tools=["human_approval"]),
    ]


HELP = """
可用命令：
  status                 查看智能体状态与待审批项
  a <审批id>             批准某个待审批项
  r <审批id>             拒绝某个待审批项
  say <智能体> <内容>     给某个智能体发介入消息
  red <智能体> <内容>     给某个智能体发改派指令
  q                      退出
"""


def console_loop(control, orch_thread):
    """终端交互循环：读取命令，处理审批、介入与改派，直到输入 q。"""
    print(HELP)
    announced = False
    while True:
        if not announced and not orch_thread.is_alive():
            print("[编排器已结束]")
            announced = True
        try:
            line = input(">>> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        parts = line.split(maxsplit=2)
        cmd = parts[0].lower()
        if cmd in ("q", "quit", "exit"):
            break
        elif cmd == "status":
            snap = control.snapshot()
            print("智能体:", snap["agents"])
            print("待审批:", snap["approvals"])
        elif cmd in ("a", "approve") and len(parts) >= 2:
            print("已批准" if control.resolve_approval(parts[1], True) else "未找到该审批")
        elif cmd in ("r", "reject") and len(parts) >= 2:
            print("已拒绝" if control.resolve_approval(parts[1], False) else "未找到该审批")
        elif cmd == "say" and len(parts) >= 3:
            control.inject(parts[1], parts[2], "message")
            print(f"已向 {parts[1]} 注入消息")
        elif cmd in ("red", "redirect") and len(parts) >= 3:
            control.inject(parts[1], parts[2], "redirect")
            print(f"已向 {parts[1]} 注入改派指令")
        else:
            print("未知命令")


def main():
    """解析参数、装配框架、启动看板和编排线程，并输出最终结果。"""
    ap = argparse.ArgumentParser(description="多智能体协作框架 Demo")
    ap.add_argument("--mock", action="store_true", help="用 MockLLM 无密钥跑通")
    ap.add_argument("--auto", action="store_true", help="自动批准审批（配合 --mock 做端到端验证）")
    ap.add_argument("--dashboard", action="store_true", help="启动 Web 看板")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--sequential", action="store_true", help="用顺序调度（默认 DAG 并行）")
    args = ap.parse_args()

    if args.mock:
        planner_llm = MockLLM([{"content": json.dumps(PLAN, ensure_ascii=False)}])
        specs = build_mock_specs()
    else:
        config = LLMConfig.from_env()
        if not config.api_key:
            print("请先设置 LLM_API_KEY（以及可选的 LLM_BASE_URL / LLM_MODEL），"
                  "或使用 --mock 无密钥跑通。")
            sys.exit(1)
        planner_llm = LLMClient(config)
        specs = build_real_specs()

    fw = Framework(
        FrameworkConfig(
            agents=specs,
            llm=planner_llm,
            scheduler_type="sequential" if args.sequential else "dag",
            scheduler_kwargs={} if args.sequential else {"max_workers": 4},
        )
    )
    control = fw.control

    if args.dashboard:
        DashboardServer(control, args.port).start()
        print(f"看板已启动: http://127.0.0.1:{args.port}")

    print(f"任务: {TASK}")
    print(f"调度器: {'sequential' if args.sequential else 'dag'}（research 与 check 并行）\n")

    results_holder: dict = {}
    done = threading.Event()

    def run():
        """在后台线程中运行编排器并保存结果。"""
        try:
            results_holder.update(fw.run(TASK))
        finally:
            done.set()

    if args.auto:
        control.inject("writer", "请把语气写得再通俗一点。", "message")

    orch_thread = threading.Thread(target=run, daemon=True)
    t0 = time.time()
    orch_thread.start()

    if args.auto:
        stop = threading.Event()

        def auto():
            """自动模式：周期性批准所有待审批项，方便无人值守测试。"""
            while not stop.is_set():
                for ap in control.pending_approvals():
                    control.resolve_approval(ap["id"], True)
                time.sleep(0.3)

        auto_thread = threading.Thread(target=auto, daemon=True)
        auto_thread.start()
        orch_thread.join(timeout=60)
        stop.set()
        if orch_thread.is_alive():
            print("60 秒后仍未结束，可能卡在审批上。")
        print(f"\n总耗时: {time.time() - t0:.2f} 秒")
    else:
        console_loop(control, orch_thread)
        orch_thread.join(timeout=5)

    if results_holder:
        print("\n=== 最终结果 ===")
        for k, v in results_holder.items():
            print(f"[{k}] {v}")
    print("\n=== 运行指标 ===")
    print(json.dumps(fw.metrics.to_dict(), ensure_ascii=False, indent=2))
    print("\n=== 事件日志 ===")
    for l in control.snapshot()["log"]:
        print(f"[{l['ts']}] {l['source']}: {l['message']}")


if __name__ == "__main__":
    main()
