"""将运行时的日志可靠性要求与底层 JSONL 读写分开。"""

import logging

from ..i18n import tr
from ..journal import RecoveryIssue, RunJournal, RunJournalError
from ..models import ToolCallRequest
from ..planning import TaskPlan
from ..tool_execution import ToolExecutionRecord, ToolExecutionStart
from ..tools import ToolEffect
from .outcome import TurnOutcome
from .state import TurnRuntimeState


class RunRecorder:
    """根据工具是否可能改变外部状态，决定哪些日志失败必须中止调用。"""

    def __init__(self, journal: RunJournal, logger: logging.Logger) -> None:
        self._journal = journal
        self._logger = logger

    @property
    def run_id(self) -> str:
        return self._journal.run_id

    def recovery_issues(self) -> tuple[RecoveryIssue, ...]:
        try:
            return self._journal.find_recovery_issues()
        except RunJournalError as error:
            self._logger.warning(tr("无法扫描待恢复的工具调用：%s"), error)
            return ()

    def start_turn(self, turn_id: str, session_id: str) -> None:
        try:
            self._journal.record_turn_started(turn_id, session_id)
        except RunJournalError as error:
            self._logger.warning(tr("无法记录轮次开始事件：%s"), error)

    def confirmation_requested(self, turn_id: str | None, request: ToolCallRequest) -> None:
        if turn_id is None:
            return
        try:
            self._journal.record_confirmation_requested(turn_id, request)
        except RunJournalError as error:
            self._logger.warning(tr("无法记录工具确认请求：%s"), error)

    def start_tool(self, turn_id: str | None, start: ToolExecutionStart) -> None:
        if turn_id is None:
            raise RunJournalError(tr("当前工具调用缺少轮次标识。"))
        try:
            self._journal.record_tool_started(turn_id, start)
        except RunJournalError:
            # 写入类工具必须先留下开始记录，崩溃后才能识别未闭合的调用。
            if start.effect is not ToolEffect.READ_ONLY:
                raise
            self._logger.warning(tr("只读工具开始事件未能写入运行日志。"))

    def finish_tool(self, turn_id: str | None, record: ToolExecutionRecord) -> None:
        if turn_id is None:
            raise RunJournalError(tr("当前工具结果缺少轮次标识。"))
        try:
            self._journal.record_tool_finished(turn_id, record)
        except RunJournalError:
            if record.may_have_side_effect:
                raise
            self._logger.warning(tr("工具结束事件未能写入运行日志。"))

    def plan_updated(self, turn_id: str | None, plan: TaskPlan | None) -> None:
        if turn_id is None or plan is None:
            return
        try:
            self._journal.record_plan_updated(turn_id, plan)
        except RunJournalError as error:
            self._logger.warning(tr("无法记录计划更新事件：%s"), error)

    def finish_turn(self, turn: TurnRuntimeState, outcome: TurnOutcome) -> None:
        """保留未落盘的副作用记录，避免重启时把未完成的任务误判为已保存。"""
        if turn.id is None or turn.finish_recorded:
            return
        if not turn.side_effects_saved and turn.has_side_effects:
            return
        try:
            self._journal.record_turn_finished(
                turn.id,
                status=outcome.status.value,
                steps_completed=outcome.steps_completed,
                tool_calls_completed=outcome.tool_calls_completed,
                history_preserved=outcome.history_preserved,
                error_present=outcome.error_message is not None,
            )
            # 结果生成和中断记录保存都可能到达这里，仅在首次写入成功后关闭轮次。
            turn.finish_recorded = True
        except RunJournalError as error:
            self._logger.warning(tr("无法记录轮次结束事件：%s"), error)
