"""仅把各次模型调用实际收到的用量交给外部记录器。"""

import logging
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, call

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import Agent
from deepseek_agent.config import Settings
from deepseek_agent.models import TextDelta, ToolCallRequest, UsageUpdate
from deepseek_agent.observability import RuntimeMetrics
from deepseek_agent.reliability import (
    ModelBudgetExceeded,
    ModelCallError,
    ModelCancelledError,
    RetryableModelError,
    RetryPolicy,
    RetryingChatModel,
)
from deepseek_agent.tools import CalculatorTool, ToolRegistry


def fail_after(*events):
    yield from events
    raise RetryableModelError("offline")


class UsageReportingTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock(model_name="first")
        self.report = Mock()
        self.metrics = RuntimeMetrics()
        self.usage = UsageUpdate(11, 3, 14)

    def model(self, *attempts, **options):
        self.provider.stream.side_effect = attempts
        return RetryingChatModel(
            self.provider, RetryPolicy(2, 0), self.metrics, on_usage=self.report, **options,
        )

    def test_only_last_valid_report_per_attempt_and_requested_model(self):
        def events():
            yield UsageUpdate(5, 1, 6)
            self.provider.model_name = "second"
            yield self.usage
            yield UsageUpdate(11, 3, 13)
            yield TextDelta("done")

        model = self.model(events())
        self.assertEqual(list(model.stream([], [])), [TextDelta("done")])
        self.report.assert_called_once_with("first", self.usage)
        self.assertEqual(self.metrics.usage_api_reports, 1)
        self.assertEqual(self.metrics.total_tokens, 14)

    def test_estimates_and_malformed_usage_do_not_reach_observer(self):
        model = self.model(
            [TextDelta("no usage")],
            [
                UsageUpdate(-1, 3, 2), UsageUpdate(True, 3, 4), UsageUpdate(7, 0.0, 7),
                UsageUpdate(1, 2, 4), TextDelta("invalid usage"),
            ],
        )
        for _ in range(2):
            list(model.stream([], []))
        self.report.assert_not_called()
        self.assertEqual(self.metrics.usage_estimated_reports, 2)
        self.assertEqual(self.metrics.token_source, "estimated")

    def test_retry_counts_failed_and_successful_reports_but_not_unknown_attempt(self):
        final = UsageUpdate(12, 4, 16)
        model = self.model(
            fail_after(self.usage), RetryableModelError("offline"), [TextDelta("ok"), final],
        )
        self.assertEqual(list(model.stream([], [])), [TextDelta("ok")])
        self.assertEqual(self.report.call_args_list, [call("first", self.usage), call("first", final)])
        self.assertEqual((self.metrics.api_attempts, self.metrics.retries), (3, 2))
        self.assertEqual(self.metrics.usage_unknown_attempts, 1)
        self.assertEqual(self.metrics.token_source, "mixed")

    def test_cancellation_keeps_received_usage_without_reading_ahead(self):
        stop = threading.Event()

        def events():
            stop.set()
            yield self.usage
            self.fail("取消后不应继续读取")

        with self.assertRaises(ModelCancelledError):
            list(self.model(events()).stream([], [], should_cancel=stop.is_set))
        self.report.assert_called_once_with("first", self.usage)
        self.assertEqual(self.metrics.token_source, "api")
        self.assertEqual(self.provider.stream.call_count, 1)

    def test_close_before_usage_and_rejected_budget_do_not_report(self):
        model = self.model([TextDelta("partial"), self.usage], max_calls_per_turn=1)
        stream = iter(model.stream([], []))
        self.assertEqual(next(stream), TextDelta("partial"))
        stream.close()
        with self.assertRaises(ModelBudgetExceeded):
            list(model.stream([], []))
        self.report.assert_not_called()
        self.assertEqual(self.metrics.usage_unknown_attempts, 1)
        self.assertEqual(self.metrics.api_attempts, 1)

    def test_observer_failure_neither_retries_nor_masks_model_errors(self):
        self.report.side_effect = RetryableModelError("sensitive-usage-path")
        logger = logging.getLogger("test_usage_reporting")
        model = self.model(
            [TextDelta("ok"), self.usage],
            fail_after(TextDelta("partial"), self.usage),
            logger=logger,
        )
        with self.assertLogs(logger, level="WARNING") as logs:
            self.assertEqual(list(model.stream([], [])), [TextDelta("ok")])
            with self.assertRaises(ModelCallError) as raised:
                list(model.stream([], []))
        self.assertTrue(raised.exception.partial)
        self.assertNotIn("sensitive-usage-path", str(raised.exception))
        self.assertNotIn("sensitive-usage-path", "\n".join(logs.output))
        self.assertEqual(self.provider.stream.call_count, 2)
        self.assertEqual(self.metrics.retries, 0)
        self.assertEqual(self.metrics.total_tokens, 28)

    def test_agent_counts_model_calls_not_individual_tools_or_session_changes(self):
        self.provider.available_models = ("first", "second")
        self.provider.select_model.side_effect = lambda name: setattr(self.provider, "model_name", name)
        self.provider.stream.side_effect = [
            [
                self.usage,
                ToolCallRequest("one", "calculator", '{"expression":"6*7"}'),
                ToolCallRequest("two", "calculator", '{"expression":"7+8"}'),
            ],
            [TextDelta("42, 15"), self.usage],
            [TextDelta("ok"), self.usage],
        ]
        with tempfile.TemporaryDirectory() as temp:
            settings = Settings(
                api_key="offline", base_url="https://example.invalid", model="first",
                storage_root=Path(temp), workspace_root=Path(temp), system_prompt="test",
            )
            agent = Agent(
                settings, model=self.provider, tools=ToolRegistry([CalculatorTool()]),
                on_usage=self.report,
            )
            result = agent.chat("calculate")
            self.assertEqual(result.tool_calls_completed, 2)
            agent.start_new_session()
            agent.select_model("second")
            self.assertTrue(agent.chat("follow-up").succeeded)
            self.assertEqual(agent.runtime_metrics.total_tokens, 42)
        self.assertEqual(self.report.call_args_list, [
            call("first", self.usage), call("first", self.usage), call("second", self.usage),
        ])
