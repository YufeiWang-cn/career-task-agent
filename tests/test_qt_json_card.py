"""离屏核对助手回复与自动 JSON 卡片，所有复制操作均使用模拟剪贴板。"""

import os
import unittest
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ModuleNotFoundError as error:
    if error.name == "PySide6":
        raise unittest.SkipTest("未安装桌面依赖 PySide6") from error
    raise

from deepseek_agent.desktop.transcript import Transcript
from deepseek_agent.desktop.viewer import DetailDialog


SOURCE = '{"k":"first","k":"second",\r\n "n":2.5000,"text":"\\u4e2d\\n"}\r\n'


class JsonCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("只在 Qt 离屏平台测试")

    def setUp(self):
        self.view = Transcript(None)
        self.addCleanup(self.view.deleteLater)
        clipboard = patch.object(QApplication, "clipboard")
        self.copied = clipboard.start().return_value.setText
        self.addCleanup(clipboard.stop)

    def show_reply(self, content):
        agent = Mock()
        messages = [{"role": "assistant", "content": content}]
        agent.history_page_with_statuses.return_value = (0, messages, {})
        self.view.show_history(agent, reset=True)
        self.assertEqual(self.view.toPlainText().count("全屏查看"), 2)

    def check_copy(self, index, expected):
        self.copied.reset_mock()
        self.view.activate(QUrl(f"copy:{index}"))
        self.copied.assert_called_once_with(expected)

    def check_view(self, index, expected, labels):
        opened = []

        def inspect(dialog):
            opened.append(index)
            self.app.processEvents()
            self.assertTrue(dialog.isFullScreen())
            tabs = dialog.tabs
            self.assertEqual([tabs.tabText(i) for i in range(tabs.count())], labels)
            if "JSON 预览" in labels:
                preview = tabs.currentWidget().toPlainText()
                self.assertIn('"k": "first",\n  "k": "second"', preview)
                self.assertIn('"n": 2.5000', preview)
                self.assertIn(r'"text": "\u4e2d\n"', preview)
            original = tabs.widget(tabs.count() - 1).toPlainText()
            self.assertEqual(original, expected.replace("\r\n", "\n"))
            for tab in range(tabs.count()):
                tabs.setCurrentIndex(tab)
                self.copied.reset_mock()
                dialog.copy_button.click()
                self.copied.assert_called_once_with(expected)
            QTest.keyClick(tabs.currentWidget(), Qt.Key.Key_F11)
            self.assertFalse(dialog.isFullScreen())
            QTest.keyClick(tabs.currentWidget(), Qt.Key.Key_Escape)
            self.assertFalse(dialog.isVisible())

        with patch.object(DetailDialog, "exec", inspect):
            self.view.activate(QUrl(f"view:{index}"))
        self.assertEqual(opened, [index])

    def test_reply_and_automatic_card_copy_the_same_source(self):
        self.show_reply(SOURCE)
        self.check_copy(0, SOURCE)
        self.check_view(0, SOURCE, ["MARKDOWN"])
        with self.subTest(action="直接复制"):
            self.check_copy(1, SOURCE)
        with self.subTest(action="全屏查看"):
            self.check_view(1, SOURCE, ["JSON 预览", "原文"])

    def test_fenced_json_keeps_code_only_after_automatic_card(self):
        self.show_reply(SOURCE)
        code = '{"x":1,"x":2}'
        reply = f"示例\n```json\n{code}\n```\n"
        self.show_reply(reply)
        self.check_copy(0, reply)
        self.check_copy(1, code)
        self.check_view(1, code, ["JSON"])
