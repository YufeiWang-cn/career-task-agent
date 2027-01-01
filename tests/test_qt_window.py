"""真实 Agent、会话存储和 Qt 工作台的离屏集成测试。模型由本地脚本驱动。"""

import json
import os
import tempfile
import threading
import time
import unittest
from collections import deque
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
except ModuleNotFoundError as error:
    if error.name != "PySide6":
        raise
    raise unittest.SkipTest("未安装桌面依赖 PySide6") from error

from deepseek_agent import Agent, RunStatus, ToolExecutionStatus
from deepseek_agent.desktop import app as desktop_app
from deepseek_agent.desktop.bridge import ApprovalBridge
from deepseek_agent.desktop.viewer import ApprovalDialog, DetailDialog
from deepseek_agent.desktop.widgets import ExitDialog
from deepseek_agent.desktop.window import WorkspaceWindow
from deepseek_agent.desktop_profile import DesktopProfile
from deepseek_agent.developer_config import DeveloperConfig
from deepseek_agent.memory import JsonSessionStore, SessionConflictError
from deepseek_agent.models import TextDelta, ToolCallRequest
from deepseek_agent.planning import TaskPlan
from deepseek_agent.reliability.errors import RetryableModelError
from deepseek_agent.tools import WriteTextFileTool


class ScriptedModel:
    model_name = "offline"

    def __init__(self):
        self.responses = deque()
        self.requests = []
        self.release = threading.Event()

    def stream(self, messages, tools):
        self.requests.append(messages[-1])
        for event in self.responses.popleft():
            if isinstance(event, Exception):
                raise event
            if event is self.release:
                if not self.release.wait(10):
                    raise TimeoutError("等待测试放行超时")
            else:
                yield event


class WorkspaceCase(unittest.TestCase):
    mode = "general"
    developer = False

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("仅在 Qt 离屏平台运行")

    def _patch(self, replacement):
        self.addCleanup(replacement.stop)
        return replacement.start()

    def setUp(self):
        self._patch(patch("socket.create_connection", side_effect=AssertionError("禁止联网")))
        self._patch(patch("socket.getaddrinfo", side_effect=AssertionError("禁止 DNS")))
        self.browser = self._patch(patch.object(QDesktopServices, "openUrl"))
        self.clipboard = self._patch(patch.object(QApplication, "clipboard")).return_value
        run_exit = ExitDialog.exec
        self.question = Mock(return_value=False)

        def choose(dialog):
            back = dialog.defaultButton()
            self.assertIs(back, dialog.escapeButton())
            self.assertEqual(back.text(), "返回工作台")
            discard = self.question(dialog.windowTitle(), dialog.text(), dialog.exit_button.text())
            QTimer.singleShot(0, (dialog.exit_button if discard else back).click)
            return run_exit(dialog)

        self._patch(patch.object(ExitDialog, "exec", choose))
        self.errors = self._patch(patch.object(QMessageBox, "exec", return_value=0))
        self.warning = self._patch(
            patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Ok)
        )
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.workspace = root / "workspace"
        self.workspace.mkdir()
        profile = DesktopProfile(
            self.workspace, mode=self.mode, key="offline", developer=DeveloperConfig(self.developer)
        )
        directory = root / "profile"
        self.model = ScriptedModel()
        self.bridge = ApprovalBridge()
        self.agent = Agent(profile.settings(directory), model=self.model, confirmer=self.bridge)
        self.edit = Mock()
        self.win = WorkspaceWindow(
            self.agent, self.bridge, profile, directory, "1.2.3", self.edit
        )
        self.addCleanup(self._cleanup_window)
        self.win.show()
        self.app.processEvents()

    def _cleanup_window(self):
        self.win.timer.stop()
        self.bridge.cancel.set()
        self.model.release.set()
        if self.win.worker:
            self.win.worker.join(5)
            self.assertFalse(self.win.worker.is_alive())
        self.win.hide()
        self.win.deleteLater()
        self.app.sendPostedEvents(self.win, QEvent.Type.DeferredDelete)
        self.browser.assert_not_called()
        self.errors.assert_not_called()
        self.warning.assert_not_called()

    def wait_for(self, condition):
        deadline = time.monotonic() + 8
        while not condition():
            if time.monotonic() > deadline:
                self.fail(f"等待工作台超时，当前状态为 {self.win.status.text()}")
            QTest.qWait(8)

    def send(self, prompt):
        self.win.prompt.setPlainText(prompt)
        self.win.submit.click()
        self.assertIsNotNone(self.win.worker)

    def finish(self, status=RunStatus.COMPLETED):
        self.wait_for(lambda: self.win.worker is None)
        self.assertFalse(self.win.timer.isActive())
        self.assertTrue(self.win.submit.isEnabled())
        self.assertTrue(self.win.sidebar.isEnabled())
        self.assertFalse(self.win.log.streaming)
        self.assertEqual(self.agent.last_turn_outcome.status, status)
        self.assertTrue(self.bridge.events.empty())

    def queue_tool_progress(self, request):
        # 等工具执行完再处理界面事件，第二次模型调用由测试放行。
        self.model.responses.extend([(request,), (self.model.release, TextDelta("后续回复"))])
        target = len(self.model.requests) + 2
        self.send("处理任务")
        self.win.timer.stop()
        self.wait_for(lambda: len(self.model.requests) == target)

    def confirm_exit_and_wait_for_worker(self):
        self.question.return_value = True
        self.assertFalse(self.win.close())
        self.assertTrue(self.bridge.cancel.is_set())
        self.model.release.set()
        self.win.worker.join(5)
        self.assertFalse(self.win.worker.is_alive())

    def stop_after_last_text(self, prompt):
        # 让最后一次读取只返回流结束，停止后不会再有一个文本分片触发检查。
        self.model.responses.append((TextDelta("最后一段"), self.model.release))
        self.send(prompt)
        self.wait_for(lambda: "最后一段" in self.win.log.toPlainText())
        self.win.prompt.setPlainText("下一条草稿")
        self.win.submit.click()
        self.model.release.set()
        self.finish(RunStatus.CANCELLED)
        self.assertNotIn("最后一段", self.win.log.toPlainText())
        self.assertEqual(self.win.prompt.toPlainText(), "下一条草稿")

    def inspect_turn(self):
        with patch.object(self.win, "show_dialog") as show:
            self.win.inspect()
        show.assert_called_once()
        dialog = show.call_args.args[0]
        try:
            self.assertGreater(dialog.names.count(), 0)
            return dialog.summary.text(), [
                dialog.trace.topLevelItem(i).text(1) for i in range(dialog.trace.topLevelItemCount())
            ]
        finally:
            dialog.deleteLater()


