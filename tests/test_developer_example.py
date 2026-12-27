"""验证开发者示例无需配置、网络或持久化用户档案。"""

import io
import os
import runpy
import sys
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import Agent, AgentCancelledError, AgentEventType, RunStatus
from deepseek_agent.tools import CalculatorTool


SCRIPT = Path(__file__).resolve().parents[1] / "examples/developers/offline_agent.py"


class DeveloperExampleTests(unittest.TestCase):
    def setUp(self):
        for guard in (
            patch.object(sys, "path", sys.path.copy()),
            patch.dict(os.environ, DEEPSEEK_API_KEY="", TAVILY_API_KEY=""),
            patch("deepseek_agent.config.load_dotenv", side_effect=AssertionError("dotenv")),
            patch("deepseek_agent.bootstrap.DeepSeekModel", side_effect=AssertionError("model")),
            patch("socket.create_connection", side_effect=AssertionError("network")),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def test_command_line_demo_uses_calculator_and_removes_temporary_data(self):
        output = io.StringIO()
        with patch("deepseek_agent.Agent", wraps=Agent) as constructor, redirect_stdout(output):
            result = runpy.run_path(str(SCRIPT), run_name="__main__")["outcome"]
        self.assertTrue(result.succeeded)
        self.assertEqual(result.tool_calls_completed, 1)
        self.assertEqual(result.tool_records[0].tool_name, "calculator")
        self.assertEqual(result.tool_records[0].model_result, "42")
        self.assertIn("共需准备 42 份材料。", output.getvalue())
        settings = constructor.call_args.args[0]
        self.assertNotEqual(settings.workspace_root, settings.storage_root)
        self.assertFalse(settings.workspace_root.exists())
        self.assertFalse(settings.storage_root.exists())

    def test_offline_history_can_page_two_turns_with_the_same_call_id(self):
        offline_agent = runpy.run_path(str(SCRIPT))["offline_agent"]
        with offline_agent() as agent:
            agent.chat("每组 14 份，3 组共多少份？")
            agent.chat("再算一次")
            start, rows, statuses = agent.history_page_with_statuses(4)
            self.assertEqual(statuses, {6: "succeeded"})
            self.assertEqual(rows[6 - start]["content"], "42")
            _, earlier, previous = agent.history_page_with_statuses(4, before=start)
            self.assertEqual(previous, {2: "succeeded"})
            self.assertEqual(rows[2]["tool_call_id"], earlier[2]["tool_call_id"])

    def test_demo_can_stop_on_last_text_and_still_inspect_the_calculation(self):
        demo = runpy.run_path(str(SCRIPT))["run_demo"]
        stop = threading.Event()

        def receive(chunk):
            if chunk.endswith("。"):
                stop.set()

        with self.assertRaises(AgentCancelledError) as caught:
            demo(on_text=receive, should_cancel=stop.is_set)
        outcome = caught.exception.outcome
        self.assertEqual(outcome.status, RunStatus.CANCELLED)
        self.assertEqual(outcome.tool_calls_completed, 1)
        self.assertEqual(outcome.tool_records[0].model_result, "42")

    def test_stream_and_final_answer_follow_actual_tool_result(self):
        demo = runpy.run_path(str(SCRIPT))["run_demo"]
        events, text = [], []
        with patch.object(CalculatorTool, "execute", return_value="84") as calculate:
            result = demo(on_event=events.append, on_text=text.append)
        calculate.assert_called_once_with({"expression": "3 * 14"})
        self.assertEqual(result.final_text, "共需准备 84 份材料。")
        self.assertEqual("".join(text), result.final_text)
        self.assertEqual(
            [event.type for event in events],
            [
                AgentEventType.TURN_STARTED,
                AgentEventType.TOOL_CALL,
                AgentEventType.TOOL_RESULT,
                AgentEventType.TEXT_DELTA,
                AgentEventType.TEXT_DELTA,
            ],
        )
        self.assertEqual(events[2].tool_record, result.tool_records[0])
