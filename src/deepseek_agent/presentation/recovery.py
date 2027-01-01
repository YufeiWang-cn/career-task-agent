"""桌面任务结束时确定能否放回问题，队列中只传恢复决定。"""

from dataclasses import dataclass

from ..i18n import tr
from ..memory import SessionConflictError
from ..runtime import RunStatus, TurnOutcome
from ..tool_execution import ToolExecutionStatus


@dataclass(frozen=True, slots=True)
class TurnRecovery:
    session_id: str | None
    restore_prompt: bool = False
    history_preserved: bool = False
    notice: str = ""

    def for_session(self, session_id: str) -> "TurnRecovery":
        """队列可能延迟到另一个会话才被处理。"""
        if self.session_id != session_id:
            return TurnRecovery(session_id)
        return self


def decide_recovery(
    session_id: str | None,
    previous: TurnOutcome | None,
    outcome: TurnOutcome | None,
    error: Exception,
    *,
    preserved: bool,
) -> TurnRecovery:
    """只允许恢复明确未发送或已回滚的问题。"""
    if isinstance(error, SessionConflictError) and not error.during_turn:
        # 发送前的版本检查未通过，运行时仍保留上一轮的结果。
        return TurnRecovery(session_id, restore_prompt=True)
    if outcome is None and preserved:
        return TurnRecovery(session_id, history_preserved=True, notice=tr("，请核对工具记录。"))
    if (
        outcome is None or outcome is previous or outcome.session_id != session_id
        or outcome.status not in (RunStatus.FAILED, RunStatus.CANCELLED)
    ):
        return TurnRecovery(session_id, notice=tr("，请核对会话记录。"))
    records = outcome.tool_records
    if not (preserved or outcome.history_preserved or records or outcome.tool_calls_completed):
        return TurnRecovery(session_id, restore_prompt=True)
    if any(record.status is ToolExecutionStatus.RESULT_UNKNOWN for record in records):
        notice = tr("，有操作可能已生效，请先核对，勿重复执行。")
    elif records and all(not record.execution_started for record in records):
        notice = tr("，本轮工具均未执行。")
    else:
        notice = tr("，请核对工具记录。")
    return TurnRecovery(
        session_id, history_preserved=outcome.history_preserved or preserved, notice=notice,
    )
