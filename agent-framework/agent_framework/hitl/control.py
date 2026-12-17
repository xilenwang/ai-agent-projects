"""人机协作控制面（ControlPlane）。

这是整个框架「人机协作」的中枢，线程安全，可被终端、Web 看板同时操作：
- 审批闸门：Agent 调 human_approval 后在此阻塞，直到人类批准/拒绝；
- 随时介入：人类可向任意 Agent 注入消息，Agent 在下一轮循环读取；
- 改派：注入 redirect 指令，由编排器/Agent 据此调整；
- 状态与事件日志：供看板实时展示。
"""
from __future__ import annotations

import itertools
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime


@dataclass
class ApprovalRecord:
    """一条审批闸门挂起项（等待人类批准/拒绝）。"""

    id: str
    question: str
    context: str
    source: str
    created_at: str
    status: str = "pending"


class ControlPlane:
    """线程安全的人机协作控制面：审批、实时介入、改派、状态与日志。"""

    def __init__(self) -> None:
        """初始化锁、审批事件表、收件箱、状态表与日志队列。"""
        self._lock = threading.RLock()
        self._seq = itertools.count(1)
        self._approvals: dict[str, ApprovalRecord] = {}
        self._events: dict[str, threading.Event] = {}
        self._results: dict[str, bool] = {}
        self._inbox: dict[str, list[tuple[str, str]]] = {}
        self._status: dict[str, str] = {}
        self._log: deque[dict] = deque(maxlen=500)

    # ---- 日志与状态 ----
    def log(self, source: str, level: str, message: str) -> None:
        """向事件日志追加一条带时间戳的记录，供终端/看板展示。"""
        with self._lock:
            self._log.append(
                {
                    "ts": datetime.now().isoformat(timespec="seconds"),
                    "source": source,
                    "level": level,
                    "message": message,
                }
            )

    def register_agent(self, agent: str) -> None:
        """登记智能体并默认置为 idle（若尚未登记）。"""
        with self._lock:
            self._status.setdefault(agent, "idle")

    def set_status(self, agent: str, status: str) -> None:
        """更新智能体状态并写入事件日志。"""
        with self._lock:
            self._status[agent] = status
        self.log(agent, "status", status)

    # ---- 审批闸门 ----
    def request_approval(self, question: str, context: str, source: str) -> bool:
        """阻塞直到人类批准或拒绝，返回是否批准。"""
        aid = f"ap-{next(self._seq)}"
        ev = threading.Event()
        with self._lock:
            self._approvals[aid] = ApprovalRecord(
                id=aid,
                question=question,
                context=context,
                source=source,
                created_at=datetime.now().isoformat(timespec="seconds"),
            )
            self._events[aid] = ev
        self.log(source, "approval_pending", f"{aid}: {question}")
        ev.wait()  # 阻塞，直到人类操作
        with self._lock:
            approved = self._results.get(aid, False)
        return approved

    def resolve_approval(self, aid: str, approved: bool) -> bool:
        """由人类操作调用：批准或拒绝某个审批请求，并唤醒等待它的智能体线程。"""
        with self._lock:
            if aid not in self._events:
                return False
            self._results[aid] = approved
            if aid in self._approvals:
                rec = self._approvals.pop(aid)
                rec.status = "approved" if approved else "rejected"
                source = rec.source
            else:
                source = "unknown"
            self._events[aid].set()
        self.log(source, "approval_resolved", f"{aid}: {'批准' if approved else '拒绝'}")
        return True

    def pending_approvals(self) -> list[dict]:
        """返回当前仍未处理的审批请求列表，供看板展示。"""
        with self._lock:
            return [
                {
                    "id": a.id,
                    "question": a.question,
                    "context": a.context,
                    "source": a.source,
                    "created_at": a.created_at,
                    "status": a.status,
                }
                for a in self._approvals.values()
            ]

    # ---- 随时介入 / 改派 ----
    def inject(self, agent: str, text: str, kind: str = "message") -> None:
        """向指定智能体注入人类消息或改派指令。kind 可选 message / redirect。"""
        with self._lock:
            self._inbox.setdefault(agent, []).append((kind, text))
        self.log("human", "inject", f"-> {agent} [{kind}] {text}")

    def drain_inbox(self, agent: str) -> list[tuple[str, str]]:
        """取出并清空某个智能体待接收的消息。"""
        with self._lock:
            return self._inbox.pop(agent, [])

    # ---- 看板快照 ----
    def snapshot(self) -> dict:
        """返回状态、待审批项与日志快照，供 Web 看板轮询接口使用。"""
        with self._lock:
            return {
                "agents": dict(self._status),
                "approvals": self.pending_approvals(),
                "log": list(self._log),
            }
