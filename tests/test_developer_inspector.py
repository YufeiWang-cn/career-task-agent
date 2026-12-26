"""只验证无界面的检查器快照和控件协议，不创建 Tk 窗口。"""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import RunStatus, ToolExecutionStatus
from deepseek_agent.observability import RuntimeMetrics
from deepseek_agent.ui.developer_inspector import DeveloperInspector, _snapshot


class DeveloperInspectorTests(unittest.TestCase):
    def setUp(self):
        self.agent = SimpleNamespace(
            session_id="PRIVATE-current",
            tool_names=("calculator", "lookup"),
            tool_schemas=(
                {
                    "function": {
                        "name": "lookup",
                        "description": "PRIVATE",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "queries": {
                                    "type": "array",
                                    "items": {"type": "string", "default": "PRIVATE"},
                                    "maxItems": 4,
                                    "examples": ["PRIVATE"],
                                },
                            },
                            "required": ["queries"],
                            "additionalProperties": False,
                        },
                    }
                },
            ),
            last_turn_outcome=None,
            runtime_metrics=RuntimeMetrics(),
            model_budget_snapshot={"turn": {"used": 3, "limit": 7}},
            history=Mock(side_effect=AssertionError("history")),
            chat=Mock(side_effect=AssertionError("chat")),
            session_title="PRIVATE",
            api_key="PRIVATE",
            system_prompt="PRIVATE",
        )

    def test_only_status_counts_and_parameter_structure_are_visible(self):
        self.agent.last_turn_outcome = SimpleNamespace(
            session_id=self.agent.session_id,
            status=RunStatus.BUDGET_EXHAUSTED,
            steps_completed=2,
            final_text="PRIVATE",
            error_message="PRIVATE",
            tool_records=[
                SimpleNamespace(
                    tool_name=name, status=status, raw_arguments="PRIVATE",
                    arguments={"text": "PRIVATE"}, model_result="PRIVATE", error_message="PRIVATE",
                )
                for name, status in (
                    ("calculator", ToolExecutionStatus.SUCCEEDED),
                    ("lookup", ToolExecutionStatus.FAILED),
                    ("calculator", ToolExecutionStatus.REJECTED),
                    ("PRIVATE", ToolExecutionStatus.RESULT_UNKNOWN),
                )
            ],
        )
        self.agent.runtime_metrics = RuntimeMetrics(
            model_requests=2, api_attempts=3, retries=1, usage_unknown_attempts=1,
            input_tokens=456, output_tokens=78,
        )
        with (
            patch("socket.create_connection", side_effect=AssertionError("network")),
            patch("builtins.open", side_effect=AssertionError("file access")),
        ):
            snapshot = _snapshot(self.agent)
        self.assertNotIn("PRIVATE", repr(snapshot))
        self.assertIn("budget_exhausted", snapshot.summary)
        self.assertIn("3 / 7", snapshot.summary)
        self.assertIn("输入 456", snapshot.summary)
        self.assertIn("用量未知 1 次", snapshot.summary)
        self.assertEqual(
            [name for name, _ in snapshot.steps],
            ["calculator", "lookup", "calculator", "未注册工具"],
        )
        self.assertIn("成功", snapshot.steps[0][1])
        self.assertIn("失败", snapshot.steps[1][1])
        self.assertIn("待核对", snapshot.steps[3][1])
        shape = json.loads(snapshot.definitions["lookup"])["parameters"]
        self.assertEqual(shape["required"], ["queries"])
        self.assertEqual(shape["properties"]["queries"]["items"], {"type": "string"})
        self.assertEqual(shape["properties"]["queries"]["maxItems"], 4)

    def test_foreign_or_unattributed_outcome_does_not_read_steps_or_turn_budget(self):
        self.agent.model_budget_snapshot = Mock()
        self.agent.model_budget_snapshot.get.side_effect = AssertionError("不可读取其他会话的额度")
        for owner in ("PRIVATE-other", None):
            with self.subTest(owner=owner):
                self.agent.last_turn_outcome = SimpleNamespace(
                    session_id=owner, status=RunStatus.CANCELLED, steps_completed=9,
                    tool_records=[SimpleNamespace(tool_name="lookup", status=ToolExecutionStatus.FAILED)],
                )
                report = _snapshot(self.agent)
                self.assertFalse(report.steps)
                self.assertNotIn("cancelled", report.summary)
                self.assertNotIn("PRIVATE", repr(report))
                self.assertNotIn("模型调用", report.summary)
                self.assertIn("当前会话", report.summary)
                self.assertIn("跨会话", report.summary)
                self.assertIn("queries", report.definitions["lookup"])
        self.agent.history.assert_not_called()
        self.agent.chat.assert_not_called()

    def test_no_turn_and_no_exposed_schema_are_supported(self):
        del self.agent.tool_schemas
        snapshot = _snapshot(self.agent)
        self.assertEqual(snapshot.steps, ())
        self.assertIn("尚无", snapshot.summary)
        self.assertIn("暂无用量数据", snapshot.summary)
        self.assertEqual(tuple(snapshot.definitions), self.agent.tool_names)

    def test_schema_text_is_read_only_even_if_rendering_fails(self):
        widget = Mock()
        inspector = SimpleNamespace(_schema=widget, _definitions={"lookup": "definition"})
        DeveloperInspector._show_schema(inspector, "lookup")
        widget.insert.assert_called_once_with("end", "definition")
        widget.configure.assert_called_with(state="disabled")
        widget.insert.side_effect = ValueError()
        with self.assertRaises(ValueError):
            DeveloperInspector._show_schema(inspector, "lookup")
        widget.configure.assert_called_with(state="disabled")