class CareerQuickActionTests(WorkspaceCase):
    mode = "career"
    developer = True
    names = ["导入简历", "简历诊断", "岗位分析", "项目面试", "求职记忆", "求职报告", "运行检查"]

    def test_inspector_clearing_career_session_removes_trace_even_with_same_id(self):
        original = self.agent.session_id
        self.model.responses.extend([
            (ToolCallRequest("recall", "career_memory", '{"action":"recall"}'),),
            (TextDelta("已查看档案"),),
        ])
        self.send("回顾求职经历")
        self.finish()
        self.assertEqual(self.inspect_turn()[1], ["career_memory"])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.win.clear.click()
        self.assertEqual(self.agent.session_id, original)
        summary, rows = self.inspect_turn()
        self.assertEqual(rows, [])
        self.assertNotIn("模型调用", summary)
        self.assertIn("请求 2", summary)
        self.assertEqual(len(self.model.requests), 2)

    def narrow(self):
        quick = self.win.quick
        quick.setStyleSheet("QPushButton {min-width: 98px; padding: 7px;}")
        quick.hide()
        self.win.sidebar.show()
        self.win.update_plan(TaskPlan.create([
            dict(step="核对经历", status="completed"), dict(step="整理材料", status="in_progress"),
        ]))
        self.win.earlier.show()
        self.app.processEvents()
        # 系统字体会影响欢迎页等其他控件的最小宽度。显示快捷操作不能再撑宽窗口。
        width = max(850, self.win.minimumWidth())
        self.win.resize(width, 680)
        quick.show()
        self.app.processEvents()
        self.app.processEvents()
        self.assertEqual(self.win.width(), width)
        self.assertTrue(self.win.sidebar.isVisible())
        self.assertTrue(self.win.plan.isVisible())
        self.assertTrue(self.win.earlier.isVisible())

    def test_narrow_career_window_keeps_all_shortcuts_and_recovers_on_resize(self):
        self.narrow()
        quick = self.win.quick
        self.assertTrue(quick.more.isVisible())
        self.assertTrue(quick.buttons[0].isVisible())
        self.assertEqual(self.visible_entries(), self.names)
        self.win.resize(1680, 680)
        self.wait_for(lambda: not quick.more.isVisible())
        self.assertEqual(self.visible_entries(), self.names)
        self.win.split.setSizes([1000, 680])
        self.wait_for(quick.more.isVisible)
        self.assertEqual(self.visible_entries(), self.names)

    def visible_entries(self):
        quick = self.win.quick
        visible = [item for item in quick.buttons if item.isVisible()]
        last = -1
        for item in [*visible, quick.more]:
            if item.isVisible():
                self.assertGreater(item.geometry().left(), last)
                self.assertTrue(quick.rect().contains(item.geometry()))
                self.assertGreaterEqual(item.width(), item.sizeHint().width())
                last = item.geometry().right()
        return [item.text() for item in visible] + [
            action.text() for action in quick.more.menu().actions() if action.isVisible()
        ]

    def compact_menu(self):
        self.narrow()
        quick = self.win.quick
        # 菜单交互用例只为两个直接入口预留宽度，避免依赖不同平台的默认字体。
        quick.setMaximumWidth(
            sum(item.sizeHint().width() for item in quick.buttons[:2])
            + quick.more.sizeHint().width() + 2 * quick.row.spacing()
        )
        self.wait_for(lambda: not quick.buttons[3].isVisible())
        return {action.text(): action for action in quick.menu.actions() if action.isVisible()}

    def test_selecting_interview_from_menu_appends_to_draft_once_without_sending(self):
        item = self.compact_menu()["项目面试"]
        self.win.fill("我的经历")
        menu = self.win.quick.menu

        def choose():
            try:
                menu.setActiveAction(item)
                QTest.keyClick(menu, Qt.Key.Key_Return)
            finally:
                menu.close()

        QTimer.singleShot(0, choose)
        self.win.quick.more.showMenu()
        self.wait_for(lambda: not menu.isVisible())
        self.assertEqual(
            self.win.prompt.toPlainText(), "我的经历\n请模拟一次项目面试，每次问一个问题。"
        )
        self.assertFalse(menu.isVisible())
        self.assertEqual(self.model.requests, [])
        self.assertIsNone(self.win.worker)

    def test_overflow_opens_archive_and_inspector_and_honors_busy_lock(self):
        actions = self.compact_menu()
        titles = []

        def record(dialog):
            titles.append(dialog.windowTitle())
            dialog.deleteLater()

        with patch.object(self.win, "show_dialog", record):
            for name in ("求职记忆", "求职报告", "运行检查"):
                actions[name].trigger()
            self.assertEqual(titles, ["求职记忆", "求职报告", "开发者检查器"])
            self.model.responses.append((self.model.release, TextDelta("收到")))
            self.send("等待")
            self.assertFalse(self.win.quick.more.isEnabled())
            self.assertFalse(self.win.earlier.isEnabled())
            self.assertTrue(self.win.plan.isEnabled())
            actions["求职记忆"].trigger()
            actions["项目面试"].trigger()
            self.assertEqual(self.win.prompt.toPlainText(), "")
            self.assertEqual(len(titles), 3)
            self.model.release.set()
            self.finish()
            self.assertTrue(self.win.quick.isEnabled())
            self.assertEqual(len(self.model.requests), 1)

    def test_sidebar_toggle_restores_direct_actions_and_keeps_focused_entry_reachable(self):
        self.narrow()
        quick = self.win.quick
        self.win.sidebar.hide()
        self.app.processEvents()
        required = sum(item.sizeHint().width() for item in quick.buttons)
        required += quick.row.spacing() * (len(quick.buttons) - 1)
        self.win.resize(self.win.width() - quick.width() + required + 40, 680)
        self.wait_for(lambda: not self.win.quick.more.isVisible())
        self.win.quick.buttons[-1].setFocus()
        self.wait_for(self.win.quick.buttons[-1].hasFocus)
        self.win.sidebar.show()
        self.wait_for(self.win.quick.more.isVisible)
        self.assertEqual(self.visible_entries(), self.names)
        self.assertTrue(self.win.quick.more.hasFocus())
        self.win.sidebar.hide()
        self.wait_for(lambda: not self.win.quick.more.isVisible())
        self.assertIn(self.app.focusWidget(), self.win.quick.buttons)

    def test_title_elides_to_available_width_and_keeps_full_accessible_text(self):
        self.narrow()
        title = self.win.title
        text = "准备数据开发岗位的面试并检查每一段经历的匹配依据与待补充内容"
        title.set_title(text)
        self.assertTrue(title.text().endswith("…"))
        self.assertEqual(title.toolTip(), text)
        self.assertEqual(title.accessibleName(), text)
        self.win.sidebar.hide()
        self.win.resize(1680, 680)
        self.wait_for(lambda: title.text() == text)


class StandardCareerTests(WorkspaceCase):
    mode = "career"

    def test_exit_keeps_stopping_status_while_processing_queued_plan(self):
        plan = dict(kind="execution", scope="entire_plan", plan=[
            dict(step="核对经历", status="in_progress"), dict(step="模拟面试", status="pending"),
        ])
        self.queue_tool_progress(ToolCallRequest("plan", "update_plan", json.dumps(plan)))
        self.question.return_value = True
        self.assertFalse(self.win.close())
        self.assertTrue(self.win.exiting)
        self.win.drain()
        self.assertTrue(self.win.status.text().startswith("正在停止"))
        self.assertTrue(self.win.plan.isVisible())
        self.assertEqual(self.win.plan.text(), "计划 0/2")
        self.model.release.set()
        self.win.timer.start()
        self.finish(RunStatus.CANCELLED)
        self.assertEqual(self.agent.current_plan.steps[0].step, "核对经历")
        self.assertFalse(self.win.isVisible())
        self.question.assert_called_once()

    def test_stop_after_last_text_preserves_both_career_drafts(self):
        original = "  面试准备\n请按岗位提问  "
        self.stop_after_last_text(original)
        self.assertEqual(self.agent.history(), [])
        self.assertTrue(self.win.other_drafts.isVisible())
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), original)
        self.assertEqual(len(self.model.requests), 1)

    def test_inspector_is_not_added_to_shortcuts_or_menu_without_developer_mode(self):
        self.assertNotIn("运行检查", [b.text() for b in self.win.quick.buttons])
        self.assertNotIn("运行检查", [a.text() for a in self.win.quick.menu.actions()])
        with patch("deepseek_agent.desktop.career.choose_resume", return_value="岗位简历.pdf"):
            self.win.quick.buttons[0].click()
        self.assertIn("岗位简历.pdf", self.win.prompt.toPlainText())
        self.assertEqual(self.model.requests, [])


