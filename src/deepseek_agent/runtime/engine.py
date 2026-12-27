"""编排模型、工具、上下文、持久化和运行恢复等 Agent 核心流程。"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable
from uuid import uuid4

from ..context import ContextWindow
from ..conversation import Message
from ..journal import RecoveryIssue, RunJournalError
from ..tool_execution import (
    ToolExecutionBlocked,
    ToolExecutionRecord,
    ToolExecutionStart,
    ToolExecutionStatus,
    ToolExecutionInterrupted,
    ToolExecutor,
)
from ..memory import (
    Project,
    Session,
    SessionConflictError,
    SessionStoreError,
)
from ..models import ReasoningDelta, TextDelta, ToolCallRequest
from ..observability import RuntimeMetrics
from ..plan_runtime import PlanRuntime
from ..planning import (
    PlanExecutionScope,
    PlanKind,
    TaskPlan,
)
from ..reliability import ModelCancelledError, ModelBudgetExceeded
from ..runtime import AgentEvent, RunStatus, TurnOutcome, TurnRuntimeState
from ..tools import ToolEffect
from ..timekeeping import CHINA_TIMEZONE_NAME
from .contracts import RunContext
from .dependencies import RuntimeDependencies
from .interruption import interruption_message, pending_requests
from .tool_history import ToolHistory


class AgentCancelledError(RuntimeError):
    """表示用户主动停止当前轮次。

    ``tool_records_preserved`` 用于通知界面本轮最终采用的回滚策略。
    ``False`` 表示本轮消息已经回滚。
    ``True`` 表示本轮已有工具记录，包括拒绝执行或结果未知的情况。
    当工具记录已经保留时，界面应以 Agent 历史为准重新渲染。
    """

    def __init__(
        self,
        message: str,
        *,
        tool_records_preserved: bool = False,
        outcome: TurnOutcome | None = None,
    ) -> None:
        super().__init__(message)
        self.tool_records_preserved = tool_records_preserved
        self.outcome = outcome


TextCallback = Callable[[str], None]
ToolCallCallback = Callable[[ToolCallRequest], None]
# 第三个参数是结构化执行状态；界面用它判断成败，不再解析结果文案前缀。
ToolResultCallback = Callable[[ToolCallRequest, str, ToolExecutionStatus], None]
AgentEventCallback = Callable[[AgentEvent], None]
CancelCheck = Callable[[], bool]


@dataclass(frozen=True, slots=True)
class TurnCallbacks:
    """集中保存一轮对话使用的流式回调和取消检查。"""

    on_text: TextCallback | None
    on_tool_call: ToolCallCallback | None
    on_tool_result: ToolResultCallback | None
    on_event: AgentEventCallback | None
    should_cancel: CancelCheck | None


@dataclass(slots=True)
class TurnProgress:
    """保存单轮执行的回滚检查点和循环进度。"""

    checkpoint: int
    plan_checkpoint: TaskPlan | None
    steps_completed: int = 0
    force_plan_continuation: bool = False
    reasoning_content: str = ""
    plan_pause_reached: bool = False


class AgentRuntime:
    """对外提供完整 Agent 能力，并维护每轮执行的一致性边界。"""

    def __init__(self, dependencies: RuntimeDependencies) -> None:
        self._logger = dependencies.logger
        self._model = dependencies.model
        self._metrics = dependencies.metrics
        self._clock = dependencies.clock
        self._profile_id = dependencies.profile_id
        self._developer_context = (
            "\n\n[用户偏好，仅在不违反现有规则和审批要求时适用]\n"
            + dependencies.developer_instructions
            if dependencies.developer_instructions else ""
        )
        self._plan_runtime = PlanRuntime()
        self._max_agent_steps = dependencies.max_steps
        self._max_finalization_steps = dependencies.max_finalization_steps
        self._conversation = dependencies.conversation
        self._run_journal = dependencies.journal
        self._recovery_issues = self._load_recovery_issues()
        self._sessions = dependencies.sessions
        self._context_manager = dependencies.context_manager
        self._confirmer = dependencies.confirmer
        self._business = dependencies.business
        self._tools = dependencies.build_tools(self._commit_plan)
        self._tool_executor = ToolExecutor(self._tools, self._confirmer)
        self._plan_runtime.restore(self._sessions.current_plan)
        self._last_turn_history_preserved = False
        self._last_turn_outcome: TurnOutcome | None = None
        self._tool_history = ToolHistory()
        self._run_status_lock = threading.Lock()
        self._conversation_lock = threading.Lock()
        self._run_status = RunStatus.IDLE
        self._turn_state = TurnRuntimeState()
        self._event_sequence = 0

    def chat(
        self,
        prompt: str,
        *,
        on_text: TextCallback | None = None,
        on_tool_call: ToolCallCallback | None = None,
        on_tool_result: ToolResultCallback | None = None,
        on_event: AgentEventCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> TurnOutcome:
        """执行一轮 Agent 对话，并通过回调发送流式事件。

        本方法只回滚 Conversation 中属于当前轮次的消息。
        已经完成的工具可能产生无法自动撤销的外部副作用。
        系统会优先保留相应工具记录，使会话历史与真实状态保持一致。
        """
        callbacks = TurnCallbacks(
            on_text,
            on_tool_call,
            on_tool_result,
            on_event,
            should_cancel,
        )
        with self._exclusive_conversation():
            # 冲突时还没有建立新轮次，不消耗模型额度，也不能覆盖上轮执行记录。
            self._sessions.check_current(self._current_plan)
            try:
                return self._chat(prompt, callbacks)
            except SessionConflictError as error:
                raise self._turn_conflict(error) from None

    def _turn_conflict(self, error: SessionConflictError) -> SessionConflictError:
        """按回滚后的实际内容决定提示重载还是另存。"""
        return SessionConflictError(
            pending=self._sessions.has_changes(self._current_plan),
            unavailable=error.unavailable,
            during_turn=True,
        )

    @contextmanager
    def _exclusive_conversation(self) -> Iterator[None]:
        """从读取检查点到中断记录写完都保持会话归属，回调重入时立即拒绝。"""
        if not self._conversation_lock.acquire(blocking=False):
            raise RuntimeError("当前 Agent 正在处理对话，请稍后再试。")
        try:
            yield
        finally:
            self._conversation_lock.release()

    def _chat(self, prompt: str, callbacks: TurnCallbacks) -> TurnOutcome:
        progress = self._start_turn(prompt)
        try:
            return self._run_turn_loop(progress, callbacks)
        except ModelBudgetExceeded as error:
            message = str(error)
            self._conversation.add_assistant(message)
            try:
                self._save_completed_turn(progress.checkpoint)
            except Exception as save_error:
                self._handle_failed_turn(save_error, progress)
                raise
            # 历史已经保存。先提交终态，以免额度通知回调异常导致实例一直处于运行中。
            outcome = self._finish_turn_outcome(
                status=RunStatus.BUDGET_EXHAUSTED, final_text=message,
                steps_completed=progress.steps_completed, checkpoint=progress.checkpoint,
                history_preserved=True, error_message=error.scope,
            )
            self._emit_text(message, callbacks)
            return outcome
        except AgentCancelledError as error:
            self._handle_cancelled_turn(error, progress)
            raise
        except KeyboardInterrupt as error:
            cancelled = AgentCancelledError("本轮对话已停止。")
            self._handle_cancelled_turn(cancelled, progress)
            raise cancelled from error
        except ToolExecutionBlocked as blocked:
            self._handle_failed_turn(blocked.reason, progress, blocked.record)
            raise blocked.reason from None
        except Exception as error:
            self._handle_failed_turn(error, progress)
            raise

    @property
    def model_budget_snapshot(self) -> dict[str, object]:
        return self._model.budget_snapshot()

    def _start_turn(self, prompt: str) -> TurnProgress:
        """建立回滚检查点，并初始化本轮运行状态。"""
        progress = TurnProgress(
            checkpoint=len(self._conversation),
            plan_checkpoint=self._current_plan,
        )
        self._begin_turn()
        self._model.begin_turn()
        turn_id = uuid4().hex
        self._turn_state.begin(turn_id)
        self._event_sequence = 0
        self._record_turn_started_safely(turn_id)
        self._last_turn_history_preserved = False
        self._last_turn_outcome = None
        self._conversation.add_user(prompt)
        if self._business is not None:
            self._business.bind_turn(
                RunContext(
                    profile_id=self._profile_id,
                    session_id=self.session_id,
                    run_id=self._run_journal.run_id,
                    turn_id=turn_id,
                    user_message=prompt,
                )
            )
        return progress

    def _run_turn_loop(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """持续执行模型和工具，直到得到明确的轮次终止状态。"""
        self._emit_event(callbacks.on_event, AgentEvent.turn_started())
        for _step in range(self._max_agent_steps):
            answer_parts, tool_requests = self._stream_model_step(
                progress,
                callbacks,
            )
            progress.steps_completed += 1

            if tool_requests and (
                self._single_step_boundary_reached() or progress.plan_pause_reached
            ):
                return self._finish_single_step_boundary(
                    answer_parts,
                    progress,
                    callbacks,
                )

            if not tool_requests:
                outcome = self._handle_text_response(
                    answer_parts,
                    progress,
                    callbacks,
                )
                if outcome is not None:
                    return outcome
                continue

            self._conversation.add_assistant_tool_calls(
                [request.as_message_dict() for request in tool_requests],
                content="".join(answer_parts) or None,
                reasoning_content=progress.reasoning_content,
            )
            self._execute_tools(
                tool_requests,
                on_tool_call=callbacks.on_tool_call,
                on_tool_result=callbacks.on_tool_result,
                on_event=callbacks.on_event,
                should_cancel=callbacks.should_cancel,
            )
            progress.force_plan_continuation = False
            progress.plan_pause_reached = (
                self._current_plan is not None and self._current_plan.waiting_for_user
            )

        return self._run_finalization_loop(progress, callbacks)

    def _run_finalization_loop(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """在常规预算耗尽后，只允许闭合计划和生成最终回答。"""
        for _step in range(self._max_finalization_steps):
            answer_parts, tool_requests = self._stream_model_step(
                progress,
                callbacks,
                finalization=True,
            )
            progress.steps_completed += 1

            if tool_requests and (
                self._single_step_boundary_reached() or progress.plan_pause_reached
            ):
                return self._finish_single_step_boundary(answer_parts, progress, callbacks)

            if any(request.name != "update_plan" for request in tool_requests):
                return self._finish_step_limit(progress, callbacks)

            if tool_requests:
                self._conversation.add_assistant_tool_calls(
                    [request.as_message_dict() for request in tool_requests],
                    content="".join(answer_parts) or None,
                    reasoning_content=progress.reasoning_content,
                )
                self._execute_tools(
                    tool_requests,
                    on_tool_call=callbacks.on_tool_call,
                    on_tool_result=callbacks.on_tool_result,
                    on_event=callbacks.on_event,
                    should_cancel=callbacks.should_cancel,
                )
                progress.force_plan_continuation = False
                progress.plan_pause_reached = (
                    self._current_plan is not None and self._current_plan.waiting_for_user
                )
                continue

            outcome = self._handle_text_response(
                answer_parts,
                progress,
                callbacks,
            )
            if outcome is not None:
                return outcome

        return self._finish_step_limit(progress, callbacks)

    def _stream_model_step(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
        *,
        finalization: bool = False,
    ) -> tuple[list[str], list[ToolCallRequest]]:
        """收集一次模型响应，并立即转发文本增量事件。"""
        self._raise_if_cancelled(callbacks.should_cancel)
        answer_parts: list[str] = []
        reasoning_parts: list[str] = []
        progress.reasoning_content = ""
        tool_requests: list[ToolCallRequest] = []
        model_messages = self._prepare_model_messages(
            force_plan_continuation=progress.force_plan_continuation,
            finalization=finalization,
        )
        tool_schemas = self._tools.schemas
        if finalization:
            tool_schemas = [
                schema
                for schema in tool_schemas
                if schema.get("function", {}).get("name") == "update_plan"
            ]
        # 轮次开始事件、工具回调或用户拒绝审批后，磁盘版本都可能已经变化。
        self._sessions.check_current(self._current_plan)
        # 重试层在读取、转发分片及退避等待期间检查停止信号。
        try:
            for event in self._model.stream(
                model_messages,
                tool_schemas,
                should_cancel=callbacks.should_cancel,
                before_retry=lambda: self._sessions.check_current(self._current_plan),
            ):
                if isinstance(event, TextDelta):
                    self._emit_text(event.content, callbacks)
                    answer_parts.append(event.content)
                elif isinstance(event, ReasoningDelta):
                    reasoning_parts.append(event.content)
                elif isinstance(event, ToolCallRequest):
                    tool_requests.append(event)
        except ModelCancelledError as error:
            raise AgentCancelledError("本轮对话已停止。") from error
        progress.reasoning_content = "".join(reasoning_parts)
        return answer_parts, tool_requests

    def _record_answer(
        self,
        answer_parts: list[str],
        progress: TurnProgress,
        callbacks: TurnCallbacks,
        fallback: str,
    ) -> str:
        """普通回答和单步收尾都在文本回调结束后、写入历史前检查停止。"""
        answer = "".join(answer_parts)
        if not answer:
            answer = fallback
            self._emit_text(answer, callbacks)
        self._raise_if_cancelled(callbacks.should_cancel)
        self._conversation.add_assistant(answer, reasoning_content=progress.reasoning_content)
        return answer

    def _handle_text_response(
        self,
        answer_parts: list[str],
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome | None:
        """处理没有工具请求的模型响应，并判断计划是否需要继续。"""
        answer = self._record_answer(answer_parts, progress, callbacks, "（模型未返回内容）")

        if self._has_active_execution_plan():
            current_plan = self._current_plan
            assert current_plan is not None
            if current_plan.waiting_for_user:
                return self._complete_turn(
                    RunStatus.WAITING_USER,
                    answer,
                    progress,
                )
            if self._single_step_boundary_reached():
                return self._complete_turn(
                    RunStatus.COMPLETED,
                    answer,
                    progress,
                )
            # 执行计划未结束时，下一次请求会收到仅存在于运行时的继续提示。
            progress.force_plan_continuation = True
            return None
        return self._complete_turn(RunStatus.COMPLETED, answer, progress)

    def _finish_single_step_boundary(
        self,
        answer_parts: list[str],
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """在单步目标结束后丢弃额外工具请求，并闭合当前轮次。"""
        current_plan = self._current_plan
        assert current_plan is not None
        waiting_for_user = current_plan.waiting_for_user
        fallback = (
            "当前步骤正在等待用户输入。" if waiting_for_user else "当前目标步骤已经结束。"
        )
        answer = self._record_answer(answer_parts, progress, callbacks, fallback)
        status = RunStatus.WAITING_USER if waiting_for_user else RunStatus.COMPLETED
        return self._complete_turn(status, answer, progress)

    def _finish_step_limit(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """记录最大执行步数，并以未完成状态结束当前轮次。"""
        self._raise_if_cancelled(callbacks.should_cancel)
        message = (
            f"Agent 已达到最大执行步数：常规步骤 {self._max_agent_steps} 和收尾步骤 "
            f"{self._max_finalization_steps} 的上限，任务已停止。"
        )
        self._conversation.add_assistant(message)
        self._save_completed_turn(progress.checkpoint)
        self._emit_text(message, callbacks)
        return self._finish_turn_outcome(
            status=RunStatus.STEP_LIMIT_REACHED,
            final_text=message,
            steps_completed=progress.steps_completed,
            checkpoint=progress.checkpoint,
            history_preserved=True,
        )

    def _complete_turn(
        self,
        status: RunStatus,
        final_text: str,
        progress: TurnProgress,
    ) -> TurnOutcome:
        self._save_completed_turn(progress.checkpoint)
        return self._finish_turn_outcome(
            status=status,
            final_text=final_text,
            steps_completed=progress.steps_completed,
            checkpoint=progress.checkpoint,
            history_preserved=True,
        )

    def _handle_cancelled_turn(
        self,
        error: AgentCancelledError,
        progress: TurnProgress,
    ) -> None:
        outcome, records_preserved = self._resolve_interrupted_turn(
            status=RunStatus.CANCELLED,
            progress=progress,
            error=error,
        )
        error.tool_records_preserved = records_preserved
        error.outcome = outcome
        if records_preserved:
            self._persist_interrupted_records(outcome, progress)

    def _handle_failed_turn(
        self,
        error: Exception,
        progress: TurnProgress,
        blocked: ToolExecutionRecord | None = None,
    ) -> None:
        outcome, records_preserved = self._resolve_interrupted_turn(
            status=RunStatus.FAILED,
            progress=progress,
            error=error,
            blocked=blocked,
        )
        # 冲突时保留本地记录，不能再次尝试写回原会话。
        if records_preserved and not isinstance(error, SessionConflictError):
            self._persist_interrupted_records(outcome, progress)

    def _resolve_interrupted_turn(
        self,
        *,
        status: RunStatus,
        progress: TurnProgress,
        error: Exception,
        blocked: ToolExecutionRecord | None = None,
    ) -> tuple[TurnOutcome, bool]:
        """按补齐前的记录计数，未进入调度的请求不计入已处理次数。"""
        completed_tool_calls = self._count_tool_results(progress.checkpoint)
        records_preserved = completed_tool_calls > 0
        self._last_turn_history_preserved = records_preserved
        if records_preserved:
            self._close_interrupted_batch(
                progress.checkpoint, status, conflict=isinstance(error, SessionConflictError),
                blocked=blocked,
            )
        else:
            # 没有工具完成时，本轮不存在已知外部副作用，可以安全截断历史。
            self._conversation.truncate(progress.checkpoint)
            self._current_plan = progress.plan_checkpoint
        if isinstance(error, SessionConflictError):
            error = self._turn_conflict(error)
        outcome = self._finish_turn_outcome(
            status=status,
            final_text=self._latest_assistant_text(progress.checkpoint),
            steps_completed=progress.steps_completed,
            checkpoint=progress.checkpoint,
            history_preserved=records_preserved,
            error_message=str(error),
            tool_calls_completed=completed_tool_calls,
        )
        return outcome, records_preserved

    def _persist_interrupted_records(
        self,
        outcome: TurnOutcome,
        progress: TurnProgress,
    ) -> None:
        """严格保存可能对应外部副作用的工具记录。"""
        try:
            self._save_session()
            self._turn_state.side_effects_saved = True
            self._record_turn_finished_safely(outcome)
        except Exception as save_error:
            self._finish_turn_outcome(
                status=RunStatus.FAILED,
                final_text=self._latest_assistant_text(progress.checkpoint),
                steps_completed=progress.steps_completed,
                checkpoint=progress.checkpoint,
                history_preserved=True,
                error_message=str(save_error),
                tool_calls_completed=outcome.tool_calls_completed,
            )
            raise

    def _emit_text(self, content: str, callbacks: TurnCallbacks) -> None:
        """同时发送统一事件和兼容的纯文本回调。"""
        self._emit_event(callbacks.on_event, AgentEvent.text_delta(content))
        if callbacks.on_text is not None:
            callbacks.on_text(content)

    def _execute_tools(
        self,
        requests: list[ToolCallRequest],
        *,
        on_tool_call: ToolCallCallback | None = None,
        on_tool_result: ToolResultCallback | None = None,
        on_event: AgentEventCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> list[ToolExecutionRecord]:
        if self._turn_state.id is None:
            # 私有方法的测试或扩展调用可能绕过 chat()，此时仍需建立可追踪的临时轮次。
            self._tools.begin_turn()
            turn_id = uuid4().hex
            self._turn_state.begin(turn_id)
            self._record_turn_started_safely(turn_id)
        records: list[ToolExecutionRecord] = []
        pause_reached = self._single_step_boundary_reached()
        for request in requests:
            # 工具开始前需要检查停止信号。
            # 工具一旦开始执行就应完整结束，避免强行中断写入造成半写状态。
            # 工具执行结束后的记录由统一的回滚策略处理。
            self._raise_if_cancelled(should_cancel)
            # 不为已失效的请求弹出下一次审批。
            self._sessions.check_current(self._current_plan)
            self._emit_event(
                on_event,
                AgentEvent.tool_call_started(request),
            )
            if on_tool_call is not None:
                on_tool_call(request)
            interrupted: ToolExecutionInterrupted | None = None
            if pause_reached:
                record = self._tool_executor.skip(request, "计划已到达暂停边界，本工具未执行。")
            elif reason := self._turn_state.tool_feedback.skip_reason(request):
                record = self._tool_executor.skip(request, reason)
            else:
                try:
                    record = self._tool_executor.execute(
                        request,
                        on_confirmation_state=self._confirmation_callback(request),
                        before_execution=self._record_tool_started,
                        should_cancel=should_cancel,
                    )
                except ToolExecutionInterrupted as error:
                    # 工具可能已经生效：先记录真实的未知结果，再传播中断。
                    record = error.record
                    interrupted = error
            records.append(record)
            self._turn_state.add_tool_record(record)

            # 工具可能已经改变文件等外部状态，因此必须先把真实结果写入历史。
            self._conversation.add_tool_result(
                tool_call_id=record.call_id,
                name=record.tool_name,
                content=record.model_result,
            )
            self._record_tool_finished(record)
            self._emit_event(
                on_event,
                AgentEvent.tool_call_completed(request, record),
            )
            if request.name == "update_plan" and record.status.succeeded:
                pause_reached = self._single_step_boundary_reached() or (
                    self._current_plan is not None and self._current_plan.waiting_for_user
                )
                # 计划事件必须在工具结果入历史后发送，确保回调失败时仍可恢复。
                self._record_plan_updated_safely()
                self._emit_event(
                    on_event,
                    AgentEvent.plan_updated(self._current_plan),
                )
            # 界面回调发生异常时，已写入的工具结果仍可避免误回滚。
            if on_tool_result is not None:
                on_tool_result(request, record.model_result, record.status)
            if interrupted is not None:
                raise interrupted
        return records

    def _confirmation_callback(
        self,
        request: ToolCallRequest,
    ) -> Callable[[bool], None]:
        """为当前工具请求创建带静态类型的确认状态回调。"""

        def handle(waiting: bool) -> None:
            self._handle_confirmation_state_for_request(request, waiting)

        return handle

    def _handle_confirmation_state(self, waiting: bool) -> None:
        """根据工具确认阶段更新 Agent 的实时运行状态。"""
        self._set_run_status(RunStatus.WAITING_APPROVAL if waiting else RunStatus.RUNNING)

    def _handle_confirmation_state_for_request(
        self,
        request: ToolCallRequest,
        waiting: bool,
    ) -> None:
        """更新确认状态，并尽力记录工具已进入等待确认阶段。"""
        self._handle_confirmation_state(waiting)
        turn_id = self._turn_state.id
        if not waiting or turn_id is None:
            return
        try:
            self._run_journal.record_confirmation_requested(
                turn_id,
                request,
            )
        except RunJournalError as error:
            self._logger.warning("无法记录工具确认请求：%s", error)

    def _record_tool_started(self, start: ToolExecutionStart) -> None:
        """在工具执行前记录开始事件，并保护可能产生副作用的操作。"""
        # 在审批及工具请求回调返回后重新核对。尚未启动的工具不能留下悬空日志。
        try:
            self._sessions.check_current(self._current_plan)
        except SessionConflictError as error:
            raise ToolExecutionBlocked(error) from error
        turn_id = self._turn_state.id
        if turn_id is None:
            raise RunJournalError("当前工具调用缺少轮次标识。")
        try:
            self._run_journal.record_tool_started(
                turn_id,
                start,
            )
        except RunJournalError:
            # 只读工具不会改变外部状态，因此日志失败时仍可安全执行。
            if start.effect is ToolEffect.READ_ONLY:
                self._logger.warning("只读工具开始事件未能写入运行日志。")
                return
            # 写入类工具必须先留下开始记录，否则崩溃后无法判断它是否已经执行。
            raise

    def _record_tool_finished(self, record: ToolExecutionRecord) -> None:
        """记录工具结束事件，并对可能存在副作用的结果执行严格检查。"""
        turn_id = self._turn_state.id
        if turn_id is None:
            raise RunJournalError("当前工具结果缺少轮次标识。")
        try:
            self._run_journal.record_tool_finished(
                turn_id,
                record,
            )
        except RunJournalError:
            # 已成功或结果未知的副作用工具调用必须写入可靠的结束记录。
            if record.may_have_side_effect:
                raise
            self._logger.warning("工具结束事件未能写入运行日志。")

    def _record_plan_updated_safely(self) -> None:
        """尽力记录不含步骤正文的计划状态变化。"""
        turn_id = self._turn_state.id
        if turn_id is None or self._current_plan is None:
            return
        try:
            self._run_journal.record_plan_updated(
                turn_id,
                self._current_plan,
            )
        except RunJournalError as error:
            self._logger.warning("无法记录计划更新事件：%s", error)

    def _emit_event(
        self,
        callback: AgentEventCallback | None,
        event: AgentEvent,
    ) -> None:
        """在调用方订阅统一事件流时发送一个运行事件。"""
        self._event_sequence += 1
        if callback is not None:
            callback(
                replace(
                    event,
                    run_id=self._run_journal.run_id,
                    turn_id=self._turn_state.id,
                    sequence=self._event_sequence,
                )
            )

    def _finish_turn_outcome(
        self,
        *,
        status: RunStatus,
        final_text: str | None,
        steps_completed: int,
        checkpoint: int,
        history_preserved: bool,
        error_message: str | None = None,
        tool_calls_completed: int | None = None,
    ) -> TurnOutcome:
        """创建并保存最近一轮的结构化执行结果。"""
        outcome = TurnOutcome(
            status=status,
            final_text=final_text,
            steps_completed=steps_completed,
            tool_calls_completed=(
                self._count_tool_results(checkpoint)
                if tool_calls_completed is None
                else tool_calls_completed
            ),
            history_preserved=history_preserved,
            error_message=error_message,
            tool_records=tuple(self._turn_state.tool_records),
            session_id=self.session_id,
        )
        self._last_turn_outcome = outcome
        self._tool_history.remember(self.session_id, self._conversation.messages, checkpoint, outcome)
        self._set_run_status(status)
        if not self._turn_state.has_side_effects or self._turn_state.side_effects_saved:
            self._record_turn_finished_safely(outcome)
        return outcome

    def _record_turn_started_safely(self, turn_id: str) -> None:
        """尽力记录轮次开始事件，且不因审计失败阻止纯文本对话。"""
        try:
            self._run_journal.record_turn_started(turn_id, self.session_id)
        except RunJournalError as error:
            self._logger.warning("无法记录轮次开始事件：%s", error)

    def _record_turn_finished_safely(self, outcome: TurnOutcome) -> None:
        """尽力记录轮次终止事件，且不覆盖原本的业务结果。"""
        turn_id = self._turn_state.id
        if turn_id is None or self._turn_state.finish_recorded:
            return
        try:
            self._run_journal.record_turn_finished(
                turn_id,
                status=outcome.status.value,
                steps_completed=outcome.steps_completed,
                tool_calls_completed=outcome.tool_calls_completed,
                history_preserved=outcome.history_preserved,
                error_present=outcome.error_message is not None,
            )
            # 同一轮可能经过“生成结果、保存记录、保存失败处理”等多个收尾路径。
            # 只有首次成功写入才关闭日志边界，避免重复的 turn_finished 事件。
            self._turn_state.finish_recorded = True
        except RunJournalError as error:
            self._logger.warning("无法记录轮次结束事件：%s", error)

    def _load_recovery_issues(self) -> tuple[RecoveryIssue, ...]:
        """读取上次运行留下的悬空工具调用，并在失败时允许程序启动。"""
        try:
            return self._run_journal.find_recovery_issues()
        except RunJournalError as error:
            self._logger.warning("无法扫描待恢复的工具调用：%s", error)
            return ()

    def _begin_turn(self) -> None:
        """会话锁已阻止并发调用，扩展工具初始化时仍可读取运行状态。"""
        if self.run_status.active:
            raise RuntimeError("当前 Agent 已经有一轮任务正在执行。")
        self._tools.begin_turn()
        self._set_run_status(RunStatus.RUNNING)
        self._plan_runtime.begin_turn()

    def _commit_plan(
        self,
        plan: TaskPlan,
        replace_current: bool = False,
    ) -> TaskPlan:
        """把模型提交的计划交给独立计划运行时处理。"""
        return self._plan_runtime.commit(plan, replace_current)

    # 这些兼容属性保留既有内部扩展和测试入口，状态仍由 PlanRuntime 统一维护。
    @property
    def _current_plan(self) -> TaskPlan | None:
        return self._plan_runtime.current

    @_current_plan.setter
    def _current_plan(self, plan: TaskPlan | None) -> None:
        self._plan_runtime.restore(plan)

    @property
    def _current_turn_step_target(self) -> str | None:
        return self._plan_runtime.target

    @_current_turn_step_target.setter
    def _current_turn_step_target(self, target: str | None) -> None:
        self._plan_runtime.target = target

    @property
    def _current_turn_step_boundary_reached(self) -> bool:
        return self._plan_runtime.boundary_reached

    @_current_turn_step_boundary_reached.setter
    def _current_turn_step_boundary_reached(self, reached: bool) -> None:
        self._plan_runtime.boundary_reached = reached

    @property
    def _current_turn_plan_scope(self) -> PlanExecutionScope | None:
        return self._plan_runtime.scope

    @_current_turn_plan_scope.setter
    def _current_turn_plan_scope(
        self,
        scope: PlanExecutionScope | None,
    ) -> None:
        self._plan_runtime.scope = scope

    def _prepare_model_messages(
        self,
        *,
        force_plan_continuation: bool,
        finalization: bool = False,
    ) -> list[Message]:
        """保留真实用户轮次；运行时控制消息参与预算但不创建新轮次。"""
        messages = self._plan_runtime.attach_to_messages(
            self._conversation.messages,
            force_continuation=force_plan_continuation,
            finalization=finalization,
        )
        if messages and messages[0].get("role") == "system":
            first = dict(messages[0])
            first["content"] = (
                str(first.get("content", ""))
                + self._developer_context
                + self._runtime_date_context(self._clock())
                + (self._business.runtime_context() if self._business is not None else "")
                + ("" if finalization else self._turn_state.tool_feedback.runtime_context())
            )
            messages[0] = first
        history_length = len(self._conversation.messages)
        return list(
            self._context_manager.prepare(
                messages[:history_length],
                trailing_messages=messages[history_length:],
            ).messages
        )

    @staticmethod
    def _runtime_date_context(current: datetime) -> str:
        """生成不写入会话历史、每次模型调用都会刷新的日期约束。"""
        return (
            "\n\n[运行时日期]\n"
            f"当前北京时间日期为 {current:%Y-%m-%d}"
            f"（{CHINA_TIMEZONE_NAME}，年份 {current:%Y}）。"
            "今天、本月、近期、最新等相对时间必须以此日期为准。"
            "不得依据模型训练时间自行补充其他年份；用户未明确指定年份时，"
            "最新类联网搜索不要在关键词中添加年份，应使用 time_range。"
        )

    def _has_active_execution_plan(self) -> bool:
        """返回当前是否存在尚未结束的执行计划。"""
        plan = self._current_plan
        return plan is not None and plan.kind is PlanKind.EXECUTION and not plan.terminal

    def _single_step_boundary_reached(self) -> bool:
        """返回当前计划是否已到达本轮单步边界。"""
        plan = self._current_plan
        uses_single_step = plan is not None and plan.scope is PlanExecutionScope.SINGLE_STEP
        return uses_single_step and self._plan_runtime.boundary_reached

    def _set_run_status(self, status: RunStatus) -> None:
        """在线程锁保护下更新当前轮次的运行状态。"""
        with self._run_status_lock:
            self._run_status = status

    def _count_tool_results(self, checkpoint: int) -> int:
        """统计当前轮次中已有结果记录的工具调用数量。"""
        return sum(
            1
            for message in self._conversation.messages[checkpoint:]
            if message.get("role") == "tool"
        )

    def _latest_assistant_text(self, checkpoint: int) -> str | None:
        """返回当前轮次最后一条非空助手文本。"""
        for message in reversed(self._conversation.messages[checkpoint:]):
            if message.get("role") != "assistant":
                continue
            content = message.get("content")
            if content:
                return str(content)
        return None

    @staticmethod
    def _raise_if_cancelled(should_cancel: CancelCheck | None) -> None:
        if should_cancel is not None and should_cancel():
            raise AgentCancelledError("本轮对话已停止。")

    def _close_interrupted_batch(
        self, checkpoint: int, status: RunStatus, *,
        conflict: bool, blocked: ToolExecutionRecord | None,
    ) -> None:
        """补齐模型协议要求的结果，不再请求审批、发送执行事件或调用工具。"""
        if conflict:
            reason = "会话已变化或无法读取，本工具未执行。"
        elif status is RunStatus.CANCELLED:
            reason = "用户停止了本轮任务，本工具未执行。"
        else:
            reason = "本轮因调用失败而中断，本工具未执行。"
        for request in pending_requests(self._conversation.messages[checkpoint:]):
            # 串行调度，仅未完成后缀的首项可能已经获得审批。
            record = blocked or self._tool_executor.skip(request, reason)
            blocked = None
            self._turn_state.add_tool_record(record)
            self._conversation.add_tool_result(record.call_id, record.tool_name, record.model_result)
        self._conversation.add_assistant(
            interruption_message(status, self._turn_state.tool_records, conflict=conflict)
        )

    def _save_completed_turn(self, checkpoint: int) -> None:
        """根据当前轮次是否包含工具结果选择严格或尽力保存。"""
        turn_messages = self._conversation.messages[checkpoint:]
        has_tool_results = any(message.get("role") == "tool" for message in turn_messages)
        if has_tool_results:
            # 工具结果可能对应已经生效的外部副作用，因此保存失败必须向上抛出。
            self._save_session()
            self._turn_state.side_effects_saved = True
            return
        # 纯文本回复没有外部副作用，因此采用尽力保存策略，避免保存失败阻断对话。
        self._save_session_best_effort()

    @property
    def last_turn_history_preserved(self) -> bool:
        return self._last_turn_history_preserved

    @property
    def last_turn_outcome(self) -> TurnOutcome | None:
        """返回本实例最近一轮结果，切换会话后须核对结果所属的 session_id。"""
        return self._last_turn_outcome

    @property
    def run_status(self) -> RunStatus:
        """返回 Agent 当前轮次的实时运行状态。"""
        with self._run_status_lock:
            return self._run_status

    @property
    def recovery_issues(self) -> tuple[RecoveryIssue, ...]:
        """返回启动时发现的结果未知工具调用。"""
        return self._recovery_issues

    @property
    def model_name(self) -> str:
        return self._model.model_name

    @property
    def available_models(self) -> tuple[str, ...]:
        return self._model.available_models

    @property
    def tool_names(self) -> tuple[str, ...]:
        """返回当前已注册工具的名称。"""
        return self._tools.names

    @property
    def tool_schemas(self) -> tuple[dict[str, Any], ...]:
        """只读检查用的工具定义副本，不改变本轮已加载的工具集。"""
        return tuple(self._tools.get(name).schema for name in self.tool_names)

    @property
    def runtime_metrics(self) -> RuntimeMetrics:
        """返回当前进程累计的模型调用指标。"""
        return self._metrics

    @property
    def max_context_tokens(self) -> int:
        """返回发送给模型的消息 Token 预算。"""
        return self._context_manager.max_tokens

    @property
    def max_agent_steps(self) -> int:
        """返回单轮允许的最大模型执行步数。"""
        return self._max_agent_steps

    @property
    def current_plan(self) -> TaskPlan | None:
        """返回当前会话最近一次公开任务计划快照。"""
        return self._current_plan

    def context_window(self) -> ContextWindow:
        """返回根据当前完整历史计算得到的上下文窗口。"""
        return self._context_manager.prepare(self._conversation.messages)

    def select_model(self, model_name: str) -> None:
        self._model.select_model(model_name)

    @property
    def session_id(self) -> str:
        return self._sessions.current_id

    @property
    def session_title(self) -> str:
        return self._sessions.current_title

    @property
    def has_unsaved_changes(self) -> bool:
        """空闲时检查当前对话或计划是否尚未写入，不访问磁盘。"""
        with self._exclusive_conversation():
            return self._sessions.has_changes(self._current_plan)

    def history(self) -> list[Message]:
        """返回不含系统消息的独立副本，调用方可修改其中的嵌套工具参数。"""
        return deepcopy(self._conversation.visible_history())

    def history_page(self, limit: int, before: int | None = None) -> tuple[int, list[Message]]:
        """先按可见历史切页，只复制本页中的消息及嵌套结构。"""
        start, messages = self._conversation.history_page(limit, before)
        return start, deepcopy(messages)

    def history_page_with_statuses(
        self, limit: int, before: int | None = None
    ) -> tuple[int, list[Message], dict[int, str]]:
        """空闲时读取同一会话的一页历史及工具状态。状态以消息绝对位置为键。"""
        with self._exclusive_conversation():
            start, messages = self.history_page(limit, before)
            return start, messages, self._tool_history.page(self.session_id, start, messages)

    def list_sessions(self, *, include_messages: bool = True) -> list[Session]:
        """返回独立的会话副本。只展示列表时可省略消息，此时每项的 messages 为空。"""
        return self._sessions.list_sessions(include_messages=include_messages)

    def list_projects(self) -> list[Project]:
        return self._sessions.list_projects()

    def create_project(self, name: str) -> Project:
        return self._sessions.create_project(name)

    def rename_project(self, project_id: str, name: str) -> Project:
        return self._sessions.rename_project(project_id, name)

    def delete_project(self, project_id: str) -> Project:
        # 删除项目也会保存当前会话并更新项目归属。
        with self._exclusive_conversation():
            return self._sessions.delete_project(project_id, self._current_plan)

    def start_new_session(self, project_id: str | None = None) -> Session:
        with self._exclusive_conversation():
            session = self._sessions.start_new_session(self._current_plan, project_id)
            self._plan_runtime.restore(session.plan)
            return session

    def clear_conversation(self) -> None:
        with self._exclusive_conversation():
            session = self._sessions.clear_conversation(self._current_plan)
            self._plan_runtime.restore(session.plan)
            self._discard_session_outcome(session.id)

    def load_session(self, session_id: str) -> Session:
        with self._exclusive_conversation():
            session = self._sessions.load_session(session_id, self._current_plan)
            self._tool_history.reconcile(session.id, self._conversation.messages)
            self._plan_runtime.restore(session.plan)
            return session

    def delete_session(
        self,
        session_id: str,
        replacement_project_id: str | None = None,
        *,
        expected_session: Session | None = None,
    ) -> str:
        """删除非当前会话时可传入列表展示时的快照，以拒绝过期选择。"""
        with self._exclusive_conversation():
            current_session_id = self.session_id
            deleted_id = self._sessions.delete_session(
                session_id, replacement_project_id, current_plan=self._current_plan,
                expected_session=expected_session,
            )
            if deleted_id == current_session_id:
                self._plan_runtime.restore(self._sessions.current_plan)
            self._discard_session_outcome(deleted_id)
            return deleted_id

    def _discard_session_outcome(self, session_id: str) -> None:
        """仅在所属会话成功清空或删除后释放轮次记录，不重置运行累计和批次额度。"""
        self._tool_history.discard(session_id)
        if self._last_turn_outcome is None or self._last_turn_outcome.session_id != session_id:
            return
        self._last_turn_outcome = None
        self._last_turn_history_preserved = False
        self._turn_state = TurnRuntimeState()
        self._model.begin_turn()
        self._set_run_status(RunStatus.IDLE)

    def rename_session(self, session_id: str, title: str) -> Session:
        with self._exclusive_conversation():
            return self._sessions.rename_session(session_id, title, self._current_plan)

    def move_session(
        self,
        session_id: str,
        project_id: str | None,
    ) -> Session:
        with self._exclusive_conversation():
            return self._sessions.move_session(session_id, project_id, self._current_plan)

    def save_session_copy(self) -> Session:
        """另存并切换到新的未分类会话。原会话及其运行记录保持原样。"""
        with self._exclusive_conversation():
            return self._sessions.save_copy(self._current_plan)

    def save_session(self) -> bool:
        """保存本地对话和计划的修改。没有待保存内容时返回 False，写入失败时抛出异常。"""
        with self._exclusive_conversation():
            return self._save_session()

    def _save_session(self) -> bool:
        return self._sessions.save_current(self._current_plan)

    def _save_session_best_effort(self) -> bool:
        """尽力保存纯文本会话，并通过日志报告非关键保存失败。"""
        try:
            self._save_session()
        except SessionConflictError:
            # 磁盘已变更时不能向用户报告本轮正常完成。
            raise
        except (OSError, SessionStoreError):
            self._logger.warning("会话保存失败，本地修改尚未写入。")
            return False
        return True
