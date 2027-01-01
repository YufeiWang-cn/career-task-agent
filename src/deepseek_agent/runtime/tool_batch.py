"""串行调度同一次模型响应中的工具，按实际执行顺序记录结果。"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..conversation import Conversation
from ..i18n import tr
from ..memory import SessionConflictError
from ..models import ToolCallRequest
from ..plan_runtime import PlanRuntime
from ..tool_execution import (
    ToolExecutionBlocked,
    ToolExecutionInterrupted,
    ToolExecutionRecord,
    ToolExecutionStart,
    ToolExecutor,
)
from .callbacks import TurnCallbacks
from .events import AgentEvent
from .interruption import interruption_message, pending_requests
from .outcome import RunStatus
from .recording import RunRecorder
from .state import TurnRuntimeState


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolBatch:
    """绑定当前轮次的执行环境。会话保存、回滚及最终状态仍由引擎决定。"""

    turn: TurnRuntimeState
    executor: ToolExecutor
    conversation: Conversation
    recorder: RunRecorder
    plans: PlanRuntime
    check_current: Callable[[], None]
    set_status: Callable[[RunStatus], None]

    def execute(
        self, requests: Sequence[ToolCallRequest], callbacks: TurnCallbacks,
    ) -> list[ToolExecutionRecord]:
        records: list[ToolExecutionRecord] = []
        paused = self.plans.single_step_finished
        for request in requests:
            # 先核对会话，避免为已经失效的请求弹出审批。
            callbacks.check_cancelled()
            self.check_current()
            callbacks.emit(AgentEvent.tool_call_started(request))
            if callbacks.on_tool_call is not None:
                callbacks.on_tool_call(request)

            interrupted: ToolExecutionInterrupted | None = None
            try:
                record = self._dispatch(request, callbacks, paused)
            except ToolExecutionInterrupted as error:
                # 工具可能已经生效。先记录真实的未知结果，再传播中断。
                record = error.record
                interrupted = error
            records.append(record)
            self._append_result(record)
            self.recorder.finish_tool(self.turn.id, record)
            callbacks.emit(AgentEvent.tool_call_completed(request, record))
            if request.name == "update_plan" and record.status.succeeded:
                plan = self.plans.current
                paused = self.plans.single_step_finished or (
                    plan is not None and plan.waiting_for_user
                )
                self.recorder.plan_updated(self.turn.id, plan)
                callbacks.emit(AgentEvent.plan_updated(plan))
            if callbacks.on_tool_result is not None:
                callbacks.on_tool_result(request, record.model_result, record.status)
            if interrupted is not None:
                raise interrupted
        return records

    def _dispatch(
        self, request: ToolCallRequest, callbacks: TurnCallbacks, paused: bool,
    ) -> ToolExecutionRecord:
        if paused:
            return self.executor.skip(request, tr("计划已到达暂停边界，本工具未执行。"))
        if reason := self.turn.tool_feedback.skip_reason(request):
            return self.executor.skip(request, reason)

        def confirmation(waiting: bool) -> None:
            self.set_status(RunStatus.WAITING_APPROVAL if waiting else RunStatus.RUNNING)
            if waiting:
                self.recorder.confirmation_requested(self.turn.id, request)

        return self.executor.execute(
            request,
            on_confirmation_state=confirmation,
            before_execution=self._before_execution,
            should_cancel=callbacks.should_cancel,
        )

    def _before_execution(self, start: ToolExecutionStart) -> None:
        # 审批和工具回调返回后再次核对，尚未启动的工具不能留下悬空日志。
        try:
            self.check_current()
        except SessionConflictError as error:
            raise ToolExecutionBlocked(error) from error
        self.recorder.start_tool(self.turn.id, start)

    def _append_result(self, record: ToolExecutionRecord) -> None:
        """日志或界面回调失败时，历史仍需反映可能已经发生的外部操作。"""
        self.turn.add_tool_record(record)
        self.conversation.add_tool_result(record.call_id, record.tool_name, record.model_result)

    def close_interrupted(
        self, checkpoint: int, status: RunStatus, *,
        conflict: bool, blocked: ToolExecutionRecord | None,
    ) -> None:
        """仅补齐协议要求的结果，不再请求审批、发送执行事件或调用工具。"""
        if conflict:
            reason = tr("会话已变化或无法读取，本工具未执行。")
        elif status is RunStatus.CANCELLED:
            reason = tr("用户停止了本轮任务，本工具未执行。")
        else:
            reason = tr("本轮因调用失败而中断，本工具未执行。")
        for request in pending_requests(self.conversation.messages[checkpoint:]):
            # 串行调度，仅未完成后缀的首项可能已经获得审批。
            self._append_result(blocked or self.executor.skip(request, reason))
            blocked = None
        self.conversation.add_assistant(
            interruption_message(status, self.turn.tool_records, conflict=conflict)
        )
