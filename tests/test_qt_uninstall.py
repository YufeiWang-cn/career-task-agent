"""Offscreen interaction tests. No application, OS package or user data is removed."""

import plistlib
import sys
from pathlib import Path
from unittest.mock import Mock, patch

from test_qt_window import WorkspaceCase
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton

from deepseek_agent.desktop import removal, uninstall
from deepseek_agent.desktop.settings import SettingsDialog
from deepseek_agent.desktop.updates import about
from deepseek_agent.i18n import using_language


def button(window, caption):
    return next(b for b in window.findChildren(QPushButton) if b.text() == caption and b.isVisible())


class QtUninstallTests(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.started = Mock()
        self._patch(patch.object(uninstall._RemovalProgress, "run", lambda _, *args: self.started(*args)))
        self.quit = Mock()
        self._patch(patch.object(QApplication, "quit", lambda: self.quit()))
        self.tools = self._patch(patch.object(uninstall, "package_tools_available", return_value=True))
        self._patch(patch("deepseek_agent.desktop.settings.installed_target", return_value=Path("test")))
        self._patch(patch("deepseek_agent.desktop.updates.installed_target", return_value=Path("test")))

    def test_bilingual_options_default_to_keep_and_cancel(self):
        for system, ready in (("darwin", True), ("linux", True), ("linux", False)):
            self.tools.return_value = ready
            for language in ("zh", "en"):
                with (
                    self.subTest(system=system, language=language, ready=ready),
                    patch.object(sys, "platform", system), using_language(language),
                ):
                    dialog = uninstall.UninstallDialog(self.win)
                    self.addCleanup(dialog.deleteLater)
                    dialog.show()
                    self.app.processEvents()
                    self.assertFalse(dialog.choice.isChecked())
                    self.assertTrue(button(dialog, "取消" if language == "zh" else "Cancel").isDefault())
                    self.assertFalse(dialog.confirm.autoDefault())
                    self.assertEqual(dialog.confirm.isEnabled(), ready)
                    self.assertEqual(dialog.choice.isEnabled(), ready)
                    self.assertGreaterEqual(dialog.choice.width(), dialog.choice.minimumSizeHint().width())
                    for label in dialog.findChildren(QLabel):
                        self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
                    labels = " ".join(label.text() for label in dialog.findChildren(QLabel))
                    self.assertIn("CareerTask.app" if system == "darwin" else "career-task-agent", labels)
                    if language == "en":
                        self.assertNotRegex(labels + dialog.choice.text() + dialog.confirm.text(), "[一-鿿]")
                    dialog.reject()
        self.started.assert_not_called()

    def stage(self, *, select, accept):
        def answer():
            dialog = self.app.activeModalWidget()
            dialog.choice.setChecked(select)
            if accept:
                dialog.confirm.click()
            else:
                dialog.reject()

        QTimer.singleShot(0, answer)

    def test_startup_needs_no_key_cancel_then_reopen_keeps_settings(self):
        dialog = SettingsDialog(None, self.win.profile, "0.3.0", lambda: None)
        self.addCleanup(dialog.deleteLater)
        dialog.directory = self.win.directory
        dialog.show()
        self.stage(select=True, accept=False)
        button(dialog, "卸载选项").click()
        self.assertTrue(dialog.isVisible())
        self.started.assert_not_called()
        self.stage(select=False, accept=True)
        button(dialog, "卸载选项").click()
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        self.started.assert_called_once_with(self.win.directory, "0.3.0", False)

    def test_about_draft_veto_and_later_explicit_consent(self):
        self.win.prompt.setPlainText("keep this draft")
        previous = QApplication.quitOnLastWindowClosed()
        for accept in (False, True):
            self.question.return_value = accept
            about(self.win, "1.2.3", self.win.directory)
            self.stage(select=True, accept=True)
            button(self.win, "卸载选项").click()
            self.assertEqual(previous, QApplication.quitOnLastWindowClosed())
            if not accept:
                self.assertTrue(self.win.isVisible())
                self.assertEqual(self.win.prompt.toPlainText(), "keep this draft")
                self.started.assert_not_called()
                self.quit.assert_not_called()
        self.started.assert_called_once_with(self.win.directory, "1.2.3", True)
        self.assertFalse(self.win.isVisible())

    def test_about_while_busy_blocks_removal(self):
        about(self.win, "1.2.3", self.win.directory, is_busy=lambda: True)
        self.assertFalse(button(self.win, "卸载选项").isEnabled())

    def test_progress_waits_for_system_result_and_shows_all_outcomes(self):
        for result in removal.Removal:
            progress = uninstall._RemovalProgress()
            self.addCleanup(progress.deleteLater)
            progress.timer.start(5000)
            progress.show()
            progress.reject()
            self.assertTrue(progress.isVisible())
            with patch.object(uninstall, "uninstall", return_value=result) as operation:
                uninstall._run(self.win.directory, "1.2.3", True, progress.results)
                operation.assert_called_once_with(self.win.directory, "1.2.3", clear=True)
            progress._poll()
            self.app.processEvents()
            self.assertGreaterEqual(progress.status.height(), progress.status.heightForWidth(progress.status.width()))
            self.assertFalse(progress.timer.isActive())
            self.assertNotIn("正在等待", progress.status.text())
            self.assertEqual("已清除" in progress.status.text(), result == removal.Removal.CLEARED)
            progress.done_button.click()

    def test_mac_only_uses_trash_for_matching_bundle(self):
        contents = self.workspace / "Contents"
        contents.mkdir()
        info = dict(CFBundleIdentifier=removal._BUNDLE_ID,
                    CFBundleExecutable="CareerTask", CFBundleShortVersionString="1.2.3")
        with patch("PySide6.QtCore.QFile") as file:
            (contents / "Info.plist").write_bytes(plistlib.dumps(info))
            self.assertFalse(removal._remove_mac(self.workspace, "2.0.0"))
            file.assert_not_called()
            file.return_value.moveToTrash.return_value = False
            self.assertFalse(removal._remove_mac(self.workspace, "1.2.3"))
            file.return_value.moveToTrash.return_value = True
            self.assertTrue(removal._remove_mac(self.workspace, "1.2.3"))
            self.assertEqual(file.return_value.moveToTrash.call_count, 2)
