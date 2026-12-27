"""离屏核对 Qt 工具记录和全屏详情复制的原文，所有剪贴板写入均由替身接收。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import QUrl
    from PySide6.QtWidgets import QApplication
except ModuleNotFoundError as error:
    if error.name == "PySide6":
        raise unittest.SkipTest("未安装桌面依赖 PySide6") from error
    raise

from deepseek_agent.agent import Agent
from deepseek_agent.config import Settings
from deepseek_agent.desktop.transcript import Transcript
from deepseek_agent.desktop.viewer import DetailDialog
from deepseek_agent.models import TextDelta, ToolCallRequest


ARGUMENTS = '{\r\n  "path" : "data\\u002ejson"\r\n}\r\n'
SOURCE = '{"k":"first","k":"second","n":2.5000,\r\n "escaped":"\\u4e2d\\n\\t"}\r\n'


class OfflineReader:
    model_name = "offline"
    available_models = ("offline",)

    def stream(self, messages, tools):
        if messages[-1]["role"] == "tool":
            yield TextDelta("已读取")
        else:
            yield ToolCallRequest("same", "read_text_file", ARGUMENTS)


class ToolCopyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("只在 Qt 离屏平台测试")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.file = root / "data.json"
        settings = Settings(
            "offline", "https://example.invalid", "offline", "system",
            workspace_root=root, storage_root=root / "state",
        )
        self.agent = Agent(settings, model=OfflineReader())
        self.view = Transcript(None)
        self.addCleanup(self.view.deleteLater)
        clipboard = patch.object(QApplication, "clipboard")
        self.copied = clipboard.start().return_value.setText
        self.addCleanup(clipboard.stop)
        self.read(SOURCE)

    def read(self, source):
        self.file.write_bytes(source.encode("utf-8"))
        outcome = self.agent.chat("读取示例")
        self.assertEqual(outcome.tool_records[0].model_result, source)
        self.view.page_size = 2
        self.view.show_history(self.agent, reset=True)

    def check_copy(self, field, expected):
        index = [row[0] for row in self.view.details].index(f"read_text_file · {field}")
        self.copied.reset_mock()
        self.view.activate(QUrl(f"copy:{index}"))
        with self.subTest(field=field, source="历史"):
            self.copied.assert_called_once_with(expected)

        opened = []

        def inspect(dialog):
            self.assertTrue(dialog.isFullScreen())
            labels = [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())]
            if expected in (SOURCE, ARGUMENTS):
                self.assertEqual(labels, ["JSON 预览", "原文"])
                preview = dialog.tabs.currentWidget().toPlainText()
                if field == "结果":
                    self.assertIn('  "k": "first",\n  "k": "second",', preview)
                    self.assertIn('  "n": 2.5000,', preview)
                else:
                    self.assertIn(r'"path": "data\u002ejson"', preview)
            else:
                self.assertEqual(labels, ["原文"])
            self.assertEqual(
                dialog.tabs.widget(len(labels) - 1).toPlainText(), expected.replace("\r\n", "\n")
            )
            opened.append(dialog.windowTitle())
            for tab in range(dialog.tabs.count()):
                dialog.tabs.setCurrentIndex(tab)
                self.copied.reset_mock()
                dialog.copy_button.click()
                with self.subTest(field=field, source=dialog.tabs.tabText(tab)):
                    self.copied.assert_called_once_with(expected)
            dialog.reject()

        with patch.object(DetailDialog, "exec", inspect):
            self.view.activate(QUrl(f"view:{index}"))
        self.assertEqual(opened, [f"read_text_file · {field}"])

    def test_partial_page_and_expanded_history_keep_original_result_and_arguments(self):
        self.assertEqual(self.view.start, 2)
        self.check_copy("结果", SOURCE)
        self.check_copy("参数", ARGUMENTS)
        self.view.show_history(self.agent, earlier=True)
        self.assertEqual(self.view.start, 0)
        self.check_copy("结果", SOURCE)
        self.check_copy("参数", ARGUMENTS)

    def test_reload_and_direct_copy_do_not_generate_previews_or_keep_old_tool_links(self):
        with patch("deepseek_agent.desktop.viewer.json_preview") as preview:
            self.view.show_history(self.agent, reset=True)
            self.assertIn("复制原文", self.view.toPlainText())
            self.view.activate(QUrl("copy:0"))
            self.copied.assert_called_once_with(SOURCE)
            self.agent.start_new_session()
            self.view.show_history(self.agent, reset=True)
            self.assertEqual(self.view.details, [])
            self.view.activate(QUrl("copy:0"))
            self.copied.assert_called_once_with(SOURCE)
            preview.assert_not_called()

    def test_reused_call_id_and_invalid_json_do_not_reuse_another_session_source(self):
        first = self.agent.session_id
        self.agent.start_new_session()
        invalid = '{"unclosed":\r\n'
        self.read(invalid)
        self.check_copy("结果", invalid)
        self.agent.load_session(first)
        self.view.show_history(self.agent, reset=True)
        self.check_copy("结果", SOURCE)
