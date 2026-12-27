"""验证模型错误分类、退避重试、指标和安全日志。"""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.models import TextDelta, UsageUpdate
from deepseek_agent.observability import RuntimeMetrics, build_file_logger
from deepseek_agent.reliability import (
    ModelBudget,
    ModelBudgetExceeded,
    ModelCallError,
    ModelCancelledError,
    RetryableModelError,
    RetryPolicy,
    RetryingChatModel,
    retry_after_seconds,
)


class SequenceModel:
    model_name = "sequence-model"

    def __init__(self, outcomes) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    def stream(self, messages, tools):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        for item in outcome:
            if isinstance(item, Exception):
                raise item
            yield item


class FakeClock:
    def __init__(self) -> None:
        self.value = 0.0
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.value += seconds


class RetryingChatModelTests(unittest.TestCase):
    def build_model(self, outcomes, max_retries=3):
        base_model = SequenceModel(outcomes)
        metrics = RuntimeMetrics()
        clock = FakeClock()
        model = RetryingChatModel(
            base_model,
            RetryPolicy(
                max_retries=max_retries,
                base_delay_seconds=1.0,
            ),
            metrics,
            sleeper=clock.sleep,
            clock=clock.now,
        )
        return model, base_model, metrics, clock

    def test_transient_failures_retry_with_exponential_backoff(self) -> None:
        model, base_model, metrics, clock = self.build_model(
            [
                RetryableModelError("temporary 1"),
                RetryableModelError("temporary 2"),
                [TextDelta("成功")],
            ]
        )

        events = list(model.stream([], []))

        self.assertEqual(events, [TextDelta("成功")])
        self.assertEqual(base_model.calls, 3)
        self.assertEqual(clock.sleeps, [1.0, 2.0])
        self.assertEqual(metrics.model_requests, 1)
        self.assertEqual(metrics.api_attempts, 3)
        self.assertEqual(metrics.retries, 2)
        self.assertEqual(metrics.successful_requests, 1)
        self.assertEqual(metrics.failed_requests, 0)

    def test_retry_check_runs_once_per_retry_after_wait_before_consuming_budget(self) -> None:
        model, base, metrics, clock = self.build_model([
            RetryableModelError("第一次"),
            RetryableModelError("第二次"),
            [TextDelta("分片一"), TextDelta("分片二"), UsageUpdate(12, 3, 15)],
        ])
        checks = []

        def check() -> None:
            checks.append((clock.now(), base.calls, model.budget_snapshot()["turn"]["used"]))

        events = list(model.stream([], [], before_retry=check))
        self.assertEqual(events, [TextDelta("分片一"), TextDelta("分片二")])
        self.assertEqual(checks, [(1.0, 1, 1), (3.0, 2, 2)])
        self.assertEqual((metrics.api_attempts, metrics.retries), (3, 2))
        self.assertEqual(metrics.usage_unknown_attempts, 2)

    def test_retry_check_failure_is_not_classified_as_a_provider_or_budget_error(self) -> None:
        for limit in (1, 2):
            with self.subTest(limit=limit):
                clock = FakeClock()
                base = SequenceModel([RetryableModelError("临时错误"), [TextDelta("过期文本")]])
                metrics = RuntimeMetrics()
                batch = ModelBudget(limit)
                model = RetryingChatModel(
                    base, RetryPolicy(2, 0), metrics, sleeper=clock.sleep, budget=batch,
                )
                error = RuntimeError("本地操作失效")

                def check() -> None:
                    raise error

                with self.assertRaises(RuntimeError) as raised:
                    list(model.stream([], [], before_retry=check))
                self.assertIs(raised.exception, error)
                self.assertEqual(base.calls, 1)
                self.assertEqual(batch.snapshot()["used"], 1)
                self.assertEqual(model.budget_snapshot()["turn"]["used"], 1)
                self.assertEqual((metrics.model_requests, metrics.api_attempts), (1, 1))
                self.assertEqual((metrics.retries, metrics.budget_rejections), (0, 0))
                self.assertEqual((metrics.successful_requests, metrics.failed_requests), (0, 0))
                self.assertEqual(metrics.usage_unknown_attempts, 1)
                self.assertEqual(metrics.usage_estimated_reports, 1)

    def test_stop_during_retry_check_does_not_consume_another_attempt(self) -> None:
        stop = threading.Event()
        model, base, metrics, _clock = self.build_model([
            RetryableModelError("临时错误"), [TextDelta("不应调用")],
        ])
        with self.assertRaises(ModelCancelledError):
            list(model.stream([], [], should_cancel=stop.is_set, before_retry=stop.set))
        self.assertEqual(base.calls, 1)
        self.assertEqual(model.budget_snapshot()["turn"]["used"], 1)
        self.assertEqual((metrics.api_attempts, metrics.retries), (1, 0))

    def test_non_retryable_error_fails_immediately(self) -> None:
        model, base_model, metrics, clock = self.build_model(
            [ValueError("bad request")]
        )

        with self.assertRaises(ModelCallError) as caught:
            list(model.stream([], []))

        self.assertFalse(caught.exception.retryable)
        self.assertFalse(caught.exception.partial)
        self.assertEqual(base_model.calls, 1)
        self.assertEqual(clock.sleeps, [])
        self.assertEqual(metrics.failed_requests, 1)

    def test_exhausted_budget_skips_backoff_and_does_not_count_a_retry(self) -> None:
        for scope in ("turn", "batch"):
            with self.subTest(scope=scope):
                clock = FakeClock()
                metrics = RuntimeMetrics()
                batch = ModelBudget(1 if scope == "batch" else 2)
                base_model = SequenceModel([RetryableModelError("temporary")])
                model = RetryingChatModel(
                    base_model,
                    RetryPolicy(max_retries=1, base_delay_seconds=30),
                    metrics,
                    sleeper=clock.sleep,
                    clock=clock.now,
                    max_calls_per_turn=1 if scope == "turn" else 2,
                    budget=batch,
                )

                with self.assertRaises(ModelBudgetExceeded) as caught:
                    list(model.stream([], []))

                self.assertEqual(caught.exception.scope, scope)
                self.assertEqual(clock.sleeps, [])
                self.assertEqual(base_model.calls, 1)
                self.assertEqual(batch.snapshot()["used"], 1)
                self.assertEqual(metrics.api_attempts, 1)
                self.assertEqual(metrics.retries, 0)
                self.assertEqual(metrics.failed_requests, 1)
                self.assertEqual(metrics.budget_rejections, 1)
                self.assertEqual(metrics.usage_unknown_attempts, 1)

    def test_shared_budget_can_be_consumed_by_another_caller_during_backoff(self) -> None:
        batch = ModelBudget(2)
        metrics = RuntimeMetrics()
        base_model = SequenceModel([RetryableModelError("temporary")])
        model = RetryingChatModel(
            base_model,
            RetryPolicy(max_retries=1),
            metrics,
            sleeper=lambda seconds: ModelBudget.consume(batch),
            budget=batch,
        )

        with self.assertRaises(ModelBudgetExceeded) as caught:
            list(model.stream([], []))

        self.assertEqual(caught.exception.scope, "batch")
        self.assertEqual(base_model.calls, 1)
        self.assertEqual(model.budget_snapshot()["turn"]["used"], 1)
        self.assertEqual(metrics.retries, 0)
        self.assertEqual(metrics.budget_rejections, 1)

    def test_api_usage_is_consumed_and_recorded_exactly(self) -> None:
        model, _base_model, metrics, _clock = self.build_model(
            [[TextDelta("ok"), UsageUpdate(100, 25, 125)]]
        )

        self.assertEqual(list(model.stream([], [])), [TextDelta("ok")])
        self.assertEqual(metrics.input_tokens, 100)
        self.assertEqual(metrics.output_tokens, 25)
        self.assertEqual(metrics.total_tokens, 125)
        self.assertEqual(metrics.token_source, "api")

    def test_stop_after_text_does_not_read_another_chunk_for_usage(self) -> None:
        stop = threading.Event()
        reads = []

        def response():
            yield TextDelta("收到")
            reads.append("多读了一次")
            yield UsageUpdate(100, 25, 125)

        model, base_model, metrics, clock = self.build_model([response()])
        stream = iter(model.stream([], [], should_cancel=stop.is_set))
        self.assertEqual(next(stream), TextDelta("收到"))
        stop.set()
        with self.assertRaises(ModelCancelledError):
            next(stream)
        self.assertEqual(reads, [])
        self.assertEqual(metrics.usage_unknown_attempts, 1)
        self.assertGreater(metrics.output_tokens, 0)
        self.assertEqual(metrics.successful_requests + metrics.failed_requests, 0)
        self.assertEqual(model.budget_snapshot()["turn"]["used"], 1)
        self.assertEqual(base_model.calls, 1)
        self.assertEqual(clock.sleeps, [])

    def test_stop_during_last_read_preserves_received_usage_and_never_retries(self) -> None:
        for tail in (None, UsageUpdate(40, 2, 42), TextDelta("未转发"), RetryableModelError("断开")):
            with self.subTest(tail=tail):
                stop = threading.Event()

                def response():
                    yield TextDelta("之前的文字")
                    stop.set()
                    if tail is not None:
                        yield tail

                model, base_model, metrics, clock = self.build_model([response()])
                stream = iter(model.stream([], [], should_cancel=stop.is_set))
                self.assertEqual(next(stream), TextDelta("之前的文字"))
                with self.assertRaises(ModelCancelledError):
                    next(stream)
                self.assertEqual(base_model.calls, 1)
                self.assertEqual(clock.sleeps, [])
                self.assertEqual(metrics.successful_requests + metrics.failed_requests, 0)
                self.assertEqual(metrics.api_attempts, 1)
                self.assertEqual(metrics.retries, 0)
                if isinstance(tail, UsageUpdate):
                    self.assertEqual(metrics.total_tokens, 42)
                    self.assertEqual(metrics.token_source, "api")
                    self.assertEqual(metrics.usage_unknown_attempts, 0)
                else:
                    self.assertEqual(metrics.usage_unknown_attempts, 1)

    def test_missing_api_usage_falls_back_to_local_estimate(self) -> None:
        model, _base_model, metrics, _clock = self.build_model(
            [[TextDelta("estimated output")]]
        )

        list(
            model.stream(
                [{"role": "user", "content": "estimate this request"}],
                [{"type": "function", "function": {"name": "demo"}}],
            )
        )

        self.assertGreater(metrics.input_tokens, 0)
        self.assertGreater(metrics.output_tokens, 0)
        self.assertEqual(metrics.token_source, "estimated")

    def test_error_after_first_event_is_not_retried(self) -> None:
        model, base_model, metrics, clock = self.build_model(
            [
                [
                    TextDelta("部分内容"),
                    RetryableModelError("stream interrupted"),
                ]
            ]
        )
        events = iter(model.stream([], []))

        self.assertEqual(next(events), TextDelta("部分内容"))
        with self.assertRaises(ModelCallError) as caught:
            next(events)

        self.assertTrue(caught.exception.retryable)
        self.assertTrue(caught.exception.partial)
        self.assertEqual(base_model.calls, 1)
        self.assertEqual(clock.sleeps, [])
        self.assertEqual(metrics.retries, 0)
        self.assertEqual(metrics.failed_requests, 1)

    def test_retryable_error_stops_after_retry_limit(self) -> None:
        model, base_model, metrics, clock = self.build_model(
            [
                RetryableModelError("temporary 1"),
                RetryableModelError("temporary 2"),
                RetryableModelError("temporary 3"),
            ],
            max_retries=2,
        )

        with self.assertRaises(ModelCallError) as caught:
            list(model.stream([], []))

        self.assertTrue(caught.exception.retryable)
        self.assertFalse(caught.exception.partial)
        self.assertEqual(base_model.calls, 3)
        self.assertEqual(clock.sleeps, [1.0, 2.0])
        self.assertEqual(metrics.retries, 2)
        self.assertEqual(metrics.failed_requests, 1)

    def test_exponential_backoff_is_capped(self) -> None:
        self.assertEqual(
            RetryPolicy(base_delay_seconds=10.0, max_delay_seconds=30.0).delay_for_retry(1),
            10.0,
        )
        self.assertEqual(
            RetryPolicy(base_delay_seconds=10.0, max_delay_seconds=30.0).delay_for_retry(2),
            20.0,
        )
        self.assertEqual(
            RetryPolicy(base_delay_seconds=10.0, max_delay_seconds=30.0).delay_for_retry(5),
            30.0,
        )

    def test_cancel_during_retry_wait_stops_immediately(self) -> None:
        model, base_model, metrics, clock = self.build_model(
            [
                RetryableModelError("temporary 1"),
                [TextDelta("不应到达")],
            ]
        )
        cancelled = {"value": False}

        def should_cancel() -> bool:
            # 第一个轮询片睡完后立即置位，模拟用户在退避期间点击停止。
            return len(clock.sleeps) >= 1 or cancelled["value"]

        def unexpected_retry_check() -> None:
            self.fail("退避期间已停止，不应再执行重试检查")

        events = iter(model.stream(
            [], [], should_cancel=should_cancel, before_retry=unexpected_retry_check,
        ))
        with self.assertRaises(ModelCancelledError):
            for _ in events:
                pass

        # 取消在第一个 0.1s 轮询片内生效，而不是等满整段退避时间。
        self.assertEqual(clock.sleeps, [0.1])
        self.assertEqual(base_model.calls, 1)
        self.assertEqual(metrics.retries, 0)

    def test_retry_without_http_response_does_not_load_provider_sdk(self) -> None:
        model, base, _metrics, clock = self.build_model([
            RetryableModelError("临时错误"), [TextDelta("完成")],
        ])
        with patch.dict("sys.modules", {"openai": None}):
            self.assertEqual(list(model.stream([], [])), [TextDelta("完成")])
        self.assertEqual(clock.sleeps, [1.0])
        self.assertEqual(base.calls, 2)

    def test_retry_after_accepts_only_rate_limit_responses(self) -> None:
        from openai import APIStatusError, RateLimitError

        from deepseek_agent.desktop.sdk_check import _http_module

        # 复用离线自检的类型匹配，按 SDK 实际使用的传输构造请求和响应。
        http = _http_module()
        request = http.Request("POST", "https://example.invalid")
        response = http.Response(429, headers={"Retry-After": "12"}, request=request)
        limited = RateLimitError("offline", response=response, body=None)
        self.assertEqual(retry_after_seconds(limited), 12.0)
        other = APIStatusError("offline", response=response, body=None)
        self.assertIsNone(retry_after_seconds(other))
        response.headers["Retry-After"] = "invalid"
        self.assertIsNone(retry_after_seconds(limited))

    def test_jitter_respects_retry_after_and_configured_cap(self) -> None:
        for jitter, retry_after, expected in (
            (15, None, 30),
            (-15, 25, 25),
            (-15, 60, 30),
            (-15, None, 15),
        ):
            with self.subTest(jitter=jitter, retry_after=retry_after):
                clock = FakeClock()
                model = RetryingChatModel(
                    SequenceModel([RetryableModelError("temporary"), [TextDelta("ok")]]),
                    RetryPolicy(1, 30, max_delay_seconds=30, jitter_fraction=0.5),
                    RuntimeMetrics(),
                    sleeper=clock.sleep,
                    clock=clock.now,
                )
                with (
                    patch("deepseek_agent.reliability.retry.random.uniform", return_value=jitter),
                    patch(
                        "deepseek_agent.reliability.retry.retry_after_seconds",
                        return_value=retry_after,
                    ),
                ):
                    self.assertEqual(list(model.stream([], [])), [TextDelta("ok")])
                self.assertEqual(clock.sleeps, [expected])

    def test_wait_without_cancel_check_sleeps_once(self) -> None:
        model, _base_model, _metrics, clock = self.build_model(
            [
                RetryableModelError("temporary 1"),
                [TextDelta("成功")],
            ]
        )

        events = list(model.stream([], []))

        self.assertEqual(events, [TextDelta("成功")])
        self.assertEqual(clock.sleeps, [1.0])

    def test_file_log_does_not_include_message_content(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "agent.log"
            logger = build_file_logger(log_path)
            try:
                base_model = SequenceModel([[TextDelta("secret-model-answer")]])
                model = RetryingChatModel(
                    base_model,
                    RetryPolicy(max_retries=0),
                    RuntimeMetrics(),
                    logger=logger,
                )

                list(
                    model.stream(
                        [{"role": "user", "content": "secret-user-message"}],
                        [],
                    )
                )
                for handler in logger.handlers:
                    handler.flush()
                content = log_path.read_text(encoding="utf-8")

                self.assertIn("model_request_succeeded", content)
                self.assertNotIn("secret-user-message", content)
                self.assertNotIn("secret-model-answer", content)
                self.assertRegex(
                    content,
                    r"(?m)^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\+0800 INFO ",
                )
            finally:
                for handler in list(logger.handlers):
                    handler.close()
                    logger.removeHandler(handler)

if __name__ == "__main__":
    unittest.main()
