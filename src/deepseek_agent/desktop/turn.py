"""工作台每次只运行一轮对话。后台线程只写入队列，调用方在主线程消费事件。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from queue import Empty
from threading import Thread
from typing import TYPE_CHECKING

from ..i18n import tr
from ..memory import SessionConflictError
from ..presentation.chat_runner import AgentChatRunner

if TYPE_CHECKING:
    from ..agent import Agent
    from ..planning import TaskPlan
    from ..presentation.recovery import TurnRecovery
    from .bridge import ApprovalBridge, Pending


@dataclass(frozen=True, slots=True)
class TurnEnd:
    """只把窗口需要的终态信息交给界面，不传递整轮输出或线程中的异常链。"""

    status: str
    original: str = field(repr=False)
    recovery: TurnRecovery | None = None
    error: str | SessionConflictError | None = field(default=None, repr=False)

    @property
    def message(self) -> str:
        if isinstance(self.error, SessionConflictError) and not self.error.during_turn:
            return tr("问题未发送")
        return {
            "error": tr("本轮未完成"),
            "cancelled": tr("已停止"),
            "budget_exhausted": tr("已达调用上限"),
            "step_limit_reached": tr("已达步数上限"),
            "waiting_user": tr("等待你的回复"),
        }.get(self.status, tr("已完成"))


class TurnController:
    def __init__(self, agent: Agent, bridge: ApprovalBridge) -> None:
        self._agent = agent
        self._bridge = bridge
        self.worker: Thread | None = None
        self._submitted = ""
        self._pending_end: TurnEnd | None = None

    @property
    def stopping(self) -> bool:
        # 取消标志到下一轮才会清除，只有当前任务仍在收尾时需要保留提示。
        return self.worker is not None and self._bridge.cancel.is_set()

    def stop(self) -> None:
        self._bridge.cancel.set()

    def start(self, original: str) -> bool:
        text = original.strip()
        if self.worker is not None or not text:
            return False
        self._bridge.cancel.clear()
        runner = AgentChatRunner(self._agent, self._bridge.events, self._bridge.cancel)
        self.worker = Thread(target=runner.run, args=(text,), daemon=True)
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = None
            return False
        self._submitted = original
        return True

    def drain(
        self, *, append: Callable[[str], None], plan: Callable[[TaskPlan | None], None],
        progress: Callable[[str], None], approve: Callable[[Pending], None],
    ) -> TurnEnd | None:
        """只合并相邻文本，审批和计划等事件按入队顺序同步交付。"""
        if self.worker is None:
            return None
        if self._pending_end is not None:
            return self._finish_if_ready()
        chunks: list[str] = []
        for _ in range(256):
            try:
                kind, value = self._bridge.events.get_nowait()
            except Empty:
                break
            if kind == "text":
                chunks.append(value)
                continue
            if chunks:
                append("".join(chunks))
                chunks.clear()
            if kind == "plan_updated":
                plan(value)
            elif kind == "tool_call":
                # 日志只记请求。排队的请求可能已经结束或被拒绝。
                append(tr("\n工具请求　{0}\n", value.name))
                progress(tr("正在调用 {0}", value.name))
            elif kind == "tool_result":
                progress(tr("工具已返回，正在整理…"))
            elif kind == "approval":
                approve(value)
            else:
                if kind in ("error", "cancelled"):
                    message, recovery = value
                    self._pending_end = TurnEnd(
                        kind, self._submitted, recovery, message if kind == "error" else None,
                    )
                else:
                    self._pending_end = TurnEnd(kind, self._submitted)
                return self._finish_if_ready()
        if chunks:
            append("".join(chunks))
        return None

    def _finish_if_ready(self) -> TurnEnd | None:
        # 终态入队后线程可能仍在退出。此时保持忙碌，下一次轮询再检查，绝不阻塞界面。
        if self.worker is None or self.worker.is_alive():
            return None
        result, self._pending_end = self._pending_end, None
        self.worker = None
        self._submitted = ""
        return result
