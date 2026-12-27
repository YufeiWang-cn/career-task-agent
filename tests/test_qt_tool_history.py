"""真实 Agent 与离线模型的 Qt 历史回归，只核对对话和检查器中的可见标签。"""

import os
import tempfile
import unittest
from pathlib import Path
from threading import Event

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtWidgets import QApplication
except ModuleNotFoundError as error:
    if error.name == "PySide6":
        raise unittest.SkipTest("未安装桌面依赖 PySide6") from error
    raise

from deepseek_agent.agent import Agent, AgentCancelledError
from deepseek_agent.config import Settings
from deepseek_agent.desktop.inspection import InspectorDialog
from deepseek_agent.desktop.transcript import Transcript
from deepseek_agent.models import TextDelta, ToolCallRequest


class OfflineModel:
    model_name = "offline"
    available_models = ("offline",)

    def __init__(self, *responses):
        self.responses = iter(responses)

    def stream(self, messages, tools):
        yield from next(self.responses)


class ToolHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("只在 Qt 离屏平台测试")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.settings = Settings(
            "offline",
            "https://example.invalid",
            "offline",
            "system",
            workspace_root=root,
            storage_root=root,
        )
        self.view = Transcript(None)
        self.addCleanup(self.view.deleteLater)

    def assert_badges(self, *expected, **paging):
        self.view.show_history(self.agent, **paging)
        rows = [
            line.split("calculator", 1)[1].strip()
            for line in self.view.toPlainText().splitlines()
            if "calculator" in line
        ]
        with self.subTest(expected=expected, paging=paging):
            self.assertEqual(rows, list(expected))

    def inspector_states(self):
        dialog = InspectorDialog(None, self.agent)
        self.addCleanup(dialog.deleteLater)
        trace = dialog.trace
        return [trace.topLevelItem(i).text(2) for i in range(trace.topLevelItemCount())]

    def test_stopped_batch_keeps_badges_after_text_and_reused_call_id(self):
        first = ToolCallRequest("first", "calculator", '{"expression":"6*7"}')
        second = ToolCallRequest("shared", "calculator", '{"expression":"2+2"}')
        model = OfflineModel((first, second), (TextDelta("收到"),), (second,), (TextDelta("4"),))
        self.agent = Agent(self.settings, model=model)
        stopped = Event()

        def stop_after_result(event):
            if event.tool_record is not None:
                stopped.set()

        with self.assertRaises(AgentCancelledError):
            self.agent.chat("计算两项", on_event=stop_after_result, should_cancel=stopped.is_set)
        self.assert_badges("成功", "已跳过")
        self.agent.chat("只回复收到")
        self.assert_badges("成功", "已跳过")
        self.assertEqual(self.inspector_states(), [])

        self.agent.chat("重新计算第二项")
        self.assert_badges("成功", "已跳过", "成功")
        states = self.inspector_states()
        self.assertEqual(len(states), 1)
        self.assertIn("成功", states[0])

    def test_page_starting_inside_older_batch_displays_only_visible_badges(self):
        batch = (
            ToolCallRequest("first", "calculator", '{"expression":"6*7"}'),
            ToolCallRequest("second", "calculator", '{"expression":"1/0"}'),
        )
        model = OfflineModel(batch, (TextDelta("第二项无法计算"),), (TextDelta("收到"),))
        self.agent = Agent(self.settings, model=model)
        self.agent.chat("分别计算两项")
        self.assert_badges("成功", "失败")
        self.agent.chat("继续")
        self.view.page_size = 4
        self.assert_badges("失败", reset=True)
        self.assert_badges("成功", "失败", earlier=True)
