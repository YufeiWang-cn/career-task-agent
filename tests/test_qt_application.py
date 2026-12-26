"""离屏核对启动、会话保存、配置写入与窗口切换的顺序。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtWidgets import QDialog
except ModuleNotFoundError as error:
    if error.name != "PySide6":
        raise
    raise unittest.SkipTest("未安装桌面依赖 PySide6") from error

from deepseek_agent.desktop import app
from deepseek_agent.desktop_profile import DesktopProfile
from deepseek_agent.developer_config import DeveloperConfig


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.directory = home / "profile"
        workspace = home / "workspace"
        workspace.mkdir()
        self.profile = DesktopProfile(workspace, "career", "demo")
        self.controller = app.Application(self.directory)
        self.controller.window = self.previous = Mock(profile=self.profile)
        self.dialog = Mock(profile=DesktopProfile(workspace, "general", "demo", DeveloperConfig(True)))
        self.dialog.exec.side_effect = [QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected]
        for target in ("build_window", "save_profile", "SettingsDialog", "QMessageBox"):
            scoped = patch.object(app, target)
            setattr(self, target, scoped.start())
            self.addCleanup(scoped.stop)
        self.SettingsDialog.return_value = self.dialog
        self.build_window.return_value.agent.recovery_issues = ()

    def test_upgraded_installation_uses_bundled_version_instead_of_stale_metadata(self):
        self.directory.mkdir()
        (self.directory / "desktop-version.txt").write_text("0.2.1\r\n", encoding="ascii")
        with (
            patch.object(app, "__file__", str(self.directory / "desktop" / "app.py")),
            patch.object(app.sys, "frozen", True, create=True),
            patch.object(app, "version", return_value="0.2.0") as metadata,
        ):
            self.assertEqual(app.app_version(), "0.2.1")
            metadata.assert_not_called()

    def test_cancel_does_not_save_or_replace(self):
        self.dialog.exec.side_effect = [QDialog.DialogCode.Rejected]
        self.controller.edit(self.previous)
        self.previous.agent.save_session.assert_not_called()
        self.save_profile.assert_not_called()
        self.assertIs(self.controller.window, self.previous)
        self.dialog.deleteLater.assert_called_once()

    def test_session_failure_keeps_previous_profile_and_window(self):
        self.previous.agent.save_session.side_effect = OSError("private")
        self.controller.edit(self.previous)
        self.build_window.assert_not_called()
        self.save_profile.assert_not_called()
        self.previous.hide.assert_not_called()
        self.assertIs(self.controller.window, self.previous)
        self.assertNotIn("private", str(self.QMessageBox.warning.call_args))

    def test_settings_failure_releases_unused_window(self):
        self.save_profile.side_effect = OSError("private")
        self.controller.edit(self.previous)
        self.previous.agent.save_session.assert_called_once()
        self.previous.hide.assert_not_called()
        self.build_window.return_value.deleteLater.assert_called_once()
        self.assertIs(self.controller.window, self.previous)

    def test_mode_change_commits_after_initialization_and_preserves_geometry(self):
        order = []
        self.previous.agent.save_session.side_effect = lambda: order.append("previous")
        new = self.build_window.return_value
        self.build_window.side_effect = lambda *_: order.append("build") or new
        self.save_profile.side_effect = lambda *_: order.append("save")
        new.show.side_effect = lambda: order.append("show")
        self.previous.hide.side_effect = lambda: order.append("hide")
        self.controller.edit(self.previous)
        self.assertEqual(order, ["previous", "build", "save", "show", "hide"])
        self.assertIs(self.controller.window, new)
        self.save_profile.assert_called_once_with(self.directory, self.dialog.profile)
        new.restoreGeometry.assert_called_once_with(self.previous.saveGeometry.return_value)

    def test_valid_existing_profile_is_loaded_directly(self):
        with patch.object(app, "read_profile", return_value=self.profile):
            self.assertTrue(self.controller.start())
        self.SettingsDialog.assert_not_called()
        self.assertIs(self.controller.window, self.build_window.return_value)
