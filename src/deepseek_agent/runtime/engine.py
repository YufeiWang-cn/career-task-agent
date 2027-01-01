"""编排模型、工具、上下文、持久化和运行恢复等 Agent 核心流程。"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from ..context import ContextWindow
from ..conversation import Message
from ..i18n import tr
from ..journal import RecoveryIssue
from ..memory import (
    Project,
    Session,
    SessionConflictError,
    SessionStoreError,
)
from ..models import ToolCallRequest
from ..observability import RuntimeMetrics
from ..plan_runtime import PlanRuntime
from ..planning import TaskPlan
from ..reliability import ModelBudgetExceeded
from ..tool_execution import ToolExecutionBlocked, ToolExecutionRecord, ToolExecutor
from . import AgentCancelledError, AgentEvent, RunStatus, TurnOutcome, TurnRuntimeState
from .callbacks import (
    AgentEventCallback,
    CancelCheck,
    TextCallback,
    ToolCallCallback,
    ToolResultCallback,
    TurnCallbacks,
)
from .contracts import RunContext
from .dependencies import RuntimeDependencies
from .model_step import ModelResponse, ModelStep
from .recording import RunRecorder
from .tool_batch import ToolBatch
from .tool_history import ToolHistory


@dataclass(slots=True)
class TurnProgress:
    """保存单轮执行的回滚检查点和循环进度。"""

    checkpoint: int
    plan_checkpoint: TaskPlan | None
    steps_completed: int = 0
    force_plan_continuation: bool = False
    plan_pause_reached: bool = False


class AgentRuntime:
    """对外提供完整 Agent 能力，并维护每轮执行的一致性边界。"""

    def __init__(self, dependencies: RuntimeDependencies) -> None:
        self._logger = dependencies.logger
        self._model = dependencies.model
        self._metrics = dependencies.metrics
        self._profile_id = dependencies.profile_id
        self._plan_runtime = PlanRuntime()
        self._max_agent_steps = dependencies.max_steps
        self._max_finalization_steps = dependencies.max_finalization_steps
        self._conversation = dependencies.conversation
        self._recorder = RunRecorder(dependencies.journal, dependencies.logger)
        self._recovery_issues = self._recorder.recovery_issues()
        self._sessions = dependencies.sessions
        self._context_manager = dependencies.context_manager
        self._business = dependencies.business
        self._tools = dependencies.build_tools(self._commit_plan)
        self._tool_executor = ToolExecutor(self._tools, dependencies.confirmer)
        self._model_step = ModelStep(
            model=self._model, tools=self._tools, plans=self._plan_runtime,
            context=self._context_manager, clock=dependencies.clock, business=self._business,
            developer_instructions=dependencies.developer_instructions,
        )
        self._plan_runtime.restore(self._sessions.current_plan)
        self._last_turn_history_preserved = False
        self._last_turn_outcome: TurnOutcome | None = None
        self._tool_history = ToolHistory()
        self._run_status_lock = threading.Lock()
        self._conversation_lock = threading.Lock()
        self._run_status = RunStatus.IDLE
        self._turn_state = TurnRuntimeState()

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
        with self._exclusive_conversation():
            # 冲突时还没有建立新轮次，不消耗模型额度，也不能覆盖上轮执行记录。
            self._check_current()
            callbacks = TurnCallbacks(
                run_id=self._recorder.run_id, turn=self._turn_state,
                on_text=on_text, on_tool_call=on_tool_call, on_tool_result=on_tool_result,
                on_event=on_event, should_cancel=should_cancel,
            )
            try:
                return self._chat(prompt, callbacks)
            except SessionConflictError as error:
                raise self._turn_conflict(error) from None

    def _check_current(self) -> None:
        """在请求、重试和工具执行前读取最新计划，不能捕获轮次开始时的快照。"""
        self._sessions.check_current(self._current_plan)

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
            raise RuntimeError(tr("当前 Agent 正在处理对话，请稍后再试。"))
        try:
            yield
        finally:
            self._conversation_lock.release()

    def _chat(self, prompt: str, callbacks: TurnCallbacks) -> TurnOutcome:
        if self.run_status.active:
            raise RuntimeError(tr("当前 Agent 已经有一轮任务正在执行。"))
        # 在调用扩展前隔离本轮记录，初始化失败也只能回滚到本轮的起点。
        progress = TurnProgress(
            checkpoint=len(self._conversation),
            plan_checkpoint=self._current_plan,
        )
        turn_id = uuid4().hex
        self._turn_state.begin(turn_id)
        try:
            self._start_turn(prompt, turn_id)
            outcome = self._run_with_budget(progress, callbacks)
        except AgentCancelledError as error:
            self._handle_cancelled_turn(error, progress)
            raise
        except KeyboardInterrupt as error:
            cancelled = AgentCancelledError(tr("本轮对话已停止。"))
            self._handle_cancelled_turn(cancelled, progress)
            raise cancelled from error
        except ToolExecutionBlocked as blocked:
            self._handle_failed_turn(blocked.reason, progress, blocked.record)
            raise blocked.reason from None
        except Exception as error:
            self._handle_failed_turn(error, progress)
            raise

        # 这两条提示由运行时生成。回调异常仍交给调用方，但不能再回滚已结束的轮次。
        if outcome.status in (RunStatus.STEP_LIMIT_REACHED, RunStatus.BUDGET_EXHAUSTED):
            assert outcome.final_text is not None
            callbacks.emit_text(outcome.final_text)
        return outcome

    @property
    def model_budget_snapshot(self) -> dict[str, object]:
        return self._model.budget_snapshot()

    def _start_turn(self, prompt: str, turn_id: str) -> None:
        """重置单轮额度和工具，随后绑定本次用户输入。"""
        self._last_turn_history_preserved = False
        self._last_turn_outcome = None
        self._recorder.start_turn(turn_id, self.session_id)
        self._model.begin_turn()
        # 会话锁已阻止重入，扩展工具初始化时仍可读取原有运行状态。
        self._tools.begin_turn()
        self._set_run_status(RunStatus.RUNNING)
        self._plan_runtime.begin_turn()
        self._conversation.add_user(prompt)
        if self._business is not None:
            self._business.bind_turn(
                RunContext(
                    profile_id=self._profile_id,
                    session_id=self.session_id,
                    run_id=self._recorder.run_id,
                    turn_id=turn_id,
                    user_message=prompt,
                )
            )

    def _run_with_budget(
        self, progress: TurnProgress, callbacks: TurnCallbacks
    ) -> TurnOutcome:
        """只在用户输入已就绪的执行阶段生成额度耗尽提示。"""
        try:
            return self._run_turn_loop(progress, callbacks)
        except ModelBudgetExceeded as error:
            message = str(error)
            self._conversation.add_assistant(message)
            self._save_completed_turn(progress.checkpoint)
            return self._finish_turn_outcome(
                status=RunStatus.BUDGET_EXHAUSTED, final_text=message,
                steps_completed=progress.steps_completed, checkpoint=progress.checkpoint,
                history_preserved=True, error_message=error.scope,
            )

    def _run_turn_loop(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """常规执行和收尾共用同一条执行路径，分别限制步数和可用工具。"""
        callbacks.emit(AgentEvent.turn_started())
        phases = ((False, self._max_agent_steps), (True, self._max_finalization_steps))
        for finalization, limit in phases:
            for _ in range(limit):
                outcome = self._run_step(progress, callbacks, finalization=finalization)
                if outcome is not None:
                    return outcome
        return self._finish_step_limit(progress, callbacks)

    def _run_step(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
        *,
        finalization: bool,
    ) -> TurnOutcome | None:
        callbacks.check_cancelled()
        messages = self._prepare_model_messages(
            force_plan_continuation=progress.force_plan_continuation,
            finalization=finalization,
        )
        response = self._model_step.read(
            messages, callbacks, finalization=finalization, check_current=self._check_current,
        )
        progress.steps_completed += 1
        if not response.requests:
            return self._handle_text_response(response, progress, callbacks)
        if self._plan_runtime.single_step_finished or progress.plan_pause_reached:
            return self._finish_single_step_boundary(response, progress, callbacks)
        # 收尾时即使模型忽略工具清单，也要在写入历史或执行任何一项前拒绝整个越界批次。
        if finalization and not response.allowed_in_finalization:
            return self._finish_step_limit(progress, callbacks)

        self._conversation.add_assistant_tool_calls(
            [request.as_message_dict() for request in response.requests],
            content=response.text or None,
            reasoning_content=response.reasoning,
        )
        self._execute_tools(
            list(response.requests),
            on_tool_call=callbacks.on_tool_call,
            on_tool_result=callbacks.on_tool_result,
            on_event=callbacks.on_event,
            should_cancel=callbacks.should_cancel,
        )
        progress.force_plan_continuation = False
        progress.plan_pause_reached = (
            self._current_plan is not None and self._current_plan.waiting_for_user
        )
        return None

    def _record_answer(
        self, response: ModelResponse, callbacks: TurnCallbacks, fallback: str,
    ) -> str:
        """普通回答和单步收尾都在文本回调结束后、写入历史前检查停止。"""
        if not response.text:
            callbacks.emit_text(fallback)
        callbacks.check_cancelled()
        answer = response.text or fallback
        self._conversation.add_assistant(answer, reasoning_content=response.reasoning)
        return answer

    def _handle_text_response(
        self,
        response: ModelResponse,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome | None:
        """处理没有工具请求的模型响应，并判断计划是否需要继续。"""
        answer = self._record_answer(response, callbacks, tr("（模型未返回内容）"))
        if self._plan_runtime.has_active_execution_plan:
            current_plan = self._current_plan
            assert current_plan is not None
            if current_plan.waiting_for_user:
                return self._complete_turn(RunStatus.WAITING_USER, answer, progress)
            if not self._plan_runtime.single_step_finished:
                # 继续提示仅用于下一次请求，不写入用户对话。
                progress.force_plan_continuation = True
                return None
        return self._complete_turn(RunStatus.COMPLETED, answer, progress)

    def _finish_single_step_boundary(
        self,
        response: ModelResponse,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """在单步目标结束后丢弃额外工具请求，并闭合当前轮次。"""
        current_plan = self._current_plan
        assert current_plan is not None
        waiting_for_user = current_plan.waiting_for_user
        fallback = (
            tr("当前步骤正在等待用户输入。") if waiting_for_user else tr("当前目标步骤已经结束。")
        )
        answer = self._record_answer(response, callbacks, fallback)
        status = RunStatus.WAITING_USER if waiting_for_user else RunStatus.COMPLETED
        return self._complete_turn(status, answer, progress)

    def _finish_step_limit(
        self,
        progress: TurnProgress,
        callbacks: TurnCallbacks,
    ) -> TurnOutcome:
        """记录最大执行步数，并以未完成状态结束当前轮次。"""
        callbacks.check_cancelled()
        message = (
            tr("Agent 已达到最大执行步数：常规步骤 {0} 和收尾步骤 {1} 的上限，任务已停止。", self._max_agent_steps, self._max_finalization_steps)
        )
        self._conversation.add_assistant(message)
        return self._complete_turn(RunStatus.STEP_LIMIT_REACHED, message, progress)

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
            self._tool_batch().close_interrupted(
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
            self._recorder.finish_turn(self._turn_state, outcome)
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

    def _tool_batch(self) -> ToolBatch:
        # 清空或删除所属会话后会替换轮次状态，批次只绑定本次使用的对象。
        return ToolBatch(
            turn=self._turn_state, executor=self._tool_executor, conversation=self._conversation,
            recorder=self._recorder, plans=self._plan_runtime,
            check_current=self._check_current, set_status=self._set_run_status,
        )

    def _execute_tools(
        self,
        requests: list[ToolCallRequest],
        *,
        on_tool_call: ToolCallCallback | None = None,
        on_tool_result: ToolResultCallback | None = None,
        on_event: AgentEventCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> list[ToolExecutionRecord]:
        """常规对话和扩展共用调度入口，单独调用时也要建立可追踪的轮次。"""
        if self._turn_state.id is None:
            self._tools.begin_turn()
            turn_id = uuid4().hex
            self._turn_state.begin(turn_id)
            self._recorder.start_turn(turn_id, self.session_id)
        callbacks = TurnCallbacks(
            run_id=self._recorder.run_id, turn=self._turn_state,
            on_tool_call=on_tool_call, on_tool_result=on_tool_result,
            on_event=on_event, should_cancel=should_cancel,
        )
        return self._tool_batch().execute(requests, callbacks)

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
        self._recorder.finish_turn(self._turn_state, outcome)
        return outcome

    def _commit_plan(
        self,
        plan: TaskPlan,
        replace_current: bool = False,
    ) -> TaskPlan:
        """把模型提交的计划交给独立计划运行时处理。"""
        return self._plan_runtime.commit(plan, replace_current)

    # 兼容直接恢复计划的已有调用。单步目标和执行范围只由 PlanRuntime 管理。
    @property
    def _current_plan(self) -> TaskPlan | None:
        return self._plan_runtime.current

    @_current_plan.setter
    def _current_plan(self, plan: TaskPlan | None) -> None:
        self._plan_runtime.restore(plan)

    def _prepare_model_messages(
        self,
        *,
        force_plan_continuation: bool,
        finalization: bool = False,
    ) -> list[Message]:
        return self._model_step.prepare_messages(
            self._conversation.messages,
            self._turn_state.tool_feedback,
            force_plan_continuation=force_plan_continuation,
            finalization=finalization,
        )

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
            self._logger.warning(tr("会话保存失败，本地修改尚未写入。"))
            return False
        return True
