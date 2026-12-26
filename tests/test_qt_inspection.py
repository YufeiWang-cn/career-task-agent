"""开发者检查器离屏回归，所有工具与运行记录均为合成数据。"""

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ModuleNotFoundError as error:
    if error.name == "PySide6":
        raise unittest.SkipTest("未安装桌面依赖 PySide6") from error
    raise

from deepseek_agent import RunStatus, ToolExecutionStatus
from deepseek_agent.desktop import inspection
from deepseek_agent.observability import RuntimeMetrics


class InspectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("只在 Qt 离屏平台测试")

    def setUp(self) -> None:
        self.agent = SimpleNamespace(
            session_id="PRIVATE-current",
            tool_names=("calculator", "lookup", "no_schema"),
            tool_schemas=tuple(
                {"function": {
                    "name": name,
                    "description": "PRIVATE",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            key: {"type": "string", "default": "PRIVATE", "examples": ["PRIVATE"]}
                        },
                        "required": [key],
                    },
                }}
                for name, key in (("calculator", "expression"), ("lookup", "query"))
            ),
            last_turn_outcome=None,
            model_budget_snapshot={"turn": {"used": 3, "limit": 7}},
            runtime_metrics=RuntimeMetrics(model_requests=2, api_attempts=3, retries=1),
            api_key="PRIVATE",
            system_prompt="PRIVATE",
            history=Mock(side_effect=AssertionError("不得读取会话")),
            chat=Mock(side_effect=AssertionError("不得请求模型")),
        )

    def _dialog(self) -> inspection.InspectorDialog:
        dialog = inspection.InspectorDialog(None, self.agent)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_trace_has_only_order_registered_names_and_status(self) -> None:
        self.agent.runtime_metrics.record_token_usage(456, 78, exact=True)
        self.agent.last_turn_outcome = SimpleNamespace(
            session_id=self.agent.session_id,
            status=RunStatus.BUDGET_EXHAUSTED,
            steps_completed=2,
            final_text="PRIVATE",
            tool_records=[
                SimpleNamespace(
                    tool_name=name, status=status,
                    raw_arguments="PRIVATE", model_result="PRIVATE", error_message="PRIVATE",
                )
                for name, status in (
                    ("lookup", ToolExecutionStatus.SUCCEEDED),
                    ("calculator", ToolExecutionStatus.FAILED),
                    ("PRIVATE", ToolExecutionStatus.RESULT_UNKNOWN),
                )
            ],
        )
        dialog = self._dialog()
        summary = dialog.summary.text()
        for expected in ("budget_exhausted", "3 / 7", "重试 1", "输入 456", "输出 78"):
            self.assertIn(expected, summary)
        rows = [
            [dialog.trace.topLevelItem(i).text(j) for j in range(3)]
            for i in range(dialog.trace.topLevelItemCount())
        ]
        self.assertEqual([r[:2] for r in rows], [
            ["1", "lookup"], ["2", "calculator"], ["3", "未注册工具"],
        ])
        self.assertIn("成功", rows[0][2])
        self.assertIn("失败", rows[1][2])
        self.assertIn("待核对", rows[2][2])
        self.assertNotIn("PRIVATE", summary + repr(rows))
        self.assertNotIn(self.agent, vars(dialog).values())

    def test_search_selection_fullscreen_and_copy_only_use_safe_definition(self) -> None:
        dialog = self._dialog()
        dialog.show()
        self.app.processEvents()
        self.assertTrue(dialog.schema.isReadOnly())
        self.assertIn("尚无", dialog.summary.text())
        self.assertIn("暂无用量数据", dialog.summary.text())
        self.assertIn("expression", dialog.schema.toPlainText())
        dialog.names.setCurrentRow(1)
        dialog.search.setText("  QuErY  ")
        self.assertEqual(dialog.names.count(), 1)
        self.assertEqual(dialog.names.currentItem().text(), "lookup")
        source = dialog.schema.toPlainText()
        self.assertNotIn("PRIVATE", source)
        shape = json.loads(source)
        self.assertEqual(shape["name"], "lookup")
        self.assertEqual(shape["parameters"]["properties"], {"query": {"type": "string"}})
        with (
            patch.object(inspection, "DetailDialog") as viewer,
            patch.object(inspection, "QApplication") as qt,
        ):
            dialog.copy_button.click()
            qt.clipboard.return_value.setText.assert_called_once_with(source)
            QTest.keyClick(dialog.search, Qt.Key.Key_F11)
            viewer.assert_called_once_with(dialog, "工具参数结构", source, language="json")
            viewer.return_value.showFullScreen.assert_called_once()
            viewer.return_value.exec.assert_called_once()
            viewer.return_value.deleteLater.assert_called_once()
            dialog.search.setText("PRIVATE")
            self.assertEqual(dialog.names.count(), 0)
            self.assertNotIn("lookup", dialog.schema.toPlainText())
            self.assertFalse(dialog.copy_button.isEnabled())
            self.assertFalse(dialog.view_button.isEnabled())
            dialog.copy_button.click()
            QTest.keyClick(dialog.search, Qt.Key.Key_F11)
            self.assertEqual(viewer.call_count, 1)
            self.assertEqual(qt.clipboard.return_value.setText.call_count, 1)
        dialog.search.clear()
        self.assertEqual(dialog.names.count(), 3)
        dialog.close()

    def test_no_definition_or_no_registered_tools_disables_actions(self) -> None:
        dialog = self._dialog()
        dialog.search.setText("no_schema")
        self.assertIn("没有可显示", dialog.schema.toPlainText())
        self.assertFalse(dialog.copy_button.isEnabled())
        self.assertFalse(dialog.view_button.isEnabled())
        self.agent.tool_names = ()
        empty = self._dialog()
        self.assertIn("没有注册", empty.schema.toPlainText())
        self.assertFalse(empty.view_button.isEnabled())
        self.assertFalse(empty.copy_button.isEnabled())
