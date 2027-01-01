"""验证桌面端后台任务取消、保存冲突及跨会话恢复策略。"""

import queue
import threading
import unittest
from unittest.mock import Mock

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.agent import AgentCancelledError
from deepseek_agent.memory import SessionConflictError
from deepseek_agent.presentation.chat_runner import AgentChatRunner
from deepseek_agent.runtime import RunStatus, TurnOutcome
from deepseek_agent.tool_execution import ToolExecutionStatus


class InterruptedTurnTests(unittest.TestCase):
    def setUp(self) -> None:
        self.agent = Mock(session_id="original", last_turn_outcome=None,
                          last_turn_history_preserved=False)

    def dispatch(self, error, *, switch_to=None):
        events = queue.Queue()
        self.agent.chat.side_effect = error
        runner = AgentChatRunner(self.agent, events, threading.Event())
        runner.run("未完成的问题")
        if switch_to:
            self.agent.session_id = switch_to
        kind, (message, recovery) = events.get_nowait()
        if isinstance(error, SessionConflictError):
            self.assertEqual(kind, "error")
            self.assertIsInstance(message, SessionConflictError)
            self.assertEqual(message.pending, error.pending)
        else:
            self.assertEqual(kind, "cancelled")
            self.assertEqual(message, str(error))
        self.assertTrue(events.empty())
        self.agent.chat.assert_called_once()
        return recovery.for_session(self.agent.session_id)

    def test_cancelled_turn_preserves_tool_history_and_prevents_replay(self):
        recovery = self.dispatch(AgentCancelledError("停止", tool_records_preserved=True))
        self.assertTrue(recovery.history_preserved)
        self.assertFalse(recovery.restore_prompt)
        self.assertIn("核对工具记录", recovery.notice)

    def test_unknown_write_prevents_restore_even_without_history_flag(self):
        record = Mock(status=ToolExecutionStatus.RESULT_UNKNOWN, execution_started=True)
        result = TurnOutcome(RunStatus.CANCELLED, None, 1, 0, False,
                             tool_records=(record,), session_id="original")
        recovery = self.dispatch(AgentCancelledError("停止", outcome=result))
        self.assertFalse(recovery.restore_prompt)
        self.assertIn("可能已生效", recovery.notice)
        self.assertIn("勿重复执行", recovery.notice)

    def test_preflight_conflict_ignores_previous_preserved_turn(self):
        self.agent.last_turn_outcome = TurnOutcome(
            RunStatus.FAILED, None, 1, 1, True, session_id="original",
        )
        self.agent.last_turn_history_preserved = True
        recovery = self.dispatch(SessionConflictError(pending=True))
        self.assertTrue(recovery.restore_prompt)
        self.assertFalse(recovery.history_preserved)

    def test_mismatched_outcome_cannot_restore_another_sessions_prompt(self):
        result = TurnOutcome(RunStatus.CANCELLED, None, 0, 0, False, session_id="other")
        recovery = self.dispatch(AgentCancelledError("停止", outcome=result))
        self.assertFalse(recovery.restore_prompt)

    def test_queued_stop_after_session_switch_cannot_restore_original_prompt(self):
        result = TurnOutcome(RunStatus.CANCELLED, None, 0, 0, False, session_id="original")
        recovery = self.dispatch(
            AgentCancelledError("停止", outcome=result), switch_to="other",
        )
        self.assertFalse(recovery.restore_prompt)
