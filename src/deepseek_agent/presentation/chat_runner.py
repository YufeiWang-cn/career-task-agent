"""在后台线程运行 Agent，为两种桌面界面提供一致的队列事件。"""

import queue
import threading
from typing import Any

from ..i18n import tr
from ..agent import Agent, AgentCancelledError
from ..memory import SessionConflictError, SessionStoreError
from ..runtime import AgentEvent, AgentEventType, RunStatus
from .recovery import decide_recovery


class AgentChatRunner:
    """隔离 Agent 调用、取消检查和终止状态映射。"""

    def __init__(
        self,
        agent: Agent,
        event_queue: queue.Queue[tuple[str, Any]],
        cancel: threading.Event,
        *,
        include_recovery: bool = False,
    ) -> None:
        self._agent = agent
        self._event_queue = event_queue
        self._cancel = cancel
        self._include_recovery = include_recovery

    def run(self, prompt: str) -> None:
        """执行一轮对话，并保证 GUI 总能收到明确的终止事件。"""
        session_id = getattr(self._agent, "session_id", None)
        previous = getattr(self._agent, "last_turn_outcome", None)
        try:
            outcome = self._agent.chat(
                prompt,
                on_event=self._queue_runtime_event,
                should_cancel=self._cancel.is_set,
            )
        except Exception as error:
            current = getattr(self._agent, "last_turn_outcome", None)
            preserved = getattr(self._agent, "last_turn_history_preserved", False)
            if isinstance(error, AgentCancelledError):
                current = error.outcome or current
                preserved = preserved or error.tool_records_preserved
            recovery = decide_recovery(
                session_id, previous, current, error, preserved=preserved,
            )
            # 旧调用方仍接收布尔值，两个桌面界面使用同一份完整恢复决定。
            detail = recovery if self._include_recovery else recovery.history_preserved
            if isinstance(error, AgentCancelledError):
                self._put("cancelled", (str(error), detail))
                return
            message: str | SessionConflictError
            if isinstance(error, SessionConflictError):
                # 不把工作线程的异常链带到界面。
                message = SessionConflictError(
                    pending=error.pending, unavailable=error.unavailable,
                    during_turn=error.during_turn,
                )
            elif (preserved or recovery.history_preserved) and isinstance(
                error, (OSError, SessionStoreError)
            ):
                # 保存工具记录时的系统异常可能包含本地路径。只在界面层替换提示。
                message = tr("读写失败。请先核对工具记录和会话保存状态，避免重复执行。")
            else:
                message = str(error)
            self._put("error", (message, detail))
        else:
            if outcome.status is RunStatus.BUDGET_EXHAUSTED:
                self._put("budget_exhausted", outcome)
            elif outcome.status is RunStatus.STEP_LIMIT_REACHED:
                self._put("step_limit_reached", outcome)
            elif outcome.status is RunStatus.WAITING_USER:
                self._put("waiting_user", outcome)
            else:
                self._put("done", outcome)

    def _queue_runtime_event(self, event: AgentEvent) -> None:
        """转发需要在 GUI 中即时呈现的结构化运行事件。"""
        if event.type is AgentEventType.TEXT_DELTA:
            self._put("text", event.content or "")
        elif event.type is AgentEventType.TOOL_CALL and event.tool_call is not None:
            self._put("tool_call", event.tool_call)
        elif event.type is AgentEventType.TOOL_RESULT and event.tool_call is not None:
            assert event.tool_record is not None
            self._put("tool_result", (event.tool_call, event.tool_result,
                                      event.tool_record.status.value))
        elif event.type is AgentEventType.PLAN_UPDATED:
            self._put("plan_updated", event.plan)

    def _put(self, event_name: str, payload: Any) -> None:
        """使用统一入口写入线程安全事件队列。"""
        self._event_queue.put((event_name, payload))


__all__ = ["AgentChatRunner"]
