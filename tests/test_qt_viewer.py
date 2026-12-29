"""离屏检查桌面详情、差异审阅与审批决策，不访问系统剪贴板。"""

import json
import os
import unittest
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit
except ModuleNotFoundError as error:
    if error.name == "PySide6":
        raise unittest.SkipTest("未安装桌面依赖 PySide6") from error
    raise

from deepseek_agent.desktop.viewer import ApprovalDialog, ConfirmationRequest, DetailDialog
from deepseek_agent.tools import CalculatorTool


class ViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("只在 Qt 离屏平台测试")

    def _approve(self, arguments: str) -> ApprovalDialog:
        dialog = ApprovalDialog(None, ConfirmationRequest(CalculatorTool(), arguments))
        self.addCleanup(dialog.deleteLater)
        return dialog

    def _check_copy(self, dialog: QDialog, expected: str) -> None:
        with patch("deepseek_agent.desktop.viewer.QApplication") as qt:
            dialog.copy_button.click()
            qt.clipboard.return_value.setText.assert_called_once_with(expected)

    def test_code_fullscreen_scroll_copy_and_escape(self) -> None:
        raw = "<img src='local'>\r\n" + "长行 " * 400 + "\r\n\r\n"
        dialog = DetailDialog(None, "代码", raw, language="python")
        self.addCleanup(dialog.deleteLater)
        dialog.showFullScreen()
        self.app.processEvents()
        editor = dialog.tabs.currentWidget()
        self.assertTrue(editor.isReadOnly())
        self.assertEqual(editor.lineWrapMode(), QPlainTextEdit.LineWrapMode.NoWrap)
        self.assertIn("<img src='local'>", editor.toPlainText())
        self.assertGreater(editor.horizontalScrollBar().maximum(), 0)
        self.assertTrue(dialog.isFullScreen())
        QTest.keyClick(editor, Qt.Key.Key_F11)
        self.assertFalse(dialog.isFullScreen())
        dialog.fullscreen_button.click()
        self.assertTrue(dialog.isFullScreen())
        self._check_copy(dialog, raw)
        QTimer.singleShot(0, lambda: QTest.keyClick(editor, Qt.Key.Key_Escape))
        self.assertEqual(dialog.exec(), QDialog.DialogCode.Rejected)

    def test_find_in_code_wraps_both_directions_without_changing_copy(self) -> None:
        raw = "甲[0]\r\n乙[0]\r\n"
        dialog = DetailDialog(None, "代码", raw, language="python")
        self.addCleanup(dialog.deleteLater)
        dialog.showFullScreen()
        editor = dialog.tabs.currentWidget()
        editor.setFocus()
        self.app.processEvents()
        QTest.keyClick(editor, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        bar = dialog.find_bar
        self.assertTrue(bar.search.hasFocus())
        bar.search.setText("[0]")
        self.assertFalse(editor.textCursor().hasSelection())
        QTest.keyClick(bar.search, Qt.Key.Key_Return)
        self.assertEqual(editor.textCursor().selectedText(), "[0]")
        first = editor.textCursor().selectionStart()
        QTest.keyClick(bar.search, Qt.Key.Key_F3)
        second = editor.textCursor().selectionStart()
        self.assertGreater(second, first)
        bar.next_button.click()
        self.assertEqual(editor.textCursor().selectionStart(), first)
        QTest.keyClick(bar.search, Qt.Key.Key_F3, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(editor.textCursor().selectionStart(), second)
        bar.previous_button.click()
        self.assertEqual(editor.textCursor().selectionStart(), first)
        self._check_copy(dialog, raw)
        bar.close_find_button.click()
        self.assertFalse(bar.search.isVisible())
        self.assertTrue(dialog.isFullScreen())
        QTest.keyClick(editor, Qt.Key.Key_F3)
        self.assertTrue(bar.search.isVisible())
        self.assertEqual(editor.textCursor().selectionStart(), second)
        dialog.close()

    def test_missing_match_keeps_selection_and_both_scroll_positions(self) -> None:
        raw = "前文\n" * 100 + "x" * 300 + "目标" + "\n后文" * 100
        dialog = DetailDialog(None, "工具结果", raw)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.resize(640, 380)
        dialog.show()
        dialog.find_button.click()
        self.app.processEvents()
        editor = dialog.tabs.currentWidget()
        bar = dialog.find_bar
        bar.search.setText("目标")
        bar.next_button.click()
        self.app.processEvents()
        horizontal, vertical = editor.horizontalScrollBar(), editor.verticalScrollBar()
        position = horizontal.value(), vertical.value()
        self.assertGreater(min(position), 0)
        bar.search.setText("未出现的词")
        bar.previous_button.click()
        self.app.processEvents()
        self.assertIn("未找到", bar.find_status.text())
        self.assertEqual(editor.textCursor().selectedText(), "目标")
        self.assertEqual((horizontal.value(), vertical.value()), position)

    def test_patch_find_stays_on_current_tab_and_escape_closes_find_first(self) -> None:
        diff = "--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"
        raw = json.dumps({"diff": diff, "marker": "only_raw"})
        dialog = self._approve(raw)
        dialog.show()
        self.app.processEvents()
        dialog.find_button.click()
        bar = dialog.find_bar
        self.assertNotIn("Esc", dialog.deny_button.text())
        bar.search.setText("only_raw")
        QTest.keyClick(bar.search, Qt.Key.Key_Return)
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.tabs.currentIndex(), 1)
        self.assertIn("未找到", bar.find_status.text())
        self._check_copy(dialog, diff)
        dialog.tabs.setCurrentIndex(0)
        self.assertEqual(bar.search.text(), "only_raw")
        self.assertEqual(bar.find_status.text(), "")
        editor = dialog.tabs.currentWidget()
        self.assertFalse(editor.textCursor().hasSelection())
        bar.search.setFocus()
        QTest.keyClick(bar.search, Qt.Key.Key_Enter)
        self.assertEqual(editor.textCursor().selectedText(), "only_raw")
        self.assertTrue(dialog.deny_button.isDefault())
        self._check_copy(dialog, raw)
        QTest.keyClick(bar.search, Qt.Key.Key_Escape)
        self.assertFalse(bar.search.isVisible())
        self.assertIn("Esc", dialog.deny_button.text())
        self.assertTrue(dialog.isVisible())
        QTest.keyClick(editor, Qt.Key.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.decision, "deny")

    def test_find_in_json_preview_preserves_the_original_and_its_own_selection(self):
        source = '{"岗位":"测试工程师","评分":0.9500,"岗位":"开发工程师"}\r\n'
        dialog = DetailDialog(None, "工具参数", source, preview_json=True)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.show()
        self.app.processEvents()
        dialog.find_button.click()
        bar = dialog.find_bar
        bar.search.setText("岗位")
        bar.next_button.click()
        preview = dialog.tabs.currentWidget()
        start = preview.textCursor().selectionStart()
        self.assertEqual(preview.textCursor().selectedText(), "岗位")
        self._check_copy(dialog, source)
        dialog.tabs.setCurrentIndex(1)
        bar.previous_button.setFocus()
        QTest.keyClick(bar.previous_button, Qt.Key.Key_Return)
        self.assertEqual(dialog.tabs.currentWidget().textCursor().selectionStart(), source.rindex("岗位"))
        self._check_copy(dialog, source)
        dialog.tabs.setCurrentIndex(0)
        self.assertEqual(preview.textCursor().selectionStart(), start)

    def test_approval_buttons_still_decide_while_find_is_open(self) -> None:
        for action in ("allow", "deny", "stop"):
            with self.subTest(action=action):
                dialog = self._approve('{"expression":"6*7"}')
                dialog.show()
                self.app.processEvents()
                dialog.find_button.click()
                bar = dialog.find_bar
                bar.search.setText("6*7")
                bar.next_button.click()
                self.assertTrue(bar.search.isVisible())
                getattr(dialog, f"{action}_button").click()
                self.assertFalse(dialog.isVisible())
                self.assertEqual(dialog.decision, action)
                self.assertEqual(dialog.result() == QDialog.DialogCode.Accepted, action == "allow")

    def test_f11_round_trip_restores_scroll_and_preserves_manual_changes(self) -> None:
        dialog = DetailDialog(None, "工具结果", ("x" * 250 + "\n") * 180)
        self.addCleanup(dialog.deleteLater)
        dialog.resize(495, 310)
        dialog.show()
        editor = dialog.tabs.currentWidget()
        editor.setFocus()
        self.app.processEvents()
        horizontal, vertical = editor.horizontalScrollBar(), editor.verticalScrollBar()
        original = (horizontal.maximum() - 3, vertical.maximum() - 3)
        horizontal.setValue(original[0])
        vertical.setValue(original[1])

        def toggle():
            QTest.keyClick(editor, Qt.Key.Key_F11)
            self.app.processEvents()
            return horizontal.value(), vertical.value()

        self.assertNotEqual(toggle(), original)
        self.assertTrue(dialog.isFullScreen())
        self.assertEqual(toggle(), original)
        self.assertTrue(editor.hasFocus())
        toggle()
        vertical.setValue(20)
        self.assertEqual(toggle(), (original[0], 20))
        toggle()
        horizontal.setValue(45)
        edge = horizontal.maximum()
        horizontal.setValue(edge)
        self.assertEqual(toggle(), (edge, 20))
        toggle()
        horizontal.setValue(45)
        self.assertEqual(toggle(), (45, 20))

    def test_scroll_restores_when_a_hidden_patch_tab_is_revisited(self) -> None:
        diff = "--- a/x\n+++ b/x\n@@ -1,200 +1,200 @@\n" + (" " + "x" * 250 + "\n") * 200
        dialog = self._approve(json.dumps({"diff": diff}))
        self.addCleanup(dialog.close)
        dialog.resize(550, 355)
        dialog.show()
        self.app.processEvents()
        editor = dialog.tabs.currentWidget()
        horizontal, vertical = editor.horizontalScrollBar(), editor.verticalScrollBar()
        original = (horizontal.maximum() - 3, vertical.maximum() - 3)
        horizontal.setValue(original[0])
        vertical.setValue(original[1])
        dialog.fullscreen_button.click()
        self.app.processEvents()
        self.assertLess(horizontal.maximum(), original[0])
        self.assertLess(vertical.maximum(), original[1])
        dialog.tabs.setCurrentIndex(0)
        self.app.processEvents()
        dialog.fullscreen_button.click()
        self.app.processEvents()
        self.assertEqual(dialog.tabs.currentIndex(), 0)
        dialog.tabs.setCurrentWidget(editor)
        self.app.processEvents()
        self.assertEqual((horizontal.value(), vertical.value()), original)
        self._check_copy(dialog, diff)
        self.assertEqual(dialog.decision, "deny")

    def test_maximized_approval_keeps_its_tab_and_safe_default_after_f11(self) -> None:
        dialog = self._approve(json.dumps({"diff": "--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n"}))
        dialog.showMaximized()
        self.app.processEvents()
        self.assertTrue(dialog.isMaximized())
        dialog.fullscreen_button.click()
        self.app.processEvents()
        self.assertTrue(dialog.isFullScreen())
        dialog.tabs.setCurrentIndex(0)
        dialog.fullscreen_button.click()
        self.app.processEvents()
        self.assertTrue(dialog.isMaximized())
        self.assertEqual(dialog.tabs.currentIndex(), 0)
        self.assertTrue(dialog.deny_button.isDefault())
        self.assertTrue(dialog.isVisible())
        QTest.keyClick(dialog, Qt.Key.Key_Return)
        self.assertEqual(dialog.decision, "deny")
        self.assertFalse(dialog.isVisible())

    def test_patch_uses_both_line_numbers_colors_and_raw_source(self) -> None:
        diff = (
            "--- a/a.py\n+++ b/a.py\n@@ -8,2 +10,2 @@\n shared\n--- removed\n+++ new\n"
            "--- /dev/null\n+++ b/b.py\n@@ -0,0 +1 @@\n+created\n"
        )
        raw = json.dumps({"changes": [], "diff": diff})
        dialog = self._approve(raw)
        tab = dialog.tabs.currentIndex()
        self.assertEqual(tab, 1)
        self.assertIn("2 个文件  +2  −1", dialog.tabs.tabText(tab))
        editor = dialog.tabs.currentWidget()
        lines = editor.toPlainText().splitlines()
        self.assertEqual(lines[3].split(), ["8", "10", "shared"])
        self.assertEqual(lines[4].split(), ["9", "---", "removed"])
        self.assertEqual(lines[5].split(), ["11", "+++", "new"])
        self.assertEqual(lines[-1].split(), ["1", "+created"])
        document = editor.document()
        deleted = document.find("--- removed").charFormat().background().color()
        added = document.find("+++ new").charFormat().background().color()
        self.assertGreater(deleted.red(), deleted.green())
        self.assertGreater(added.green(), added.red())
        self._check_copy(dialog, diff)
        dialog.tabs.setCurrentIndex(0)
        self.assertEqual(dialog.tabs.currentWidget().toPlainText(), raw)
        self._check_copy(dialog, raw)

    def test_deny_on_escape_return_and_window_close(self) -> None:
        for key in (Qt.Key.Key_Escape, Qt.Key.Key_Return, None):
            with self.subTest(key=key):
                dialog = self._approve("原始非 JSON 参数")
                self.assertEqual(dialog.decision, "deny")
                self.assertTrue(dialog.deny_button.isDefault())
                self.assertEqual(dialog.tabs.count(), 1)
                self.assertEqual(dialog.tabs.currentWidget().toPlainText(), "原始非 JSON 参数")
                dialog.showFullScreen()
                if key is None:
                    QTimer.singleShot(0, dialog.close)
                else:
                    QTimer.singleShot(0, lambda: QTest.keyClick(dialog, key))
                self.assertEqual(dialog.exec(), QDialog.DialogCode.Rejected)
                self.assertEqual(dialog.decision, "deny")

    def test_only_allow_accepts_and_stop_is_distinct(self) -> None:
        for action in ("allow", "deny", "stop"):
            with self.subTest(action=action):
                dialog = self._approve('{"old_text":"原文","new_text":"新文"}')
                self.assertEqual(dialog.tabs.count(), 3)
                self.assertEqual(dialog.tabs.widget(2).toPlainText(), "新文")
                button = getattr(dialog, f"{action}_button")
                QTimer.singleShot(0, button.click)
                result = dialog.exec()
                self.assertEqual(result == QDialog.DialogCode.Accepted, action == "allow")
                self.assertEqual(dialog.decision, action)
