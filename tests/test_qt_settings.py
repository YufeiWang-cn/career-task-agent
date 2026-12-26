"""Qt 设置对话框的离屏测试。只用虚构配置，不接触用户密钥、网络或目录。"""

import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()
if importlib.util.find_spec("PySide6") is None:
    raise unittest.SkipTest("未安装桌面版可选依赖 PySide6")

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QDialog, QLineEdit

from deepseek_agent.desktop.settings import SettingsDialog
from deepseek_agent.desktop_profile import DesktopProfile
from deepseek_agent.developer_config import DeveloperConfig, LIMITS, MAX_INSTRUCTIONS


class QtSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("仅允许 Qt 离屏测试")

    def dialog(self, profile=None):
        self.on_check = Mock()
        window = SettingsDialog(
            None, profile or DesktopProfile(Path("示例工作区")), "1.2.3", self.on_check
        )
        self.addCleanup(window.deleteLater)
        return window

    def test_setup_requires_key_and_workspace_and_defaults_to_career(self):
        dialog = self.dialog()
        self.assertTrue(dialog.career.isChecked())
        self.assertFalse(dialog.enabled.isChecked())
        self.assertTrue(dialog.advanced.isHidden())
        self.assertEqual(dialog.key.echoMode(), QLineEdit.EchoMode.Password)
        dialog.save.click()
        self.assertIn("API Key", dialog.feedback.text())
        dialog.key.setText(" demo-key ")
        dialog.folder.clear()
        dialog.save.click()
        self.assertIn("工作区", dialog.feedback.text())
        dialog.folder.setText("中文 工作区")
        dialog.save.click()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.profile, DesktopProfile(Path("中文 工作区"), key="demo-key"))
        self.assertEqual(dialog.key.text(), "")

    def test_existing_key_is_not_displayed_and_is_kept_on_blank(self):
        dialog = self.dialog(DesktopProfile(Path("示例工作区"), key="fake-old"))
        self.assertEqual(dialog.key.text(), "")
        self.assertNotIn("fake-old", dialog.key.placeholderText())
        dialog.general.click()
        with patch(
            "deepseek_agent.desktop.settings.QFileDialog.getExistingDirectory",
            return_value="新工作区",
        ):
            dialog.browse.click()
        dialog.accept()
        self.assertEqual(dialog.profile, DesktopProfile(Path("新工作区"), "general", "fake-old"))

    def test_developer_values_and_instruction_limit(self):
        dialog = self.dialog(DesktopProfile(Path("示例工作区"), key="fake-key"))
        dialog.enabled.click()
        self.assertFalse(dialog.advanced.isHidden())
        dialog.tools.setCurrentIndex(dialog.tools.findData("search"))
        for key, _, low, high in LIMITS:
            field = dialog.limits[key]
            self.assertEqual((field.minimum(), field.maximum()), (low, high))
            field.setValue(high)
        dialog.instructions.setPlainText("长" * (MAX_INSTRUCTIONS + 1))
        dialog.accept()
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertIn(str(MAX_INSTRUCTIONS), dialog.feedback.text())
        dialog.instructions.setPlainText("先核对来源\n再给建议")
        dialog.accept()
        options = dialog.profile.developer
        self.assertTrue(options.enabled)
        self.assertEqual(options.tool_mode, "search")
        for key, _, _, high in LIMITS:
            self.assertEqual(getattr(options, key), high)
        self.assertEqual(options.instructions, "先核对来源\n再给建议")

    def test_disabling_discards_advanced_options_and_cancel_preserves_original(self):
        settings = DeveloperConfig(enabled=True, instructions="原有配置", tool_mode="search")
        original = DesktopProfile(Path("示例工作区"), "general", "fake-key", settings)
        dialog = self.dialog(original)
        self.assertTrue(dialog.general.isChecked())
        self.assertEqual(dialog.instructions.toPlainText(), "原有配置")
        self.assertEqual(dialog.tools.currentData(), "search")
        dialog.key.setText("draft-only")
        dialog.enabled.click()
        dialog.reject()
        self.assertIs(dialog.profile, original)
        self.assertEqual(dialog.key.text(), "")
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        dialog = self.dialog(original)
        dialog.enabled.click()
        dialog.save.click()
        self.assertEqual(dialog.profile.developer, DeveloperConfig())

    def test_external_actions_are_explicit_and_unavailable_browser_has_fallback(self):
        with patch("deepseek_agent.desktop.settings.QDesktopServices.openUrl", return_value=False) as open_url:
            dialog = self.dialog()
            open_url.assert_not_called()
            self.on_check.assert_not_called()
            dialog.check.click()
            self.on_check.assert_called_once_with()
            dialog.get_key.click()
            url = open_url.call_args.args[0].toString()
            self.assertEqual(url, "https://platform.deepseek.com/api_keys")
            self.assertIn(url, dialog.feedback.text())

    def test_small_screen_scrolls_settings_but_keeps_save_accessible(self):
        dialog = self.dialog()
        dialog.resize(380, 320)
        dialog.enabled.click()
        dialog.show()
        self.addCleanup(dialog.hide)
        self.app.processEvents()
        self.app.processEvents()
        self.assertGreater(dialog.form_scroll.verticalScrollBar().maximum(), 0)
        self.assertEqual(dialog.form_scroll.horizontalScrollBar().maximum(), 0)
        self.assertTrue(dialog.save.isVisible())
        self.assertTrue(dialog.rect().contains(dialog.save.geometry()))
