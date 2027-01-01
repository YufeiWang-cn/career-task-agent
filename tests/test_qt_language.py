"""Language switching in real offscreen Qt forms and the desktop workspace."""

from test_qt_window import TextDelta, WorkspaceCase

from PySide6.QtCore import QEvent
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QAbstractButton, QDialog, QLabel

from deepseek_agent.desktop.settings import SettingsDialog
from deepseek_agent.i18n import get_language, load_language, set_language


class WorkspaceLanguageTests(WorkspaceCase):
    mode = "career"
    developer = True

    def setUp(self):
        self.addCleanup(set_language, get_language(), persist=False)
        super().setUp()

    def check_controls(self, host, language_button):
        self.app.processEvents()
        self.assertFalse(host.grab().isNull())
        paths = []
        for control in host.findChildren(QAbstractButton) + host.findChildren(QLabel):
            if control is language_button or not control.isVisibleTo(host):
                continue
            # 工作区为用户命名，目录及完整路径都必须逐字保留，包括中文父目录。
            if host is self.win and isinstance(control, QLabel) and control.text() == self.workspace.name:
                paths.append(control.toolTip())
                continue
            self.assertNotRegex(control.text(), r"[一-鿿]")
            self.assertNotRegex(control.toolTip(), r"[一-鿿]")
            if isinstance(control, QAbstractButton) and control.text():
                self.assertGreaterEqual(control.width(), control.minimumSizeHint().width(),
                                        control.text())
        if host is self.win:
            self.assertEqual(paths, [str(self.workspace)])

    def test_about_explains_the_switch_in_each_language(self):
        for caption, position, target, welcome in (
            ("关于", "工作台右下角", "切换到英文", "右下角可切换至 English"),
            ("About", "bottom right", "Switch to Simplified Chinese", "Switch to Chinese"),
        ):
            self.app.processEvents()
            self.assertTrue(any(
                welcome in label.text() and label.isVisible()
                for label in self.win.welcome.findChildren(QLabel)
            ))
            button = next(
                b for b in self.win.findChildren(QAbstractButton)
                if b.isVisible() and b.text() == caption
            )
            button.click()
            self.app.processEvents()
            dialog = next(d for d in self.win.findChildren(QDialog) if d.isVisible())
            hint = next(label for label in dialog.findChildren(QLabel) if position in label.text())
            self.assertIn("English", hint.text())
            self.assertTrue(hint.wordWrap())
            self.assertIn(target, self.win.language_button.toolTip())
            dialog.reject()
            self.win.language_button.click()
        self.assertEqual(load_language(self.win.directory), "zh")
        self.assertFalse(self.model.requests)

    def test_first_run_keeps_unsaved_inputs_in_both_languages(self):
        dialog = SettingsDialog(None, self.win.profile, "0.3.0", lambda: None)
        self.addCleanup(dialog.deleteLater)
        dialog.directory = self.win.directory
        dialog.key.setText("mock-key")
        dialog.folder.setText(" D:/测试 文件夹 ")
        dialog.instructions.setPlainText(" 保留原文 {0} ")
        dialog.general.setChecked(True)
        dialog.tools.setCurrentIndex(1)
        dialog.show()
        dialog.language_button.click()
        self.assertEqual(load_language(self.win.directory), "en")
        self.assertEqual(dialog.save.text(), "Open workspace")
        for width in (410, 620):
            dialog.resize(width, 535)
            self.check_controls(dialog, dialog.language_button)
        dialog.language_button.click()
        self.assertEqual(load_language(self.win.directory), "zh")
        self.assertEqual(dialog.key.text(), "mock-key")
        self.assertEqual(dialog.folder.text(), " D:/测试 文件夹 ")
        self.assertEqual(dialog.instructions.toPlainText(), " 保留原文 {0} ")
        self.assertEqual(dialog.tools.currentIndex(), 1)
        self.assertTrue(dialog.general.isChecked())
        dialog.reject()

    def test_english_workspace_preserves_mixed_language_input_and_response(self):
        self.win.language_button.click()
        original = "请用中文回答。Keep {0} exactly as is."
        reply = "已接受 · original {0}"
        self.model.responses.append((TextDelta(reply),))
        self.send(original)
        self.finish()
        self.assertEqual(self.model.requests[-1]["content"], original)
        self.assertIn(reply, self.win.log.toPlainText())
        self.assertIn("CareerTask", self.win.log.toPlainText())
        self.win.language_button.click()
        self.assertIn(reply, self.win.log.toPlainText())
        self.assertIn(original, self.win.log.toPlainText())
        self.assertEqual(len(self.model.requests), 1)

    def test_rebuilt_workspace_uses_new_editor_for_selection_shortcuts_and_draft_rotation(self):
        window = self.win
        original = "  正在编辑 Draft  "
        window.prompt.setPlainText(original)
        cursor = window.prompt.textCursor()
        cursor.setPosition(9)
        cursor.setPosition(2, QTextCursor.MoveMode.KeepAnchor)
        window.prompt.setTextCursor(cursor)
        window.drafts.store(window.current_id, "另一份草稿")
        focus = next(s for s in window.shortcuts if s.key().toString() == "Ctrl+L")
        timer = window.timer
        for language in ("en", "zh"):
            old = window.split
            deleted = []
            window.prompt.destroyed.connect(lambda: deleted.append(True))
            window.language_button.click()
            self.app.sendPostedEvents(old, QEvent.Type.DeferredDelete)
            self.app.processEvents()
            self.assertEqual(deleted, [True])
            self.assertEqual(get_language(), language)
            self.assertIs(window.timer, timer)
            restored = window.prompt.textCursor()
            self.assertEqual((restored.anchor(), restored.position()), (9, 2))
            window.find_text()
            self.assertTrue(window.search.hasFocus())
            focus.activated.emit()
            self.assertTrue(window.prompt.hasFocus())
        window.other_drafts.click()
        self.assertEqual(window.prompt.toPlainText(), "另一份草稿")
        window.other_drafts.click()
        self.assertEqual(window.prompt.toPlainText(), original)
        self.assertFalse(self.model.requests)

    def test_switch_keeps_active_and_queued_drafts_without_model_calls(self):
        window = self.win
        window.prompt.setPlainText("  已接受 {0}\nunchanged ")
        window.sidebar.search.setText("abc")
        window.drafts.store(window.current_id, "求职报告")
        draft_queue = window.drafts
        agent = window.agent
        window.language_button.click()
        self.assertEqual(get_language(), "en")
        self.assertEqual(window.submit.text(), "Send   ↗")
        self.assertEqual(window.sidebar.search.text(), "abc")
        self.assertEqual(window.prompt.toPlainText(), "  已接受 {0}\nunchanged ")
        self.assertIs(window.drafts, draft_queue)
        self.assertIs(window.agent, agent)
        self.assertEqual(window.drafts.count(), 1)
        for width in (850, 1190):
            window.resize(width, 680)
            self.check_controls(window, window.language_button)
        window.lock(True)
        self.assertFalse(window.language_button.isEnabled())
        window.lock(False)
        window.language_button.click()
        self.assertEqual(window.submit.text(), "发送   ↗")
        self.assertEqual(window.prompt.toPlainText(), "  已接受 {0}\nunchanged ")
        self.assertEqual(window.drafts.count(), 1)
        self.assertFalse(self.model.requests)
