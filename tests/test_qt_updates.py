"""更新通知离屏测试。网络、外部浏览器和安装目录都使用替身。"""

import importlib.util
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()
if importlib.util.find_spec("PySide6") is None:
    raise unittest.SkipTest("未安装桌面版可选依赖 PySide6")

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPlainTextEdit, QPushButton, QWidget

from deepseek_agent.desktop.updates import _UpdateDialog, about, check_updates
from deepseek_agent.i18n import using_language
from deepseek_agent.updates import UpdateError, UpdateInfo, UpdateRateLimited


_RELEASE = UpdateInfo("1.2.3", "https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v1.2.3")


class QtUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("仅允许 Qt 离屏测试")

    def setUp(self):
        self.parent = QWidget()
        self.addCleanup(self.parent.deleteLater)
        self.addCleanup(self.parent.close)
        self.check = self._mock("check_update")
        self.open_url = self._mock("QDesktopServices.openUrl")

    def _mock(self, name):
        mocked = patch("deepseek_agent.desktop.updates." + name)
        self.addCleanup(mocked.stop)
        return mocked.start()

    def open(self):
        check_updates(self.parent, "1.0.0")
        dialog = self.parent.findChild(_UpdateDialog)
        self.assertIsNotNone(dialog)
        self.addCleanup(dialog.close)
        return dialog

    def wait(self, dialog):
        deadline = time.monotonic() + 3
        while dialog.timer.isActive() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertFalse(dialog.timer.isActive(), "界面未收到后台检查结果")

    def test_check_runs_in_background_and_opens_page_only_after_click(self):
        threads = []

        def fake_check(version):
            threads.append(threading.current_thread())
            return _RELEASE

        self.check.side_effect = fake_check
        dialog = self.open()
        check_updates(self.parent, "1.0.0")
        self.wait(dialog)
        self.check.assert_called_once_with("1.0.0")
        self.assertIsNot(threads[0], threading.current_thread())
        self.assertTrue(threads[0].daemon)
        self.assertIn("1.2.3", dialog.status.text())
        self.assertTrue(dialog.visit.isVisible())
        self.open_url.assert_not_called()
        self.open_url.return_value = True
        dialog.visit.click()
        self.open_url.assert_called_once()
        self.assertEqual(self.open_url.call_args.args[0].toString(), _RELEASE.page_url)

    def test_close_while_check_running_ignores_late_results(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def delayed(version):
            release.wait(5)
            return _RELEASE

        self.check.side_effect = delayed
        dialog = self.open()
        results = dialog.results
        dialog.reject()
        self.assertFalse(dialog.timer.isActive())
        release.set()
        self.assertEqual(results.get(timeout=3), _RELEASE)
        self.open_url.assert_not_called()

    def test_no_update(self):
        self.check.return_value = None
        dialog = self.open()
        self.wait(dialog)
        self.assertIn("最新稳定版本", dialog.status.text())
        self.assertTrue(dialog.visit.isHidden())
        self.open_url.assert_not_called()

    def test_known_error_is_displayed(self):
        self.check.side_effect = UpdateError("暂未发布")
        dialog = self.open()
        self.wait(dialog)
        self.assertIn("暂未发布", dialog.status.text())
        self.assertTrue(dialog.visit.isHidden())

    def test_limit_has_manual_latest_page_without_untrusted_content_or_automatic_retry(self):
        self.check.side_effect = UpdateRateLimited("https://example.invalid/PRIVATE")
        dialog = self.open()
        self.wait(dialog)
        self.assertIn("尚未确定", dialog.status.text())
        self.assertNotIn("PRIVATE", dialog.status.text())
        self.assertNotIn("已是最新", dialog.status.text())
        self.assertEqual(dialog.visit.text(), "手动查看最新版")
        self.assertTrue(dialog.visit.isVisible())
        self.open_url.assert_not_called()
        self.open_url.return_value = False
        dialog.visit.click()
        expected = "https://github.com/YufeiWang-cn/career-task-agent/releases/latest"
        self.open_url.assert_called_once()
        self.assertEqual(self.open_url.call_args.args[0].toString(), expected)
        self.assertIn(expected, dialog.status.text())
        self.check.assert_called_once_with("1.0.0")

    def test_unexpected_error_is_sanitized(self):
        self.check.side_effect = RuntimeError("PRIVATE_DETAILS")
        dialog = self.open()
        self.wait(dialog)
        self.assertNotIn("PRIVATE_DETAILS", dialog.status.text())
        self.assertTrue(dialog.visit.isHidden())

    def test_browser_failure_leaves_readable_page_address(self):
        self.check.return_value = _RELEASE
        self.open_url.return_value = False
        dialog = self.open()
        self.wait(dialog)
        dialog.visit.click()
        self.assertIn(_RELEASE.page_url, dialog.status.text())

    def test_about_displays_local_directory_and_license_without_network(self):
        about(self.parent, "1.0.0", Path("测试数据目录"))
        dialog = self.parent.findChild(QDialog)
        self.addCleanup(dialog.close)
        text = dialog.findChild(QPlainTextEdit).toPlainText()
        for required in ("测试数据目录", "未签名", "Open Source Notices", "LGPLv3",
                         "动态链接", "PySide6", "Shiboken", "THIRD-PARTY-NOTICES.txt"):
            self.assertIn(required, text)
        self.check.assert_not_called()
        self.open_url.assert_not_called()
        self.assertNotIn("管理安装", [b.text() for b in dialog.findChildren(QPushButton)])

    def test_windows_management_requires_click_and_only_opens_installed_apps(self):
        with patch.object(sys, "platform", "win32"), patch.object(sys, "frozen", True, create=True):
            about(self.parent, "0.2.1", Path("测试数据目录"))
        dialog = self.parent.findChild(QDialog)
        self.addCleanup(dialog.close)
        detail = dialog.findChild(QPlainTextEdit).toPlainText()
        self.assertIn("选择卸载", detail)
        self.assertIn("默认不勾选", detail)
        self.assertIn("用量记录", detail)
        self.assertIn("工作区文件会保留", detail)
        manage = next(b for b in dialog.findChildren(QPushButton) if b.text() == "管理安装")
        self.assertFalse(manage.autoDefault())
        self.check.assert_not_called()
        self.open_url.assert_not_called()
        self.open_url.return_value = False
        manage.click()
        self.assertEqual(self.open_url.call_args.args[0].toString(), "ms-settings:appsfeatures")
        self.assertTrue(any("未能打开系统设置" in t.text() and t.isVisible()
                            for t in dialog.findChildren(QLabel)))

    def test_english_uninstall_description_distinguishes_settings_from_data(self):
        with (
            using_language("en"), patch.object(sys, "platform", "win32"),
            patch.object(sys, "frozen", True, create=True),
        ):
            about(self.parent, "0.3.0", Path("test-profile"))
        dialog = self.parent.findChild(QDialog)
        self.addCleanup(dialog.close)
        detail = dialog.findChild(QPlainTextEdit).toPlainText()
        self.assertIn("Clear personal settings", detail)
        self.assertIn("unchecked by default", detail)
        self.assertIn("locally saved key", detail)
        self.assertIn("usage history, logs and workspace files are kept", detail)
        self.open_url.assert_not_called()

    def test_about_can_check_updates_without_the_sidebar(self):
        about(self.parent, "0.2.1", Path("测试数据目录"))
        dialog = self.parent.findChild(QDialog)
        self.addCleanup(dialog.close)
        self.check.return_value = None
        update = next(b for b in dialog.findChildren(QPushButton) if b.text() == "检查更新")
        update.click()
        progress = dialog.findChild(_UpdateDialog)
        self.wait(progress)
        self.check.assert_called_once_with("0.2.1")
        self.assertFalse(progress.visit.isVisible())
        self.open_url.assert_not_called()
        progress.close()
