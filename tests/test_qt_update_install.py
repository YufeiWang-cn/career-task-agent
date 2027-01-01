"""更新交接的离屏测试。网络、安装程序、浏览器和应用退出均使用替身。"""

import hashlib
import importlib.util
import os
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, call, mock_open, patch

from _path_setup import add_src_to_path

add_src_to_path()
if importlib.util.find_spec("PySide6") is None:
    raise unittest.SkipTest("未安装桌面版可选依赖 PySide6")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
from shiboken6 import isValid

from deepseek_agent.desktop import update_install, updates
from deepseek_agent.desktop import app as desktop_app
from deepseek_agent.desktop_profile import DesktopProfile
from deepseek_agent.i18n import using_language
from deepseek_agent.updates import LATEST_RELEASE_PAGE, InstallerAsset, UpdateChanged, UpdateInfo

from test_qt_window import WorkspaceCase


_NAME = "CareerTask-Setup-1.2.3.exe"
_PAYLOAD = b"offline test fixture, not an executable"
_DIGEST = hashlib.sha256(_PAYLOAD).hexdigest()
_RELEASE = UpdateInfo(
    "1.2.3", "https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v1.2.3",
    (InstallerAsset(_NAME, "https://example.invalid/app", len(_PAYLOAD), _DIGEST),
     InstallerAsset(_NAME + ".sha256", "https://example.invalid/checksum", 96, "a" * 64)),
)


class SystemInstallerTests(unittest.TestCase):
    def test_only_the_registered_windows_copy_can_update(self):
        executable = Path.cwd() / "App" / "CareerTask.exe"
        with (
            patch("sys.platform", "win32"), patch("sys.executable", str(executable)),
            patch("sys.frozen", True, create=True),
            patch.object(update_install, "_windows_registration") as registry,
        ):
            registry.return_value = str(executable.parent), "1.0.0"
            self.assertTrue(update_install.supports_install("1.0.0"))
            self.assertFalse(update_install.supports_install("1.1.0"))
            registry.return_value = str(executable.parent.parent), "1.0.0"
            self.assertFalse(update_install.supports_install("1.0.0"))
            registry.side_effect = OSError
            self.assertFalse(update_install.supports_install("1.0.0"))

    def test_windows_handoff_preserves_origin_and_system_prompts(self):
        path = Path.cwd() / "App with spaces" / _NAME
        for language, installer in (("zh", "zhcn"), ("en", "en")):
            with (
                self.subTest(language=language), using_language(language),
                patch("sys.platform", "win32"), patch("builtins.open", mock_open()) as stream,
                patch.object(os, "startfile", create=True) as start,
            ):
                self.assertTrue(update_install.launch_installer(path))
                stream.assert_called_once_with(str(path) + ":Zone.Identifier", "w", encoding="ascii")
                stream().write.assert_called_once_with("[ZoneTransfer]\nZoneId=3\n")
                start.assert_called_once_with(
                    str(path), "open",
                    f"/SILENT /NORESTART /NOCLOSEAPPLICATIONS /CAREERTASKUPDATE=1 /LANG={installer}",
                    str(path.parent),
                )

    def test_mac_and_linux_open_the_local_package_in_the_system_handler(self):
        for platform, filename in (("darwin", "mac.dmg"), ("linux", "linux.deb")):
            path = Path.cwd() / "folder with spaces" / filename
            with (
                patch("sys.platform", platform),
                patch.object(updates.QDesktopServices, "openUrl", return_value=True) as launch,
            ):
                self.assertTrue(update_install.launch_installer(path))
                url, = launch.call_args.args
                self.assertTrue(url.isLocalFile())
                self.assertEqual(Path(url.toLocalFile()), path)


class UpdateWorkspaceTests(WorkspaceCase):
    def test_sidebar_uses_the_draft_confirmation_and_keeps_unsent_text(self):
        self.win.prompt.setPlainText("unsubmitted draft")
        with patch("deepseek_agent.desktop.window.check_updates") as check:
            self.win.sidebar.update_requested.emit()
        check.assert_called_once()
        self.assertFalse(check.call_args.kwargs["busy"]())
        self.assertFalse(check.call_args.kwargs["leave"]())
        self.question.assert_called_once()
        self.assertEqual(self.win.prompt.toPlainText(), "unsubmitted draft")
        self.assertTrue(self.win.isVisible())

    def test_save_failure_stops_handoff_and_keeps_the_workspace(self):
        with patch.object(self.agent, "save_session", side_effect=OSError):
            self.assertFalse(self.win.prepare_update())
        self.warning.assert_called_once()
        self.warning.reset_mock()
        self.assertTrue(self.win.isVisible())

    def test_startup_checks_unsaved_settings_even_after_a_failed_save(self):
        profile = DesktopProfile(self.workspace)
        controller = desktop_app.Application(self.workspace)
        with (
            patch.object(desktop_app, "check_updates") as check,
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No) as ask,
        ):
            def edit(dialog):
                dialog.check.click()
                leave = check.call_args.kwargs["leave"]
                self.assertTrue(leave())
                dialog.key.setText("test-only")
                self.assertFalse(leave())
                self.assertEqual(dialog.key.text(), "test-only")
                dialog.key.clear()
                dialog.profile = DesktopProfile(self.workspace, key="test-only")
                self.assertFalse(leave())
                self.assertEqual(ask.call_count, 2)
                self.assertEqual(ask.call_args.args[-1], QMessageBox.StandardButton.No)
                return desktop_app.QDialog.DialogCode.Rejected

            with patch.object(desktop_app.SettingsDialog, "exec", edit):
                self.assertFalse(controller.configure(profile, None))


class QtInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("仅允许 Qt 离屏测试")

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.file = root / "CareerTask-update-test" / _NAME
        self.parent = QWidget()
        self.busy = Mock(return_value=False)
        self.events = Mock()
        self.events.leave.return_value = True
        self.previous = self.app.quitOnLastWindowClosed()
        stack.callback(self.app.setQuitOnLastWindowClosed, self.previous)
        stack.enter_context(patch.object(updates, "supports_install", return_value=True))
        stack.enter_context(patch.object(updates, "check_update", return_value=_RELEASE))
        self.browser = stack.enter_context(patch.object(updates.QDesktopServices, "openUrl"))
        self.download = stack.enter_context(patch.object(
            update_install, "download_installer", side_effect=self._download,
        ))
        self.events.launch.return_value = True
        stack.enter_context(patch.object(update_install, "launch_installer", self.events.launch))
        stack.enter_context(patch.object(update_install.QApplication, "exit", self.events.quit))
        self.warning = stack.enter_context(patch.object(QMessageBox, "warning"))
        self.gate = threading.Event()
        self.worker = None
        self.cancelled = None
        self.addCleanup(self._finish)

    def _finish(self):
        for dialog in self.parent.findChildren(updates._UpdateDialog):
            if dialog.isVisible():
                dialog.reject()
        self.gate.set()
        if self.worker is not None and self.worker is not threading.current_thread():
            self.worker.join(timeout=3)
            self.assertFalse(self.worker.is_alive())
        self.parent.close()
        self.parent.deleteLater()
        self.app.sendPostedEvents(self.parent, QEvent.Type.DeferredDelete)
        self.browser.assert_not_called()
        self.assertEqual(self.app.quitOnLastWindowClosed(), self.previous)

    def _download(self, info, *, progress, cancelled):
        self.worker = threading.current_thread()
        self.cancelled = cancelled
        progress(1, 2)
        if not self.gate.wait(5):
            raise TimeoutError("Download fixture was not released")
        # Simulate a worker which has already passed its last cancellation check.
        self.file.parent.mkdir()
        self.file.write_bytes(_PAYLOAD)
        progress(2, 2)
        return update_install.VerifiedInstaller(self.file, _DIGEST)

    def wait(self, ready):
        deadline = time.monotonic() + 4
        while not ready() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(ready(), "未收到预期的界面事件")

    def open(self):
        updates.check_updates(self.parent, "1.0.0", leave=self.events.leave, busy=self.busy)
        dialogs = self.parent.findChildren(updates._UpdateDialog)
        dialog, = [item for item in dialogs if item.isVisible()]
        self.wait(lambda: not dialog.timer.isActive())
        return dialog

    def start_download(self):
        dialog = self.open()
        dialog.install.click()
        self.wait(lambda: dialog.progress.isVisible() and 0 < dialog.progress.value()
                  < dialog.progress.maximum())
        self.assertTrue(dialog.timer.isActive())
        self.assertFalse(dialog.install.isEnabled())
        self.assertFalse(dialog.visit.isEnabled())
        self.assertIsNot(self.worker, threading.current_thread())
        self.assertFalse(self.cancelled())
        self.download.assert_called_once()
        self.assertEqual(self.download.call_args.args[0], _RELEASE)
        self.assertEqual(self.events.mock_calls, [])
        return dialog

    def test_update_requires_explicit_click_in_both_languages(self):
        for language, label in (("en", "Update now"), ("zh", "一键更新")):
            with self.subTest(language=language), using_language(language):
                dialog = self.open()
                self.assertEqual(dialog.install.text(), label)
                self.assertTrue(dialog.install.isVisible() and dialog.install.isEnabled())
                self.assertFalse(dialog.install.isDefault())
                self.assertTrue(dialog.visit.isVisible())
                self.assertFalse(dialog.progress.isVisible())
                self.app.processEvents()
                self.assertGreaterEqual(
                    dialog.status.height(), dialog.status.heightForWidth(dialog.status.width())
                )
                dialog.reject()
                self.app.processEvents()
        self.download.assert_not_called()
        self.assertEqual(self.events.mock_calls, [])

    def test_verified_package_handed_off_only_after_leaving_workspace(self):
        self.start_download()
        self.gate.set()
        self.wait(lambda: self.events.quit.called)
        self.assertEqual(
            self.events.mock_calls, [call.leave(), call.launch(self.file), call.quit(0)],
        )
        self.assertEqual(self.file.read_bytes(), _PAYLOAD)

    def check_cancel(self, dismiss):
        dialog = self.start_download()
        dismiss(dialog)
        self.wait(lambda: self.cancelled())
        self.gate.set()
        self.wait(lambda: not self.worker.is_alive())
        self.app.processEvents()
        self.assertTrue(not isValid(dialog) or not dialog.timer.isActive())
        self.assertFalse(self.file.exists())
        self.assertEqual(self.events.mock_calls, [])

    def test_close_cancels_and_ignores_late_completion(self):
        self.check_cancel(lambda dialog: dialog.close())

    def test_cancel_button_prevents_late_handoff(self):
        self.check_cancel(lambda dialog: dialog.dismiss.click())

    def test_refused_exit_prevents_installation(self):
        self.events.leave.return_value = False
        self.start_download()
        self.gate.set()
        self.wait(lambda: self.events.leave.called)
        self.assertEqual(self.events.mock_calls, [call.leave()])
        self.assertFalse(self.file.exists())

    def test_os_refusal_keeps_application_open_and_removes_download(self):
        self.events.launch.return_value = False
        self.start_download()
        self.gate.set()
        self.wait(lambda: self.warning.called)
        self.assertFalse(self.file.exists())
        self.events.quit.assert_not_called()

    def test_removed_registration_during_exit_stops_handoff(self):
        self.start_download()
        with patch.object(updates, "supports_install", return_value=False):
            self.gate.set()
            self.wait(lambda: self.warning.called)
        self.events.launch.assert_not_called()
        self.events.quit.assert_not_called()
        self.assertFalse(self.file.exists())

    def test_incomplete_release_only_offers_manual_download(self):
        with patch.object(updates, "check_update", return_value=UpdateInfo("1.2.3", _RELEASE.page_url)):
            dialog = self.open()
        self.assertTrue(dialog.visit.isVisible())
        self.assertFalse(dialog.install.isVisible())
        self.download.assert_not_called()

    def test_release_change_never_auto_installs_an_unconfirmed_version(self):
        self.download.side_effect = UpdateChanged("newer version")
        dialog = self.open()
        dialog.install.click()
        self.wait(lambda: self.download.called and not dialog.timer.isActive())
        self.assertFalse(dialog.install.isVisible())
        self.assertEqual(dialog._page, LATEST_RELEASE_PAGE)
        self.assertEqual(self.events.mock_calls, [])

    def test_replaced_file_during_exit_is_not_started_or_deleted(self):
        def replace_before_exit():
            self.file.write_bytes(b"replacement")
            return True

        self.events.leave.side_effect = replace_before_exit
        self.start_download()
        self.gate.set()
        self.wait(lambda: self.warning.called)
        self.events.launch.assert_not_called()
        self.events.quit.assert_not_called()
        self.assertEqual(self.file.read_bytes(), b"replacement")

    def test_busy_workspace_never_starts_download(self):
        self.busy.return_value = True
        dialog = self.open()
        self.assertFalse(dialog.install.isEnabled())
        dialog.install.click()
        self.busy.return_value = False
        self.wait(dialog.install.isEnabled)
        self.assertIn(_RELEASE.version, dialog.status.text())
        self.download.assert_not_called()
        self.assertEqual(self.events.mock_calls, [])

    def test_workspace_becoming_busy_during_download_blocks_handoff(self):
        dialog = self.start_download()
        self.busy.return_value = True
        self.gate.set()
        self.wait(lambda: not isValid(dialog) or not dialog.timer.isActive())
        self.assertEqual(self.events.mock_calls, [])
        self.assertFalse(self.file.exists())

    def test_unexpected_error_does_not_expose_download_address(self):
        self.download.side_effect = RuntimeError("https://example.invalid/PRIVATE?token=SECRET")
        dialog = self.open()
        previous = dialog.status.text()
        dialog.install.click()
        self.wait(lambda: self.download.called and not dialog.timer.isActive())
        self.assertTrue(dialog.status.text())
        self.assertNotEqual(dialog.status.text(), previous)
        rendered = dialog.status.text() + str(self.warning.call_args)
        self.assertNotRegex(rendered, "PRIVATE|SECRET|example.invalid")
        self.assertTrue(dialog.visit.isVisible())
        self.assertEqual(self.events.mock_calls, [])


if __name__ == "__main__":
    unittest.main()