class GeneralDeveloperTests(WorkspaceCase):
    developer = True

    def test_inspector_switching_sessions_keeps_only_the_latest_matching_turn(self):
        self.model.responses.extend([
            (ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'),),
            (TextDelta("42"),), (TextDelta("继续"),),
        ])
        self.send("计算")
        self.finish()
        first = self.agent.session_id
        report = self.inspect_turn()
        self.assertIn("模型调用 2 /", report[0])
        self.assertEqual(report[1], ["calculator"])
        self.win.new_session()
        second = self.agent.session_id
        summary, rows = self.inspect_turn()
        self.assertEqual(rows, [])
        self.assertNotIn("模型调用", summary)
        self.assertIn("跨会话", summary)
        self.assertIn("请求 2", summary)
        self.win.sidebar.open_session(first)
        self.assertEqual(self.inspect_turn(), report)
        self.win.sidebar.open_session(second)
        self.send("继续")
        self.finish()
        self.assertIn("模型调用 1 /", self.inspect_turn()[0])
        self.win.sidebar.open_session(first)
        summary, rows = self.inspect_turn()
        self.assertEqual(rows, [])
        self.assertNotIn("模型调用", summary)
        self.assertIn("请求 3", summary)
        self.assertEqual(len(self.model.requests), 3)

    def test_only_inspector_is_available_in_general_developer_mode(self):
        self.assertEqual([item.text() for item in self.win.quick.buttons], ["运行检查"])
        self.assertTrue(self.win.quick.buttons[0].isVisible())
        self.assertFalse(self.win.quick.more.isVisible())


class SaveNoticeTests(WorkspaceCase):
    def unsaved_reply(self):
        source = self.agent.session_id
        store = JsonSessionStore(next(self.win.directory.rglob(f"{source}.json")).parent)
        original = store.load(source)
        self.assertTrue(self.win.save_notice.isHidden())
        self.model.responses.append((TextDelta("本地回复"),))
        with patch.object(JsonSessionStore, "save", side_effect=OSError("私有文件")), self.assertLogs(level="WARNING"):
            self.send("待保存的问题")
            self.finish()
        self.assertEqual(store.load(source), original)
        self.assertTrue(self.win.save_notice.isVisible())
        self.assertIn("尚未保存", self.win.save_notice.message.text())
        self.assertIn("本地回复", self.win.log.toPlainText())
        return store

    def test_retry_preserves_selection_draft_and_reply_without_replaying(self):
        store = self.unsaved_reply()
        self.win.prompt.setPlainText("下一条草稿")
        self.win.log.selectAll()
        selection = self.win.log.textCursor().selectedText()
        self.assertIn("本地回复", selection)
        self.win.log.notice.emit("已复制")
        self.assertTrue(self.win.save_notice.isVisible())
        with patch.object(JsonSessionStore, "save", side_effect=OSError("私有文件")):
            self.win.save_notice.retry.click()
        self.assertTrue(self.win.save_notice.isVisible())
        self.assertNotIn("私有文件", self.win.save_notice.message.text())
        self.assertIn("保存失败", self.win.save_notice.message.text())
        self.assertEqual(self.win.status.text(), "已复制")
        self.win.save_notice.retry.click()
        self.assertTrue(self.win.save_notice.isHidden())
        self.assertIn("已保存", self.win.status.text())
        self.assertEqual(self.win.log.textCursor().selectedText(), selection)
        self.assertEqual(self.win.prompt.toPlainText(), "下一条草稿")
        saved = store.load(self.agent.session_id)
        self.assertEqual(saved.messages[1:], self.agent.history())
        self.assertEqual(self.win.title.toolTip(), saved.title)
        self.assertEqual(len(self.model.requests), 1)

    def test_exit_conflict_after_stopping_restores_exact_prompt_on_return(self):
        store = self.unsaved_reply()
        local = self.agent.history()
        original = "  整理材料\n保留缩进  "
        self.model.responses.append((TextDelta("运行中"), self.model.release))
        self.send(original)
        self.wait_for(lambda: "运行中" in self.win.log.toPlainText())
        self.confirm_exit_and_wait_for_worker()
        peer = store.load(self.agent.session_id)
        peer.messages.append({"role": "user", "content": "另一窗口的问题"})
        store.save(peer)
        # 选择默认的“返回工作台”，不覆盖另一窗口，也不自动另存。
        self.win.drain()
        self.errors.assert_called_once()
        self.errors.reset_mock()
        self.finish(RunStatus.CANCELLED)
        self.assertTrue(self.win.isVisible())
        self.assertFalse(self.win.prompt.isReadOnly())
        self.assertEqual(self.win.prompt.toPlainText(), original)
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertTrue(self.win.save_notice.isVisible())
        self.assertEqual(self.agent.history(), local)
        self.assertEqual(store.load(peer.id), peer)
        self.assertEqual(len(store.list_sessions()), 1)
        self.assertEqual(len(self.model.requests), 2)

    def test_retry_on_conflict_only_creates_copy_after_explicit_choice(self):
        store = self.unsaved_reply()
        peer = store.load(self.agent.session_id)
        peer.messages.append({"role": "user", "content": "另一窗口的问题"})
        store.save(peer)
        local = self.agent.history()
        self.win.prompt.setPlainText("未发送的草稿")
        for accept in (False, True):
            with patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box:
                dialog = box.return_value
                copy, back = Mock(), Mock()
                dialog.addButton.side_effect = [copy, back]
                dialog.clickedButton.return_value = copy if accept else back
                self.win.save_notice.retry.click()
                dialog.exec.assert_called_once()
                self.assertEqual(dialog.addButton.call_args_list[0].args[0], "另存本地副本")
            self.assertEqual(self.win.save_notice.isHidden(), accept)
            self.assertEqual(self.agent.session_id != peer.id, accept)
            self.assertEqual(store.load(peer.id), peer)
            self.assertEqual(len(store.list_sessions()), 1 + int(accept))
            self.assertEqual(self.win.prompt.toPlainText(), "未发送的草稿")
        self.assertEqual(store.load(self.agent.session_id).messages[1:], local)
        self.assertEqual(len(self.model.requests), 1)

    def test_retry_after_tool_save_error_keeps_tool_result_and_redacts_dialog(self):
        source = self.agent.session_id
        store = JsonSessionStore(next(self.win.directory.rglob(f"{source}.json")).parent)
        self.model.responses.extend([
            (ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'),),
            (TextDelta("结果是 42"),),
        ])
        notices = []

        def capture(dialog):
            notices.append(dialog.text())
            return 0

        with (
            patch.object(JsonSessionStore, "save", side_effect=OSError("私有文件")),
            patch.object(QMessageBox, "exec", new=capture),
        ):
            self.send("计算")
            self.finish(RunStatus.FAILED)
        self.assertEqual(len(notices), 1)
        self.assertNotIn("私有文件", notices[0])
        self.assertIn("核对工具记录", notices[0])
        self.assertTrue(self.win.save_notice.isVisible())
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertEqual(len(self.agent.last_turn_outcome.tool_records), 1)
        history = self.agent.history_page_with_statuses(20)
        self.win.save_notice.retry.click()
        self.assertTrue(self.win.save_notice.isHidden())
        self.assertEqual(self.agent.history_page_with_statuses(20), history)
        self.assertEqual(store.load(source).messages[1:], self.agent.history())
        self.assertEqual(self.agent.last_turn_outcome.status, RunStatus.FAILED)
        self.assertEqual(len(self.model.requests), 2)

    def test_next_turn_disables_retry_and_successful_autosave_removes_notice(self):
        store = self.unsaved_reply()
        self.model.responses.append((self.model.release, TextDelta("后续回复")))
        self.send("下一条问题")
        self.assertFalse(self.win.save_notice.retry.isEnabled())
        with patch.object(self.agent, "save_session") as save:
            self.win.save_notice.retry.click()
            self.win._retry_save()
            save.assert_not_called()
        self.model.release.set()
        self.finish()
        self.assertTrue(self.win.save_notice.isHidden())
        self.assertEqual(store.load(self.agent.session_id).messages[1:], self.agent.history())
        self.assertEqual(len(self.model.requests), 2)

    def test_saved_reply_stays_saved_when_refreshing_list_fails(self):
        store = self.unsaved_reply()
        with patch.object(self.agent, "list_sessions", side_effect=OSError("私有路径")):
            self.win.save_notice.retry.click()
        self.assertTrue(self.win.save_notice.isHidden())
        self.assertIn("已保存", self.win.status.text())
        self.assertIn("无法刷新", self.win.status.text())
        self.assertNotIn("私有路径", self.win.status.text())
        self.assertEqual(store.load(self.agent.session_id).messages[1:], self.agent.history())

    def test_failed_new_session_does_not_leave_notice_for_already_saved_reply(self):
        store = self.unsaved_reply()
        source = self.agent.session_id
        write = JsonSessionStore.save

        def fail_new_session(target, session, **kwargs):
            if session.id != source:
                raise OSError("无法创建新会话")
            return write(target, session, **kwargs)

        with (
            patch.object(JsonSessionStore, "save", new=fail_new_session),
            patch.object(self.win.sidebar, "_failure") as failure,
        ):
            self.win.new_session()
        failure.assert_called_once()
        self.assertEqual(source, self.agent.session_id)
        self.assertTrue(self.win.save_notice.isHidden())
        self.assertEqual(store.load(source).messages[1:], self.agent.history())


class WorkspaceTests(WorkspaceCase):
    def test_stream_displays_partial_text_and_protects_next_draft(self):
        self.model.responses.append((TextDelta("前一段"), self.model.release, TextDelta("后一段")))
        self.assertIs(self.win.stack.currentWidget(), self.win.welcome)
        self.win.fill("第一行")
        QTest.keyClick(self.win.prompt, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.win.prompt.toPlainText(), "第一行\n")
        self.win.prompt.insertPlainText("第二行")
        QTest.keyClick(self.win.prompt, Qt.Key.Key_Return)
        self.wait_for(lambda: "前一段" in self.win.log.toPlainText())
        self.assertIs(self.win.stack.currentWidget(), self.win.log)
        self.assertTrue(self.win.log.streaming)
        self.assertNotIn("后一段", self.win.log.toPlainText())
        self.assertFalse(self.win.sidebar.isEnabled())
        self.assertFalse(self.win.model.isEnabled())
        self.assertFalse(self.win.open_settings.isEnabled())
        self.assertEqual(self.win.submit.text(), "停止")
        self.win.fill("下一条草稿")
        QTest.keyClick(self.win.prompt, Qt.Key.Key_Return)
        self.assertFalse(self.bridge.cancel.is_set())
        self.model.release.set()
        self.finish()
        self.assertEqual(self.win.prompt.toPlainText(), "下一条草稿")
        self.assertEqual(self.win.log.toPlainText().count("前一段后一段"), 1)
        self.assertEqual(
            [m["content"] for m in self.agent.history()], ["第一行\n第二行", "前一段后一段"]
        )

    def test_stop_rolls_back_partial_text_and_next_turn_can_start(self):
        self.model.responses.extend([
            (TextDelta("尚未生成完"), self.model.release, TextDelta("不应显示")),
            (TextDelta("下一轮正常"),),
        ])
        self.send("第一轮")
        self.wait_for(lambda: "尚未生成完" in self.win.log.toPlainText())
        self.win.submit.click()
        self.assertTrue(self.bridge.cancel.is_set())
        self.assertFalse(self.win.submit.isEnabled())
        self.model.release.set()
        self.finish(RunStatus.CANCELLED)
        self.assertEqual(self.agent.history(), [])
        self.assertNotIn("尚未生成完", self.win.log.toPlainText())
        self.assertIs(self.win.stack.currentWidget(), self.win.welcome)
        self.assertEqual(self.win.prompt.toPlainText(), "第一轮")
        self.assertEqual(len(self.model.requests), 1)
        self.send("第二轮")
        self.finish()
        self.assertFalse(self.bridge.cancel.is_set())
        self.assertIn("下一轮正常", self.win.log.toPlainText())

    def test_stop_after_last_text_keeps_tool_result_without_a_replay_draft(self):
        self.model.responses.append((ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'),))
        self.stop_after_last_text("用工具计算")
        self.assertTrue(self.agent.last_turn_outcome.history_preserved)
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertIn("核对工具", self.win.status.text())
        self.assertIn(("calculator · 结果", "42", ""), self.win.log.details)
        self.assertEqual(len(self.model.requests), 2)

    def fail_stream(self, prompt, next_draft=""):
        self.model.responses.append((
            TextDelta("未完成的片段"), self.model.release, RetryableModelError("中断"),
        ))
        self.send(prompt)
        self.wait_for(lambda: "未完成的片段" in self.win.log.toPlainText())
        if next_draft:
            self.win.prompt.setPlainText(next_draft)
        self.model.release.set()
        self.finish(RunStatus.FAILED)
        self.errors.assert_called_once()
        self.errors.reset_mock()
        self.assertFalse(self.agent.last_turn_outcome.history_preserved)
        self.assertEqual(self.agent.history(), [])

    def test_interrupted_stream_restores_exact_prompt_until_manual_resubmit(self):
        source = "  工作经历\n\t项目与职责  \n"
        self.fail_stream(source)
        self.assertEqual(self.win.prompt.toPlainText(), source)
        self.assertIn("输入框", self.win.status.text())
        self.assertNotIn("未完成的片段", self.win.log.toPlainText())
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertEqual(len(self.model.requests), 1)
        self.model.responses.append((TextDelta("完成"),))
        self.win.submit.click()
        self.finish()
        self.assertEqual(self.model.requests[-1]["content"], source.strip())
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertEqual(len(self.agent.history()), 2)

    def test_rejected_chat_does_not_use_previous_failed_turn_to_restore_a_prompt(self):
        self.fail_stream("上一轮失败")
        previous = self.agent.last_turn_outcome
        with patch.object(self.agent, "chat", side_effect=RuntimeError("尚未获得会话锁")):
            self.send("新问题")
            self.win.fill("正在编辑")
            self.finish(RunStatus.FAILED)
        self.errors.assert_called_once()
        self.errors.reset_mock()
        self.assertIs(self.agent.last_turn_outcome, previous)
        self.assertEqual(self.win.prompt.toPlainText(), "正在编辑")
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertIn("核对会话记录", self.win.status.text())
        self.assertEqual(len(self.model.requests), 1)

    def test_mode_change_conflict_saves_local_copy_without_switching_or_resending(self):
        source = self.agent.session_id
        peer = JsonSessionStore(next(self.win.directory.rglob(f"{source}.json")).parent)
        changed = peer.load(source)
        self.model.responses.append((TextDelta("本地回复"),))
        with patch.object(JsonSessionStore, "save", side_effect=OSError("只读")):
            with self.assertLogs(level="WARNING"):
                self.agent.chat("本地问题")
        local = self.agent.history()
        self.win.reload()
        changed.messages.extend([
            {"role": "user", "content": "另一窗口的问题"},
            {"role": "assistant", "content": "另一窗口的回复"},
        ])
        peer.save(changed)

        controller = desktop_app.Application(self.win.directory)
        controller.window = self.win
        profile = self.win.profile
        settings = Mock(profile=replace(profile, mode="career"))
        settings.exec.side_effect = [QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected]
        with (
            patch.object(desktop_app, "SettingsDialog", return_value=settings),
            patch.object(desktop_app, "build_window") as build,
            patch.object(desktop_app, "save_profile") as save,
            patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box,
        ):
            dialog = box.return_value
            action, back = Mock(), Mock()
            dialog.addButton.side_effect = [action, back]
            dialog.clickedButton.return_value = action
            self.assertFalse(controller.configure(profile, self.win))
            dialog.exec.assert_called_once()
            dialog.setWindowTitle.assert_called_once_with("设置未更改")
            self.assertIn("模式与设置", dialog.setInformativeText.call_args.args[0])
            self.assertEqual(dialog.addButton.call_args_list[0].args[0], "另存本地副本")
            dialog.setDefaultButton.assert_called_once_with(back)
            dialog.setEscapeButton.assert_called_once_with(back)
        settings.exec.assert_called_once()
        build.assert_not_called()
        save.assert_not_called()
        self.assertIs(controller.window, self.win)
        self.assertIs(self.win.profile, profile)
        self.assertTrue(self.win.isVisible())
        self.assertNotEqual(self.agent.session_id, source)
        self.assertEqual(peer.load(source), changed)
        self.assertEqual(peer.load(self.agent.session_id).messages[1:], local)
        self.assertIn("本地回复", self.win.log.toPlainText())
        self.assertEqual(len(self.model.requests), 1)

    def test_return_and_failed_copy_after_settings_conflict_keep_the_original_view(self):
        source = self.agent.session_id
        self.win.fill("保留输入")
        for accept in (False, True):
            with (
                self.subTest(accept=accept),
                patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box,
                patch.object(self.agent, "save_session_copy", side_effect=OSError("私有路径")) as save,
                patch.object(self.agent, "load_session") as load,
            ):
                dialog = box.return_value
                action, back = Mock(), Mock()
                dialog.addButton.side_effect = [action, back]
                dialog.clickedButton.return_value = action if accept else back
                self.win.resolve_settings_conflict(SessionConflictError(pending=True))
                self.assertEqual(save.call_count, int(accept))
                load.assert_not_called()
                self.assertEqual(self.agent.session_id, source)
                self.assertEqual(self.win.prompt.toPlainText(), "保留输入")
                self.assertIn("已保留" if accept else "设置未更改", self.win.status.text())
                self.assertNotIn("私有路径", self.win.status.text())
                self.edit.assert_not_called()

    def test_conflict_after_tool_turn_keeps_both_drafts_and_waits_for_explicit_send(self):
        self.model.responses.extend([
            (ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'),),
            (TextDelta("42"),),
        ])
        self.send("计算")
        self.finish()
        previous = self.agent.last_turn_outcome
        path = next(self.win.directory.rglob(f"{self.agent.session_id}.json"))
        peer = JsonSessionStore(path.parent)
        changed = peer.load(self.agent.session_id)
        changed.messages.extend([
            {"role": "user", "content": "补充"},
            {"role": "assistant", "content": "另一窗口的新回复"},
        ])
        peer.save(changed)
        original = "  核对数量\n  "
        self.send(original)
        self.win.fill("下一条草稿")
        self.finish()
        self.errors.assert_called_once()
        self.errors.reset_mock()
        self.assertIs(self.agent.last_turn_outcome, previous)
        self.assertEqual(self.win.prompt.toPlainText(), "下一条草稿")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), original)
        self.assertNotIn("另一窗口的新回复", self.win.log.toPlainText())

        with patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box:
            dialog = box.return_value
            action, back = Mock(), Mock()
            dialog.addButton.side_effect = [action, back]
            dialog.clickedButton.return_value = action
            self.win.submit.click()
            self.finish()
            self.assertEqual(dialog.addButton.call_args_list[0].args[0], "重新载入")
            dialog.setDefaultButton.assert_called_once_with(back)
        self.assertIn("另一窗口的新回复", self.win.log.toPlainText())
        self.assertEqual(self.win.prompt.toPlainText(), original)
        self.assertEqual(len(self.model.requests), 2)
        self.assertEqual(self.agent.history_page_with_statuses(8)[2], {2: "succeeded"})
        self.model.responses.append((TextDelta("已核对"),))
        self.win.submit.click()
        self.finish()
        self.assertEqual(len(self.model.requests), 3)
        self.assertEqual(self.model.requests[-1]["content"], original.strip())

    def _conflict_at_approval(self, prompt, expected_action, *earlier):
        source = self.agent.session_id
        path = next(self.win.directory.rglob(f"{source}.json"))
        peer = JsonSessionStore(path.parent)
        changed = peer.load(source)
        changed.messages.extend([
            {"role": "user", "content": "补充"},
            {"role": "assistant", "content": "审批期间的回复"},
        ])
        pending = ToolCallRequest(
            "pending", "write_text_file", '{"path":"pending.txt","content":"不应写入"}'
        )
        self.model.responses.extend([(*earlier, pending), (TextDelta("不应继续"),)])
        previews = []

        def approve(dialog):
            preview = json.loads(dialog.tabs.widget(0).toPlainText())
            previews.append(preview)
            if preview["path"] == "pending.txt":
                peer.save(changed)
            dialog.allow_button.click()

        with (
            patch.object(ApprovalDialog, "exec", approve),
            patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box,
        ):
            dialog = box.return_value
            action, back = Mock(), Mock()
            dialog.addButton.side_effect = [action, back]
            dialog.clickedButton.return_value = action
            self.send(prompt)
            self.finish(RunStatus.FAILED)
            dialog.exec.assert_called_once()
            self.assertEqual(dialog.addButton.call_count, 2)
            self.assertEqual(dialog.addButton.call_args_list[0].args[0], expected_action)
            dialog.setDefaultButton.assert_called_once_with(back)

        self.assertEqual(previews, [json.loads(item.arguments) for item in (*earlier, pending)])
        self.assertEqual(len(self.model.requests), 1)
        self.assertFalse((self.workspace / "pending.txt").exists())
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertEqual(peer.load(source), changed)

    def test_conflict_at_first_approval_reloads_and_restores_exact_prompt(self):
        source = self.agent.session_id
        original = "  写入文件\n  保留缩进  "
        self._conflict_at_approval(original, "重新载入")
        self.assertEqual(self.agent.session_id, source)
        self.assertIn("审批期间的回复", self.win.log.toPlainText())
        self.assertEqual(self.win.prompt.toPlainText(), original)
        self.assertFalse(self.agent.last_turn_outcome.history_preserved)

    def test_conflict_at_second_approval_offers_copy_without_replaying_first_write(self):
        source = self.agent.session_id
        first = ToolCallRequest("first", "write_text_file", '{"path":"first.txt","content":"已完成"}')
        self._conflict_at_approval("写入两个文件", "另存本地副本", first)
        self.assertNotEqual(self.agent.session_id, source)
        self.assertEqual((self.workspace / "first.txt").read_text(encoding="utf-8"), "已完成")
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertNotIn("审批期间的回复", self.win.log.toPlainText())
        records = self.agent.last_turn_outcome.tool_records
        self.assertEqual([r.status for r in records], [
            ToolExecutionStatus.SUCCEEDED, ToolExecutionStatus.SKIPPED,
        ])
        self.assertEqual(
            [message["content"] for message in self.agent.history() if message["role"] == "tool"],
            [r.model_result for r in records],
        )

    def test_interrupted_prompt_and_new_draft_rotate_without_mixing(self):
        source = "失败的问题\n  示例"
        newer = "另一个问题\n\t尚未发送"
        self.fail_stream(source, newer)
        self.assertEqual(self.win.prompt.toPlainText(), newer)
        self.assertIn("其他草稿", self.win.status.text())
        self.win.sidebar.show()
        self.win.resize(730, 620)
        self.app.processEvents()
        label = self.win.status
        self.assertTrue(label.wordWrap())
        self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
        self.assertFalse(label.geometry().intersects(self.win.other_drafts.geometry()))
        self.assertFalse(self.win.close())
        self.assert_draft_question(source, newer)
        self.win.configure()
        self.edit.assert_not_called()
        self.win.sidebar.search.setText("保留搜索")
        with patch.object(self.agent, "load_session") as load:
            for expected in [source, newer]:
                self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 1")
                self.win.other_drafts.click()
                self.assertEqual(self.win.prompt.toPlainText(), expected)
            load.assert_not_called()
        self.assertEqual(self.win.sidebar.search.text(), "保留搜索")
        self.win.prompt.clear()
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), source)
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertEqual(len(self.model.requests), 1)

    def test_original_typed_again_is_not_duplicated(self):
        self.fail_stream("重复输入", "重复输入")
        self.assertEqual(self.win.prompt.toPlainText(), "重复输入")
        self.assertFalse(self.win.other_drafts.isVisible())

    def test_interrupted_source_keeps_indentation_distinct_from_next_draft(self):
        source = "    print(1)\n"
        self.fail_stream(source, "print(1)")
        self.assertTrue(self.win.other_drafts.isVisible())
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), source)
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "print(1)")

    def test_unreadable_session_keeps_all_drafts_and_does_not_block_other_sessions(self):
        first = self.agent.session_id
        self.fail_stream("原问题", "接着写")
        self.win.new_session()
        second = self.agent.session_id
        self.win.fill("第二个会话")
        path = next(self.win.directory.rglob(f"{first}.json"))
        original = path.read_bytes()
        path.write_text("{", encoding="utf-8")
        with self.assertLogs("deepseek_agent.memory.json_store", level="WARNING"):
            self.win.new_session()
        current = self.agent.session_id
        self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 3")
        with patch.object(self.win.sidebar, "_failure") as failure:
            self.win.other_drafts.click()
            failure.assert_called_once()
        self.assertEqual(self.agent.session_id, current)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 3")
        path.write_bytes(original)
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, second)
        self.assertEqual(self.win.prompt.toPlainText(), "第二个会话")
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, first)
        self.assertEqual(self.win.prompt.toPlainText(), "原问题")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "接着写")

    def test_delete_detects_peer_during_confirmation_and_reload_keeps_both_drafts(self):
        self.fail_stream("原文", "新草稿")
        source = self.agent.session_id
        path = next(self.win.directory.rglob(f"{source}.json"))
        peer = JsonSessionStore(path.parent)
        changed = peer.load(source)
        changed.messages.extend([
            {"role": "user", "content": "续写"},
            {"role": "assistant", "content": "其他窗口的回复"},
        ])
        deleted = Mock()
        self.win.sidebar.session_deleted.connect(deleted)

        def confirm(*_):
            peer.save(changed)
            return True

        with (
            patch("deepseek_agent.desktop.sidebar._confirm", side_effect=confirm) as question,
            patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box,
        ):
            dialog = box.return_value
            action, back = Mock(), Mock()
            dialog.addButton.side_effect = [action, back]
            dialog.clickedButton.return_value = action
            self.win.sidebar._delete_session(source, "会话", None)
            question.assert_called_once()
            dialog.exec.assert_called_once()
            dialog.setWindowTitle.assert_called_once_with("会话未删除")
            self.assertEqual(dialog.addButton.call_args_list[0].args[0], "重新载入")
            dialog.setDefaultButton.assert_called_once_with(back)
        deleted.assert_not_called()
        self.assertEqual(peer.list_sessions(), [changed])
        self.assertEqual(self.agent.session_id, source)
        self.assertIn("其他窗口的回复", self.win.log.toPlainText())
        self.assertEqual(self.win.prompt.toPlainText(), "新草稿")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "原文")
        with patch("deepseek_agent.desktop.sidebar._confirm", return_value=True) as question:
            self.win.sidebar._delete_session(source, "会话", None)
            question.assert_called_once()
        deleted.assert_called_once_with(source)
        self.assertNotEqual(self.agent.session_id, source)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())

    def test_delete_other_session_changed_during_confirmation_keeps_both_drafts(self):
        first = self.agent.session_id
        self.win.fill("甲的草稿")
        self.win.new_session()
        second = self.agent.session_id
        self.win.fill("乙的草稿")
        sidebar = self.win.sidebar
        deleted = Mock()
        sidebar.session_deleted.connect(deleted)
        peer = JsonSessionStore(next(self.win.directory.rglob(f"{first}.json")).parent)
        changed = peer.load(first)

        def confirm(*_):
            changed.messages.extend([
                {"role": "user", "content": "续写"},
                {"role": "assistant", "content": "甲的新回复"},
            ])
            peer.save(changed)
            return True

        with (
            patch("deepseek_agent.desktop.sidebar._confirm", side_effect=confirm) as question,
            patch.object(sidebar, "_failure") as failure,
            patch.object(sidebar, "refresh", wraps=sidebar.refresh) as refresh,
            patch.object(self.agent, "load_session") as load,
            patch.object(self.agent, "save_session_copy") as save_copy,
        ):
            sidebar._delete_session(first, "会话甲", None)
            question.assert_called_once()
            failure.assert_called_once()
            self.assertIn("会话未删除", str(failure.call_args.args[0]))
            refresh.assert_called_once()
            load.assert_not_called()
            save_copy.assert_not_called()
        deleted.assert_not_called()
        self.assertEqual(peer.load(first), changed)
        self.assertEqual(self.agent.session_id, second)
        self.assertEqual(self.win.prompt.toPlainText(), "乙的草稿")
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, first)
        self.assertIn("甲的新回复", self.win.log.toPlainText())
        self.assertEqual(self.win.prompt.toPlainText(), "甲的草稿")
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, second)
        with patch("deepseek_agent.desktop.sidebar._confirm", return_value=True) as question:
            sidebar._delete_session(first, "会话甲", None)
            question.assert_called_once()
        deleted.assert_called_once_with(first)
        self.assertEqual([s.id for s in peer.list_sessions()], [second])
        self.assertEqual(self.win.prompt.toPlainText(), "乙的草稿")
        self.assertFalse(self.win.other_drafts.isVisible())

    def test_delete_conflict_allows_return_or_copy_without_replaying_the_tool(self):
        source = self.agent.session_id
        path = next(self.win.directory.rglob(f"{source}.json"))
        peer = JsonSessionStore(path.parent)
        changed = peer.load(source)
        changed.messages.append({"role": "user", "content": "另一窗口的问题"})
        self.model.responses.append((ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'),))
        with self.assertRaises(SessionConflictError):
            self.agent.chat("计算", on_tool_result=lambda *_: peer.save(changed))
        self.win.reload()
        self.win.fill("待发送的下一条")
        history = self.agent.history()
        for accept in (False, True):
            with (
                patch("deepseek_agent.desktop.sidebar._confirm", return_value=True),
                patch("deepseek_agent.desktop.window.QMessageBox", wraps=QMessageBox) as box,
            ):
                dialog = box.return_value
                action, back = Mock(), Mock()
                dialog.addButton.side_effect = [action, back]
                dialog.clickedButton.return_value = action if accept else back
                self.win.sidebar._delete_session(source, "会话", None)
                self.assertEqual(dialog.addButton.call_args_list[0].args[0], "另存本地副本")
            self.assertEqual(peer.load(source), changed)
            self.assertEqual(self.agent.session_id != source, accept)
            self.assertEqual(self.agent.history(), history)
            self.assertEqual(self.win.prompt.toPlainText(), "待发送的下一条")
            self.assertEqual(len(self.model.requests), 1)
        self.assertEqual(peer.load(self.agent.session_id).messages[1:], history)

    def test_switch_while_confirming_delete_invalidates_the_action(self):
        source = self.agent.session_id

        def switch(*_):
            self.win.new_session()
            return True

        with patch("deepseek_agent.desktop.sidebar._confirm", side_effect=switch):
            self.win.sidebar._delete_session(source, "会话", None)
        self.assertNotEqual(self.agent.session_id, source)
        self.assertEqual({s.id for s in self.agent.list_sessions()}, {source, self.agent.session_id})

    def test_failed_delete_keeps_drafts_but_confirmed_delete_survives_refresh_error(self):
        self.fail_stream("原文", "新草稿")
        session = self.agent.session_id
        with (
            patch("deepseek_agent.desktop.sidebar._confirm", return_value=True),
            patch.object(self.win.sidebar, "_failure") as failure,
        ):
            with patch.object(self.agent, "delete_session", side_effect=OSError("只读")):
                self.win.sidebar._delete_session(session, "会话", None)
            self.assertEqual(self.win.prompt.toPlainText(), "新草稿")
            self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 1")
            with patch.object(self.agent, "list_sessions", side_effect=OSError("读取失败")):
                self.win.sidebar._delete_session(session, "会话", None)
        self.assertEqual(failure.call_count, 2)
        self.assertNotEqual(self.agent.session_id, session)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())

    def test_sidebar_reopens_latest_edit_but_draft_button_rotates_oldest_first(self):
        first = self.agent.session_id
        self.fail_stream("原问题", "正在编辑")
        self.win.new_session()
        second = self.agent.session_id
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 2")
        self.win.fill("第二个会话")
        self.win.sidebar.open_session(first)
        self.assertEqual(self.win.prompt.toPlainText(), "正在编辑")
        self.win.sidebar.open_session(second)
        self.assertEqual(self.win.prompt.toPlainText(), "第二个会话")
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, first)
        self.assertEqual(self.win.prompt.toPlainText(), "原问题")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "正在编辑")
        with patch("deepseek_agent.desktop.sidebar._confirm", return_value=True):
            self.win.sidebar._delete_session(first, "已删除", None)
        self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 1")
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, second)
        self.assertEqual(self.win.prompt.toPlainText(), "第二个会话")
        self.assertFalse(self.win.other_drafts.isVisible())

    def test_stop_with_new_draft_recovers_old_question_only_for_manual_edit(self):
        newer = self._start_turn_with_draft()
        self.win.submit.click()
        self.model.release.set()
        self.finish(RunStatus.CANCELLED)
        self.assertEqual(self.win.prompt.toPlainText(), newer)
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "继续工作")
        self.assertEqual(len(self.model.requests), 1)

    def test_thread_start_failure_leaves_prompt_and_window_usable(self):
        original = "  保存缩进\n第二行 "
        self.win.prompt.setPlainText(original)
        with patch.object(threading.Thread, "start", side_effect=RuntimeError("busy")):
            self.win.submit.click()
        self.assertIsNone(self.win.worker)
        self.assertFalse(self.win.timer.isActive())
        self.assertTrue(self.win.sidebar.isEnabled())
        self.assertEqual(self.win.prompt.toPlainText(), original)
        self.assertEqual(self.model.requests, [])
        self.assertFalse(self.win.log.streaming)
        self.assertIs(self.win.stack.currentWidget(), self.win.welcome)

    def test_recovery_during_exit_question_requires_consent_to_discard_new_draft(self):
        self.model.responses.append((
            TextDelta("前半段"), self.model.release, RetryableModelError("中断"),
        ))
        self.send("原问题里的私人信息")
        self.wait_for(lambda: "前半段" in self.win.log.toPlainText())

        def finish_before_answer(*args):
            if self.question.call_count == 1:
                self.model.release.set()
                self.finish(RunStatus.FAILED)
                self.errors.reset_mock()
                return True
            return False

        self.question.side_effect = finish_before_answer
        self.assertFalse(self.win.close())
        self.assertEqual(self.question.call_count, 2)
        self.assertIn("1 份", self.question.call_args.args[1])
        self.assertNotIn("私人信息", self.question.call_args.args[1])
        self.assertEqual(self.win.prompt.toPlainText(), "原问题里的私人信息")

    def test_interruption_after_tool_result_keeps_history_without_proposing_replay(self):
        self.model.responses.extend([
            (ToolCallRequest(id="calc", name="calculator", arguments='{"expression":"6*7"}'),),
            (TextDelta("计算中"), RetryableModelError("中断")),
        ])
        self.send("用工具计算")
        self.finish(RunStatus.FAILED)
        self.errors.assert_called_once()
        self.errors.reset_mock()
        self.assertTrue(self.agent.last_turn_outcome.history_preserved)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertIn("核对工具", self.win.status.text())
        self.assertIn(("calculator · 结果", "42", ""), self.win.log.details)
        self.assertEqual(len(self.model.requests), 2)

    def test_stop_keeps_priority_over_tool_progress_and_retains_reader_feedback(self):
        self.model.responses.append((TextDelta("已有回答"),))
        self.send("第一轮")
        self.finish()
        self.queue_tool_progress(ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'))
        self.win.submit.click()
        stopping = self.win.status.text()
        self.assertIn("正在停止", stopping)
        self.win.drain()
        self.assertEqual(self.win.status.text(), stopping)
        self.assertIn("工具请求　calculator", self.win.log.toPlainText())
        self.assertFalse(self.win.submit.isEnabled())
        self.win.configure()
        self.edit.assert_not_called()
        self.assertEqual(self.win.status.text(), stopping)
        self.win.search.setText("不会匹配的词")
        self.win.find_next()
        self.assertIn("没有找到", self.win.status.text())
        self.assertTrue(self.win.status.text().startswith("正在停止"))
        self.win.log.anchorClicked.emit(QUrl("copy:0"))
        self.clipboard.setText.assert_called_once_with("已有回答")
        self.assertIn("已复制", self.win.status.text())
        self.assertTrue(self.win.status.text().startswith("正在停止"))
        self.model.release.set()
        self.win.timer.start()
        self.finish(RunStatus.CANCELLED)
        self.assertTrue(self.win.status.text().startswith("已停止"))
        self.assertIn(("calculator · 结果", "42", ""), self.win.log.details)
        self.win.find_next()
        self.assertNotIn("正在停止", self.win.status.text())
        self.model.responses.append((TextDelta("新回复"),))
        self.send("下一轮")
        self.assertEqual(self.win.status.text(), "正在思考…")
        self.finish()
        self.assertEqual(self.win.status.text(), "已完成")

    def test_stop_after_worker_finished_keeps_actual_completed_result(self):
        self.model.responses.append((TextDelta("已经保存"),))
        self.send("完成任务")
        self.win.timer.stop()
        self.wait_for(lambda: not self.win.worker.is_alive())
        self.win.submit.click()
        self.win.drain()
        self.finish()
        self.assertEqual(self.win.status.text(), "已完成")
        self.assertIn("已经保存", self.win.log.toPlainText())

    def test_last_batch_waits_for_worker_to_exit_and_finalizes_only_once(self):
        queued = threading.Event()
        put = self.bridge.events.put

        def finish_late(item):
            put(item)
            if item[0] == "done":
                queued.set()
                self.model.release.wait(10)

        self.model.responses.append(tuple(TextDelta("段") for _ in range(257)))
        with (
            patch.object(self.bridge.events, "put", finish_late),
            patch.object(self.win.balance, "after_turn") as after_turn,
        ):
            self.send("分批接收")
            self.win.timer.stop()
            self.wait_for(queued.is_set)
            self.win.drain()
            self.assertEqual(self.win.log.toPlainText().count("段"), 256)
            self.win.drain()
            self.assertEqual(self.win.log.toPlainText().count("段"), 257)
            self.assertTrue(self.bridge.events.empty())
            self.assertTrue(self.win.is_busy())
            self.assertFalse(self.win.prepare_update())
            self.assertFalse(self.win.sidebar.isEnabled())
            after_turn.assert_not_called()
            self.model.release.set()
            self.win.worker.join(5)
            self.win.drain()
            self.win.drain()
            self.finish()
            self.assertFalse(self.win.is_busy())
            after_turn.assert_called_once_with(self.win.usage)
            self.assertEqual(len(self.model.requests), 1)

    def test_stop_before_queued_approval_denies_write_without_opening_a_dialog(self):
        request = ToolCallRequest(
            "write", "write_text_file", '{"path":"pending.txt","content":"待确认"}'
        )
        self.model.responses.append((request,))
        self.send("等待写入")
        self.win.timer.stop()
        self.wait_for(
            lambda: self.agent.run_status is RunStatus.WAITING_APPROVAL
            and self.bridge.events.qsize() >= 2
        )
        with patch.object(self.win, "show_dialog") as show:
            self.win.submit.click()
            self.win.timer.start()
            self.finish(RunStatus.CANCELLED)
            show.assert_not_called()
        self.assertIn("均未执行", self.win.status.text())
        self.assertFalse((self.workspace / "pending.txt").exists())
        self.assertEqual(len(self.model.requests), 1)

    def test_text_and_tool_in_one_event_batch_keep_original_order(self):
        self.model.responses.extend([
            (
                TextDelta("首先"), TextDelta("计算"),
                ToolCallRequest(id="calc-1", name="calculator", arguments='{"expression":"6*7"}'),
            ),
            (self.model.release, TextDelta("计算完毕"),),
        ])
        self.send("第一轮")
        # 等计算器完成再消费这批事件，避免依赖后台任务与定时器的调度顺序。
        self.win.timer.stop()
        self.wait_for(lambda: len(self.model.requests) == 2)
        self.win.drain()
        live = self.win.log.toPlainText()
        self.assertLess(live.index("首先计算"), live.index("calculator"))
        self.assertEqual(self.win.status.text(), "工具已返回，正在整理…")
        self.model.release.set()
        self.win.timer.start()
        self.finish()

    def _approve_write(self, action, *later, interrupted=False):
        raw = '{"path":"pending.txt","content":"临时文字"}'
        self.model.responses.extend([
            (ToolCallRequest(id="write-1", name="write_text_file", arguments=raw), *later),
            (TextDelta("收到决定"),),
        ])
        previews = []
        run = ApprovalDialog.exec

        def choose(dialog):
            previews.append(dialog.tabs.widget(0).toPlainText())
            QTimer.singleShot(0, getattr(dialog, f"{action}_button").click)
            return run(dialog)

        with patch.object(ApprovalDialog, "exec", choose):
            self.send("请在工作区写入 pending.txt")
            self.finish(RunStatus.CANCELLED if action == "stop" or interrupted else RunStatus.COMPLETED)
        self.assertEqual([json.loads(value) for value in previews], [json.loads(raw)])
        self.assertFalse((self.workspace / "pending.txt").exists())

    def test_deny_records_rejection_and_continues_the_turn(self):
        self._approve_write("deny")
        self.assertFalse(self.bridge.cancel.is_set())
        self.assertEqual(len(self.model.requests), 2)
        record, = self.agent.last_turn_outcome.tool_records
        self.assertEqual(record.status, ToolExecutionStatus.REJECTED)
        self.assertIn("已拒绝", self.win.log.toPlainText())
        self.assertIn("收到决定", self.win.log.toPlainText())

    def test_stop_at_approval_never_reenters_model(self):
        with patch.object(self.win.status, "setText", wraps=self.win.status.setText) as show:
            self._approve_write("stop")
        messages = [call.args[0] for call in show.call_args_list]
        self.assertIn("正在调用 write_text_file", messages)
        self.assertTrue(messages[-2].startswith("正在停止"))
        self.assertTrue(messages[-1].startswith("已停止"))
        self.assertTrue(self.bridge.cancel.is_set())
        self.assertEqual(len(self.model.requests), 1)
        self.assertNotIn("收到决定", self.win.log.toPlainText())
        self.assertTrue(self.agent.last_turn_outcome.history_preserved)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())

    def test_stop_at_approval_shows_rejected_and_skipped_separately(self):
        pending = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        self._approve_write("stop", pending)
        self.assertEqual(len(self.model.requests), 1)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())
        text = self.win.log.toPlainText()
        self.assertIn("write_text_file 已拒绝", text)
        self.assertIn("calculator 已跳过", text)
        self.assertIn("已拒绝 1", text)
        self.assertIn("已跳过 1", text)
        self.assertNotIn("已完成", text)
        self.assertIn("均未执行", self.win.status.text())
        self.assertIn(("calculator · 参数", pending.arguments, "json"), self.win.log.details)
        self.assertFalse(any(value == "42" for _, value, _ in self.win.log.details))
        original = self.agent.session_id
        self.win.new_session()
        self.assertNotIn("已跳过", self.win.log.toPlainText())
        self.assertNotIn("均未执行", self.win.status.text())
        self.win.sidebar.open_session(original)
        self.assertIn("已拒绝 1", self.win.log.toPlainText())
        self.assertIn("已跳过 1", self.win.log.toPlainText())
        self.assertEqual(len(self.model.requests), 1)

    def test_same_tool_result_in_another_session_does_not_inherit_the_last_badge(self):
        calc = ToolCallRequest("same", "calculator", '{"expression":"6*7"}')
        # 旧会话只有消息，没有本实例的执行记录。三次计算的调用 ID 和结果相同。
        imported = self.agent.session_id
        history = self.agent._conversation
        history.add_user("已有的计算")
        history.add_assistant_tool_calls([calc.as_message_dict()])
        history.add_tool_result("same", "calculator", "42")
        history.add_assistant("42")
        self.win.new_session()
        self.model.responses.extend([(calc,), (TextDelta("42"),)] * 2)
        first = self.agent.session_id
        self.send("第一份计算")
        self.finish()
        self.win.new_session()
        self.send("第二份计算")
        self.finish()
        self.assertIn("calculator 成功", self.win.log.toPlainText())
        self.win.sidebar.open_session(first)
        self.win.load_earlier()
        self.assertIn("第一份计算", self.win.log.toPlainText())
        self.assertIn(("calculator · 结果", "42", ""), self.win.log.details)
        self.assertIn("calculator 成功", self.win.log.toPlainText())
        self.win.sidebar.open_session(imported)
        self.assertIn("已有的计算", self.win.log.toPlainText())
        self.assertIn(("calculator · 结果", "42", ""), self.win.log.details)
        self.assertNotIn("calculator 成功", self.win.log.toPlainText())

    def test_interrupted_write_warning_and_partial_page_use_only_current_session(self):
        self.win.log.limit = 2
        pending = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        with patch.object(WriteTextFileTool, "execute", side_effect=KeyboardInterrupt) as write:
            self._approve_write("allow", pending, interrupted=True)
        write.assert_called_once()
        self.assertEqual(len(self.model.requests), 1)
        self.assertIn("可能已生效", self.win.status.text())
        self.assertIn("calculator 已跳过", self.win.log.toPlainText())
        self.assertIn("不要重复执行", self.win.log.toPlainText())
        self.assertNotIn("write_text_file", self.win.log.toPlainText())
        self.win.earlier.click()
        self.assertIn("write_text_file 待核对", self.win.log.toPlainText())
        self.assertIn("calculator 已跳过", self.win.log.toPlainText())
        self.assertIn("待核对 1", self.win.log.toPlainText())
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.win.new_session()
        self.assertNotIn("可能已生效", self.win.status.text())

    def test_tool_history_and_fenced_code_fullscreen_copy_restore_scroll(self):
        source = "def f():\n    return '" + "x" * 800 + "'"
        reply = "核算完毕\n\n~~~python\n" + source + "\n~~~\n\n" + "一段说明\n\n" * 35
        self.model.responses.extend([
            (ToolCallRequest(id="calc-1", name="calculator", arguments='{"expression":"6*7"}'),),
            (TextDelta(reply),),
        ])
        self.send("计算 6*7")
        self.finish()
        self.assertEqual(self.model.requests[-1]["content"], "42")
        self.assertIn("成功", self.win.log.toPlainText())
        details = self.win.log.details
        titles = [title for title, _, _ in details]
        arguments = details[titles.index("calculator · 参数")][1]
        self.assertEqual(json.loads(arguments), {"expression": "6*7"})
        bar = self.win.log.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        bar.setValue(bar.maximum() // 3)
        position = bar.value()
        opened = []
        run = DetailDialog.exec

        def view(dialog):
            opened.append((dialog.isFullScreen(), dialog.tabs.currentWidget().toPlainText()))
            QTimer.singleShot(0, dialog.reject)
            return run(dialog)

        with patch.object(DetailDialog, "exec", view):
            for title, expected in (
                ("calculator · 结果", "42"), ("python", source), ("助手回复", reply),
            ):
                index = titles.index(title)
                self.win.log.anchorClicked.emit(QUrl(f"view:{index}"))
                self.assertEqual(opened[-1], (True, expected))
                self.assertEqual(bar.value(), position)
                self.clipboard.reset_mock()
                self.win.log.anchorClicked.emit(QUrl(f"copy:{index}"))
                self.clipboard.setText.assert_called_once_with(expected)
        self.assertEqual(len(opened), 3)
        original = self.agent.session_id
        self.win.new_session()
        self.assertEqual(self.win.log.details, [])
        self.clipboard.reset_mock()
        self.win.log.anchorClicked.emit(QUrl("copy:0"))
        self.clipboard.setText.assert_not_called()
        self.win.sidebar.open_session(original)
        details = self.win.log.details
        self.assertIn(("calculator · 结果", "42", ""), details)
        self.assertIn(("calculator · 参数", arguments, "json"), details)

    def test_unsent_drafts_follow_sessions_and_block_settings(self):
        first = self.agent.session_id
        self.win.fill("甲的草稿")
        self.win.open_settings.click()
        self.edit.assert_not_called()
        self.win.new_session()
        second = self.agent.session_id
        self.assertNotEqual(first, second)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.win.open_settings.click()
        self.edit.assert_not_called()
        self.win.fill("乙的草稿")
        self.win.sidebar.open_session(first)
        self.assertEqual(self.win.prompt.toPlainText(), "甲的草稿")
        self.win.sidebar.open_session(second)
        self.assertEqual(self.win.prompt.toPlainText(), "乙的草稿")
        self.win.prompt.clear()
        self.win.sidebar.open_session(first)
        self.win.prompt.clear()
        self.win.sidebar.open_session(second)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.win.open_settings.click()
        self.edit.assert_called_once_with(self.win)

    def test_other_drafts_rotate_oldest_first_and_disappear_as_drafts_clear(self):
        button = self.win.other_drafts
        self.assertFalse(button.isVisible())
        drafts = []
        for text in ("  甲\n第二行\n", "乙\n\n保留空行", "丙\n\t保留缩进  "):
            if drafts:
                self.win.new_session()
            self.win.prompt.setPlainText(text)
            drafts.append((self.agent.session_id, text))

        for session_id, text in drafts:
            self.assertTrue(button.isVisible())
            self.assertEqual(button.text(), "其他草稿 · 2")
            button.click()
            self.assertEqual(self.agent.session_id, session_id)
            self.assertEqual(self.win.prompt.toPlainText(), text)

        self.win.prompt.clear()
        button.click()
        self.assertEqual(button.text(), "其他草稿 · 1")
        self.win.prompt.clear()
        button.click()
        self.assertEqual(self.win.prompt.toPlainText(), drafts[1][1])
        self.assertFalse(button.isVisible())
        self.win.prompt.clear()
        self.win.open_settings.click()
        self.edit.assert_called_once_with(self.win)

    def test_draft_navigation_reuses_unfiltered_sidebar_and_drops_deleted_sessions(self):
        first = self.agent.session_id
        self.win.fill("甲的草稿")
        with patch.object(self.agent, "list_sessions", wraps=self.agent.list_sessions) as scan:
            self.win.new_session()
            scan.assert_called_once_with(include_messages=False)
        second = self.agent.session_id
        self.win.fill("乙的草稿")
        self.win.sidebar.search.setText("不匹配的会话标题")
        self.win.reload()
        self.assertTrue(self.win.other_drafts.isVisible())
        with patch("deepseek_agent.desktop.sidebar._confirm", return_value=True):
            self.win.sidebar._delete_session(first, "会话甲", None)
            self.assertFalse(self.win.other_drafts.isVisible())
            self.assertEqual(self.win.prompt.toPlainText(), "乙的草稿")
            self.win.sidebar._delete_session(second, "会话乙", None)
        self.assertNotEqual(self.agent.session_id, second)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())
        self.win.open_settings.click()
        self.edit.assert_called_once_with(self.win)

    def test_sidebar_refresh_failure_after_switch_does_not_discard_draft(self):
        self.win.new_session()
        self.win.fill("新会话的草稿")
        with (
            patch.object(self.agent, "list_sessions", side_effect=OSError("读取失败")),
            patch.object(self.win.sidebar, "_failure") as failure,
        ):
            self.win.new_session()
            self.win.fill("下一份草稿")
            self.win.new_session()
        self.assertEqual(failure.call_count, 2)
        self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 2")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "新会话的草稿")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "下一份草稿")

    def test_other_drafts_failed_switch_preserves_filter_and_both_drafts(self):
        first = self.agent.session_id
        self.win.fill("甲\n原文")
        self.win.new_session()
        second = self.agent.session_id
        self.win.fill("乙\n原文")
        search = self.win.sidebar.search
        search.setText("没有会话匹配的筛选词")
        with (
            patch.object(self.agent, "load_session", side_effect=OSError("读取失败")) as load,
            patch.object(self.win.sidebar, "_failure") as failure,
        ):
            self.win.other_drafts.click()
        load.assert_called_once_with(first)
        failure.assert_called_once()
        self.assertEqual(search.text(), "没有会话匹配的筛选词")
        self.assertEqual(self.agent.session_id, second)
        self.assertEqual(self.win.prompt.toPlainText(), "乙\n原文")
        self.assertEqual(self.win.other_drafts.text(), "其他草稿 · 1")
        self.win.other_drafts.click()
        self.assertEqual(search.text(), "")
        self.assertEqual(self.agent.session_id, first)
        self.assertEqual(self.win.prompt.toPlainText(), "甲\n原文")
        self.win.other_drafts.click()
        self.assertEqual(self.agent.session_id, second)
        self.assertEqual(self.win.prompt.toPlainText(), "乙\n原文")

    def test_other_drafts_skip_whitespace_and_lock_until_turn_finishes(self):
        self.win.prompt.setPlainText(" \t\n　")
        self.win.new_session()
        self.win.fill("待继续的内容")
        button = self.win.other_drafts
        self.assertFalse(button.isVisible())
        self.win.new_session()
        current = self.agent.session_id
        self.assertTrue(button.isVisible())
        self.assertEqual(button.text(), "其他草稿 · 1")
        draft = self._start_turn_with_draft()
        self.assertFalse(button.isEnabled())
        button.click()
        self.assertEqual(self.agent.session_id, current)
        self.assertEqual(self.win.prompt.toPlainText(), draft)
        self.model.release.set()
        self.finish()
        self.assertTrue(button.isEnabled())
        button.click()
        self.assertEqual(self.win.prompt.toPlainText(), "待继续的内容")

    def assert_draft_question(self, *drafts):
        self.question.assert_called_once()
        title, text, action = self.question.call_args.args
        self.assertEqual(action, "丢弃草稿并退出")
        self.assertIn("草稿", text)
        self.assertRegex(text, rf"(?<!\d){len(drafts)}(?!\d)")
        for draft in drafts:
            self.assertNotIn(draft, title + text)

    def test_closing_with_current_draft_can_be_declined_then_confirmed(self):
        draft = "尚未发送的地址甲"
        self.win.fill(draft)
        self.assertFalse(self.win.close())
        self.assert_draft_question(draft)
        self.assertTrue(self.win.isVisible())
        self.assertEqual(self.win.prompt.toPlainText(), draft)

        self.question.reset_mock()
        self.question.return_value = True
        with patch.object(self.agent, "save_session", wraps=self.agent.save_session) as save:
            self.assertTrue(self.win.close())
            save.assert_called_once_with()
        self.assert_draft_question(draft)
        self.assertFalse(self.win.isVisible())

    def test_closing_counts_hidden_and_current_drafts_and_keeps_both_on_refusal(self):
        first = self.agent.session_id
        hidden, current = "仅在甲会话的住址", "仅在乙会话的电话"
        self.win.fill(hidden)
        self.win.new_session()
        second = self.agent.session_id
        self.assertFalse(self.win.close())
        self.assert_draft_question(hidden)

        self.question.reset_mock()
        self.win.fill(current)
        self.assertFalse(self.win.close())
        self.assert_draft_question(hidden, current)
        self.assertTrue(self.win.isVisible())
        self.assertEqual(self.win.prompt.toPlainText(), current)
        self.win.sidebar.open_session(first)
        self.assertEqual(self.win.prompt.toPlainText(), hidden)
        self.win.sidebar.open_session(second)
        self.assertEqual(self.win.prompt.toPlainText(), current)

    def test_closing_without_drafts_skips_confirmation(self):
        self.assertTrue(self.win.close())
        self.question.assert_not_called()

    def test_closing_idle_window_keeps_reply_from_another_instance_after_restart(self):
        self.model.responses.append((TextDelta("初稿"),))
        self.send("整理材料")
        self.finish()
        settings = self.win.profile.settings(self.win.directory)
        other_model = ScriptedModel()
        other_model.responses.append((TextDelta("定稿"),))
        other = Agent(settings, model=other_model)
        self.assertEqual(other.session_id, self.agent.session_id)
        other.chat("补充说明")

        self.assertTrue(self.win.close())
        reopened = Agent(settings, model=ScriptedModel())
        self.assertEqual(reopened.session_id, other.session_id)
        self.assertEqual(reopened.history(), other.history())

    def test_closing_ignores_whitespace_in_current_and_other_sessions(self):
        self.win.prompt.setPlainText("  \t\n")
        self.win.new_session()
        self.win.prompt.setPlainText("\n　 ")
        self.win.open_settings.click()
        self.edit.assert_called_once_with(self.win)
        self.assertTrue(self.win.close())
        self.question.assert_not_called()

    def _start_turn_with_draft(self):
        self.model.responses.append((TextDelta("运行中"), self.model.release, TextDelta("完成")))
        self.send("继续工作")
        self.wait_for(lambda: "运行中" in self.win.log.toPlainText())
        draft = "下条消息中的私人信息"
        self.win.fill(draft)
        return draft

    def test_declining_exit_during_turn_does_not_stop_or_discard_draft(self):
        draft = self._start_turn_with_draft()
        self.assertFalse(self.win.close())
        self.assert_draft_question(draft)
        self.assertIn("停止", self.question.call_args.args[1])
        self.assertFalse(self.bridge.cancel.is_set())
        self.model.release.set()
        self.finish()
        self.assertTrue(self.win.isVisible())
        self.assertEqual(self.win.prompt.toPlainText(), draft)
        self.question.assert_called_once()

    def test_confirmed_exit_stops_turn_then_closes_without_a_second_question(self):
        hidden = "未发送的联系方式"
        self.win.fill(hidden)
        self.win.new_session()
        current = self._start_turn_with_draft()
        self.question.return_value = True
        self.assertFalse(self.win.close())
        self.assert_draft_question(hidden, current)
        self.assertTrue(self.bridge.cancel.is_set())
        self.assertTrue(self.win.prompt.isReadOnly())
        self.assertFalse(self.win.close())
        self.model.release.set()
        self.finish(RunStatus.CANCELLED)
        self.assertFalse(self.win.isVisible())
        self.question.assert_called_once()

    def test_turn_finishing_inside_exit_question_does_not_leave_window_waiting(self):
        draft = self._start_turn_with_draft()

        def finish_before_answer(*args, **kwargs):
            self.model.release.set()
            self.finish()
            return True

        self.question.side_effect = finish_before_answer
        self.assertTrue(self.win.close())
        self.assert_draft_question(draft)
        self.assertFalse(self.bridge.cancel.is_set())
        self.assertFalse(self.win.isVisible())

    def test_save_error_after_stopping_keeps_draft_editable_and_rearms_confirmation(self):
        draft = self._start_turn_with_draft()
        self.confirm_exit_and_wait_for_worker()
        with patch.object(self.agent, "save_session", side_effect=OSError("disk full")):
            self.win.drain()
        self.warning.assert_called_once()
        self.warning.reset_mock()
        self.assertTrue(self.win.isVisible())
        self.assertFalse(self.win.prompt.isReadOnly())
        self.assertEqual(self.win.prompt.toPlainText(), draft)
        self.assertTrue(self.win.other_drafts.isVisible())
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), "继续工作")
        self.win.other_drafts.click()
        self.assertEqual(self.win.prompt.toPlainText(), draft)
        self.assertEqual(len(self.model.requests), 1)
        self.question.reset_mock()
        self.question.return_value = False
        self.assertFalse(self.win.close())
        self.assert_draft_question(draft, "继续工作")

    def test_failed_exit_after_tool_keeps_result_without_a_replay_draft(self):
        self.queue_tool_progress(ToolCallRequest("calc", "calculator", '{"expression":"6*7"}'))
        self.confirm_exit_and_wait_for_worker()
        with patch.object(self.agent, "save_session", side_effect=OSError("disk full")):
            self.win.drain()
        self.warning.assert_called_once()
        self.warning.reset_mock()
        self.finish(RunStatus.CANCELLED)
        self.assertTrue(self.win.isVisible())
        self.assertTrue(self.agent.last_turn_outcome.history_preserved)
        self.assertIn(("calculator · 结果", "42", ""), self.win.log.details)
        self.assertEqual(self.win.prompt.toPlainText(), "")
        self.assertFalse(self.win.other_drafts.isVisible())
        self.assertEqual(len(self.model.requests), 2)

    def test_running_without_draft_still_requires_stop_confirmation(self):
        self._start_turn_with_draft()
        self.win.prompt.clear()
        self.assertFalse(self.win.close())
        self.question.assert_called_once()
        _, message, action = self.question.call_args.args
        self.assertNotIn("草稿", message)
        self.assertEqual(action, "停止并退出")
        self.assertFalse(self.bridge.cancel.is_set())
        self.model.release.set()
        self.finish()

    def test_paging_search_wraparound_and_turn_navigation(self):
        self.win.log.page_size = 4
        for index in range(3):
            self.model.responses.append((TextDelta(f"匹配词 {index}"),))
            self.agent.chat(f"问题 {index}")
        self.win.reload()
        self.assertTrue(self.win.earlier.isVisible())
        self.assertNotIn("问题 0", self.win.log.toPlainText())
        self.win.find_text()
        self.win.search.setText("问题 0")
        self.win.find_next()
        self.assertIn("没有找到", self.win.status.text())
        self.win.earlier.click()
        self.assertFalse(self.win.earlier.isVisible())
        self.win.find_next()
        self.assertEqual(self.win.log.textCursor().selectedText(), "问题 0")
        self.win.search.setText("匹配词")
        self.win.find_next()
        first = self.win.log.textCursor().position()
        self.win.find_next(True)
        last = self.win.log.textCursor().position()
        self.assertGreater(last, first)
        self.win.find_next()
        self.assertEqual(self.win.log.textCursor().position(), first)
        self.win.log.go_turn(1)
        self.assertEqual(self.win.log.textCursor().position(), self.win.log.turns[1])
        self.win.log.go_turn(-1)
        self.assertEqual(self.win.log.textCursor().position(), self.win.log.turns[0])

    def test_page_starting_inside_tool_group_keeps_matching_arguments(self):
        self.model.responses.extend([
            (
                ToolCallRequest(id="calc-1", name="calculator", arguments='{"expression":"6*7"}'),
                ToolCallRequest(id="calc-2", name="calculator", arguments='{"expression":"2*9"}'),
            ),
            (TextDelta("计算完毕"),),
            (TextDelta("下一轮"),),
        ])
        self.agent.chat("分别计算两个表达式")
        self.agent.chat("继续")
        self.win.log.page_size = 4
        self.win.reload()
        self.assertEqual(self.win.log.start, 3)
        self.assertNotIn("分别计算", self.win.log.toPlainText())

        def tools():
            return [
                (title, json.loads(text)) for title, text, _ in self.win.log.details
                if title.startswith("calculator")
            ]

        first = [("calculator · 结果", 42), ("calculator · 参数", {"expression": "6*7"})]
        second = [("calculator · 结果", 18), ("calculator · 参数", {"expression": "2*9"})]
        self.assertEqual(tools(), second)
        self.win.earlier.click()
        self.assertEqual(self.win.log.start, 0)
        self.assertEqual(tools(), first + second)

    def test_escape_from_restored_fullscreen_and_search(self):
        self.win.showFullScreen()
        self.win.find_text()
        self.win.escape()
        self.assertFalse(self.win.search.isVisible())
        self.assertTrue(self.win.isFullScreen())
        self.win.escape()
        self.assertFalse(self.win.isFullScreen())
        self.win.showMaximized()
        self.win.fullscreen()
        self.assertTrue(self.win.isFullScreen())
        self.win.escape()
        self.assertTrue(self.win.isMaximized())
