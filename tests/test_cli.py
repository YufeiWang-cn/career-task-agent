"""验证命令行命令分发和失败状态处理。"""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import DEFAULT, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.agent import Agent
from deepseek_agent.cli import CliApplication
from deepseek_agent.config import Settings
from deepseek_agent.memory import JsonSessionStore, Session, SessionStoreError
from deepseek_agent.models import TextDelta, ToolCallRequest
from deepseek_agent.observability import RuntimeMetrics
from deepseek_agent.runtime import AgentEvent, AgentEventType, RunStatus, TurnOutcome


class AnswerModel:
    model_name = "answer-model"

    def stream(self, _messages, _tools):
        return [TextDelta("回答")]


class CliApplicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.store = JsonSessionStore(Path(self.temporary_directory.name))
        self.settings = Settings(
            api_key="test",
            base_url="https://example.invalid",
            model="answer-model",
            system_prompt="system",
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def build_application(
        self,
        *,
        metrics: RuntimeMetrics | None = None,
    ) -> tuple[Agent, CliApplication]:
        agent = Agent(
            self.settings,
            model=AnswerModel(),
            session_store=self.store,
            metrics=metrics,
        )
        return agent, CliApplication(agent)

    def test_tool_call_and_result_previews_apply_the_same_character_limit(self) -> None:
        agent, application = self.build_application()
        text = "字" * 2000
        request = ToolCallRequest("preview", "demo", text)

        def replay(_prompt, *, on_event):
            on_event(AgentEvent.tool_call_started(request))
            on_event(AgentEvent(
                AgentEventType.TOOL_RESULT, tool_call=request, tool_result=text + "尾部",
            ))
            return TurnOutcome(RunStatus.COMPLETED, None, 1, 1, True)

        output = io.StringIO()
        with patch.object(agent, "chat", side_effect=replay), redirect_stdout(output):
            application._chat("预览")
        rendered = output.getvalue()
        self.assertIn(f"[工具调用] demo 参数：{text}\n", rendered)
        self.assertIn(f"[工具结果] {text}\n...[内容过长，已省略后 2 字符]...", rendered)
        self.assertNotIn("尾部", rendered)

    def test_clear_command_uses_transactional_public_method(self) -> None:
        agent, application = self.build_application()
        agent.chat("应保留的问题")
        history_before = agent.history()

        with patch.object(
            self.store,
            "save",
            side_effect=OSError("disk full"),
        ):
            with redirect_stdout(io.StringIO()):
                handled = application.handle_command("/clear")

        self.assertTrue(handled)
        self.assertEqual(agent.history(), history_before)

    def test_save_retries_failed_turn_once_then_reports_no_pending_changes(self) -> None:
        agent, application = self.build_application()
        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertLogs(level="WARNING"):
                agent.chat("待保存的问题")
            with redirect_stdout(io.StringIO()) as failure:
                application.handle_command("/save")
        self.assertIn("会话保存失败", failure.getvalue())

        with redirect_stdout(io.StringIO()) as saved:
            application.handle_command("/save")
        self.assertIn("会话已保存", saved.getvalue())
        self.assertEqual(self.store.load(agent.session_id).messages[1:], agent.history())

        self.store.delete(agent.session_id)
        with redirect_stdout(io.StringIO()) as idle:
            application.handle_command("/save")
        self.assertIn("本地没有待保存的修改", idle.getvalue())
        self.assertEqual(self.store.list_sessions(), [])

    def test_new_command_keeps_current_session_when_save_fails(self) -> None:
        agent, application = self.build_application()
        agent.chat("原会话")
        session_id = agent.session_id
        history_before = agent.history()

        with patch.object(
            self.store,
            "save",
            side_effect=OSError("disk full"),
        ):
            with redirect_stdout(io.StringIO()):
                handled = application.handle_command("/new")

        self.assertTrue(handled)
        self.assertEqual(agent.session_id, session_id)
        self.assertEqual(agent.history(), history_before)

    def test_delete_requires_explicit_reload_and_another_command_after_conflict(self) -> None:
        agent, application = self.build_application()
        original = agent.session_id
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(original)
        changed.messages.append({"role": "user", "content": "更新的私有内容"})
        peer.save(changed)
        with redirect_stdout(io.StringIO()) as blocked:
            self.assertTrue(application.handle_command(f"/delete {original[:8]}"))
        self.assertIn("会话未删除", blocked.getvalue())
        self.assertIn(f"/load {original}", blocked.getvalue())
        self.assertNotIn("更新的私有内容", blocked.getvalue())
        self.assertEqual(peer.list_sessions(), [changed])
        self.assertEqual(agent.history(), [])
        with redirect_stdout(io.StringIO()):
            application.handle_command(f"/load {original}")
            self.assertEqual(agent.history(), changed.messages[1:])
            self.assertEqual(peer.list_sessions(), [changed])
            application.handle_command(f"/delete {original}")
        self.assertNotEqual(agent.session_id, original)
        self.assertEqual([s.id for s in peer.list_sessions()], [agent.session_id])

    def test_delete_points_to_save_copy_when_local_changes_are_pending(self) -> None:
        agent, application = self.build_application()
        original = agent.session_id
        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertLogs(level="WARNING"):
                agent.chat("待保存")
        changed = self.store.load(original)
        changed.messages.append({"role": "user", "content": "另一窗口的问题"})
        self.store.save(changed)
        before = agent.history()
        with redirect_stdout(io.StringIO()) as output:
            application.handle_command(f"/delete {original}")
        self.assertIn("/save-copy", output.getvalue())
        self.assertNotIn("/load", output.getvalue())
        self.assertEqual(agent.session_id, original)
        self.assertEqual(agent.history(), before)
        self.assertEqual(self.store.list_sessions(), [changed])

    def pending_conflict(self) -> tuple[Agent, CliApplication, Session]:
        agent, application = self.build_application()
        original = agent.session_id
        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertLogs(level="WARNING"):
                agent.chat("待保存的问题")
        peer = self.store.load(original)
        peer.messages.append({"role": "user", "content": "另一窗口的问题"})
        self.store.save(peer)
        return agent, application, peer

    def test_exit_refuses_conflict_until_user_saves_a_separate_copy(self) -> None:
        agent, application, peer = self.pending_conflict()
        original = agent.session_id
        with (
            patch("builtins.input", side_effect=["/exit", "/save-copy", "/exit"]),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(application.run(), 0)
        self.assertIn("另存副本", output.getvalue())
        self.assertIn("/save-copy", output.getvalue())
        self.assertIn("已切换到会话副本", output.getvalue())
        self.assertNotEqual(agent.session_id, original)
        self.assertEqual(self.store.load(original), peer)
        self.assertEqual(self.store.load(agent.session_id).messages[1:], agent.history())

    def test_ctrl_c_keeps_conflicting_turn_until_explicit_copy_without_resending(self) -> None:
        agent, application, peer = self.pending_conflict()
        local = agent.history()
        with (
            patch("builtins.input", side_effect=[KeyboardInterrupt(), "/save-copy", "/exit"]) as read,
            patch.object(agent, "chat") as chat,
            patch.object(agent, "save_session_copy", wraps=agent.save_session_copy) as copy,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(application.run(), 0)
        self.assertEqual(read.call_count, 3)
        chat.assert_not_called()
        copy.assert_called_once_with()
        self.assertIn("/save-copy", output.getvalue())
        self.assertEqual(output.getvalue().count("对话已结束"), 1)
        self.assertEqual(self.store.load(peer.id), peer)
        self.assertNotEqual(agent.session_id, peer.id)
        self.assertEqual(self.store.load(agent.session_id).messages[1:], local)

    def test_ctrl_c_disk_error_allows_manual_retry_and_hides_private_details(self) -> None:
        agent, application = self.build_application()
        with patch.object(self.store, "save", side_effect=OSError("私有路径")):
            with self.assertLogs(level="WARNING"):
                agent.chat("未保存内容")
        with (
            patch("builtins.input", side_effect=[KeyboardInterrupt(), "/save-copy", "/save", "/exit"]),
            patch.object(
                self.store, "save", wraps=self.store.save,
                side_effect=[OSError("私有路径"), SessionStoreError("私有内容"), DEFAULT],
            ) as save,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(application.run(), 0)
        self.assertEqual(save.call_count, 3)
        self.assertIn("/save", output.getvalue())
        self.assertIn("另存副本失败", output.getvalue())
        self.assertIn("会话已保存", output.getvalue())
        self.assertNotIn("私有", output.getvalue())
        self.assertEqual(self.store.load(agent.session_id).messages[1:], agent.history())

    def test_eof_conflict_exits_once_with_failure_without_overwrite_or_copy(self) -> None:
        agent, application, peer = self.pending_conflict()
        local = agent.history()
        with (
            patch("builtins.input", side_effect=[EOFError()]) as read,
            patch.object(agent, "save_session", wraps=agent.save_session) as save,
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertEqual(application.run(), 1)
        read.assert_called_once()
        save.assert_called_once_with()
        self.assertEqual(agent.history(), local)
        self.assertEqual(self.store.list_sessions(), [peer])
        self.assertNotIn("对话已结束", output.getvalue())
        self.assertIn("未保存", errors.getvalue())
        self.assertIn("冲突", errors.getvalue())
        for item in ("/save-copy", "待保存的问题", "另一窗口的问题"):
            self.assertNotIn(item, errors.getvalue() + output.getvalue())

    def test_eof_disk_failure_is_redacted_and_does_not_prompt_for_commands(self) -> None:
        agent, application = self.build_application()
        with (
            patch("builtins.input", side_effect=[EOFError()]),
            patch.object(agent, "save_session", side_effect=OSError("私有目录")),
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertEqual(application.run(), 1)
        self.assertIn("未保存", errors.getvalue())
        self.assertNotIn("私有目录", output.getvalue() + errors.getvalue())
        self.assertNotIn("/save", errors.getvalue())
        self.assertNotIn("对话已结束", output.getvalue())

    def test_clean_ctrl_c_and_eof_exit_successfully_without_recreating_deleted_session(self) -> None:
        for signal in (KeyboardInterrupt(), EOFError()):
            agent, application = self.build_application()
            self.store.delete(agent.session_id)
            with (
                self.subTest(signal=type(signal).__name__),
                patch("builtins.input", side_effect=[signal]),
                redirect_stdout(io.StringIO()) as output,
                redirect_stderr(io.StringIO()) as errors,
            ):
                self.assertEqual(application.run(), 0)
                self.assertEqual(output.getvalue().count("对话已结束"), 1)
                self.assertEqual(errors.getvalue(), "")
                self.assertEqual(self.store.list_sessions(), [])

    def test_stats_command_prints_runtime_metrics(self) -> None:
        metrics = RuntimeMetrics(
            model_requests=2,
            api_attempts=3,
            successful_requests=1,
            failed_requests=1,
            retries=1,
            total_duration_seconds=4.0,
            input_tokens=120,
            output_tokens=30,
            usage_api_reports=1,
        )
        _agent, application = self.build_application(metrics=metrics)
        output = io.StringIO()

        with redirect_stdout(output):
            handled = application.handle_command("/stats")

        self.assertTrue(handled)
        self.assertIn("模型请求数：2", output.getvalue())
        self.assertIn("API 尝试次数：3", output.getvalue())
        self.assertIn("自动重试次数：1", output.getvalue())
        self.assertIn("输入 Token：120", output.getvalue())
        self.assertIn("输出 Token：30", output.getvalue())
        self.assertIn("Token 来源：api", output.getvalue())
        self.assertIn("平均请求耗时：2.000 秒", output.getvalue())

    def test_regular_text_is_not_treated_as_command(self) -> None:
        _agent, application = self.build_application()

        self.assertFalse(application.handle_command("普通问题"))


if __name__ == "__main__":
    unittest.main()
