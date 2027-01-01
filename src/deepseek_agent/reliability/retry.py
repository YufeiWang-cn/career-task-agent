"""为聊天模型增加指数退避重试、指标统计和不记录敏感正文的日志。"""

import json
import logging
import random
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from ..i18n import tr
from ..conversation import Message
from ..context.estimator import estimate_messages_tokens, estimate_text_tokens
from ..models.base import (
    ChatModel,
    ReasoningDelta,
    StreamEvent,
    TextDelta,
    ToolCallRequest,
    UsageUpdate,
)
from ..observability import RuntimeMetrics
from .budget import ModelBudget, ModelBudgetExceeded
from .errors import (
    ModelCallError,
    ModelCancelledError,
    classify_model_error,
    retry_after_seconds,
)


# 取消信号的轮询间隔；退避等待期间按此粒度检查停止请求。
CANCEL_POLL_INTERVAL_SECONDS = 0.1


def _check_stream_cancelled(should_cancel: Callable[[], bool] | None) -> None:
    if should_cancel is not None and should_cancel():
        raise ModelCancelledError(tr("接收模型响应时收到停止请求。"))


def _valid_usage(usage: UsageUpdate) -> bool:
    counts = usage.input_tokens, usage.output_tokens, usage.total_tokens
    return (
        all(type(count) is int and count >= 0 for count in counts)
        and usage.total_tokens == usage.input_tokens + usage.output_tokens
    )


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """定义最大重试次数和指数退避的基础等待时间。"""

    max_retries: int = 3
    base_delay_seconds: float = 1.0
    # 指数退避的延迟上限，防止最大重试次数较大时总等待时间无界增长。
    max_delay_seconds: float = 30.0
    # 0 到 0.5 之间的抖动比例；0 表示完全确定性的退避（测试依赖）。
    jitter_fraction: float = 0.0

    def __post_init__(self) -> None:
        if self.max_retries < 0:
            raise ValueError(tr("max_retries 不能小于 0"))
        if self.base_delay_seconds < 0:
            raise ValueError(tr("base_delay_seconds 不能小于 0"))
        if self.max_delay_seconds < 0:
            raise ValueError(tr("max_delay_seconds 不能小于 0"))
        if not 0 <= self.jitter_fraction <= 0.5:
            raise ValueError(tr("jitter_fraction 必须在 0 到 0.5 之间"))

    def delay_for_retry(self, retry_number: int) -> float:
        return min(
            self.base_delay_seconds * (2 ** (retry_number - 1)),
            self.max_delay_seconds,
        )


class RetryingChatModel:
    """包装模型调用，并只在流式输出开始前执行安全重试。"""

    def __init__(
        self,
        model: ChatModel,
        policy: RetryPolicy,
        metrics: RuntimeMetrics,
        logger: logging.Logger | None = None,
        sleeper: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.perf_counter,
        *,
        max_calls_per_turn: int = 20,
        budget: ModelBudget | None = None,
        on_usage: Callable[[str, UsageUpdate], None] | None = None,
    ) -> None:
        self._model = model
        self._policy = policy
        self._metrics = metrics
        if logger is None:
            logger = logging.Logger("deepseek_agent.silent")
            logger.addHandler(logging.NullHandler())
        self._logger = logger
        self._sleeper = sleeper
        self._clock = clock
        self._max_calls_per_turn = max_calls_per_turn
        self._budget = budget
        self._on_usage = on_usage
        self.begin_turn()

    def begin_turn(self) -> None:
        self._turn_budget = ModelBudget(self._max_calls_per_turn, scope="turn")

    def budget_snapshot(self) -> dict[str, object]:
        return dict(
            turn=self._turn_budget.snapshot(),
            batch=self._budget.snapshot() if self._budget is not None else None,
        )

    @property
    def model_name(self) -> str:
        return self._model.model_name

    @property
    def available_models(self) -> tuple[str, ...]:
        model_names = getattr(self._model, "available_models", None)
        if model_names is None:
            return (self.model_name,)
        return tuple(model_names)

    def select_model(self, model_name: str) -> None:
        selector = getattr(self._model, "select_model", None)
        if selector is None:
            if model_name == self.model_name:
                return
            raise RuntimeError(tr("当前模型实现不支持运行时切换。"))
        selector(model_name)

    def stream(
        self,
        messages: Sequence[Message],
        tools: Sequence[dict[str, Any]],
        *,
        should_cancel: Callable[[], bool] | None = None,
        before_retry: Callable[[], None] | None = None,
    ) -> Iterable[StreamEvent]:
        """重试前允许调用方重新检查执行条件。检查失败时原样传播异常，不消耗本次额度。"""
        self._metrics.start_request()
        started_at = self._clock()
        estimated_input_tokens = estimate_messages_tokens(list(messages))
        if tools:
            serialized_tools = json.dumps(
                list(tools),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            estimated_input_tokens += estimate_text_tokens(serialized_tools)

        for attempt_index in range(self._policy.max_retries + 1):
            if should_cancel is not None and should_cancel():
                raise ModelCancelledError(tr("模型调用前收到停止请求。"))
            if attempt_index > 0 and before_retry is not None:
                # 在供应商异常处理和额度扣减之外检查，零延迟和跳过退避也经过这里。
                before_retry()
                if should_cancel is not None and should_cancel():
                    raise ModelCancelledError(tr("重试检查期间收到停止请求。"))
            try:
                budgets = (
                    (self._turn_budget,) if self._budget is None
                    else (self._turn_budget, self._budget)
                )
                ModelBudget.consume(*budgets)
            except ModelBudgetExceeded:
                self._metrics.budget_rejections += 1
                self._metrics.record_failure(self._clock() - started_at)
                raise
            attempt_model = self.model_name
            self._metrics.record_attempt()
            if attempt_index > 0:
                # 等待期间取消或其他调用用完共享额度时，不计作实际重试。
                self._metrics.record_retry()
            # 流式输出开始后不再重试，避免向用户重复发送部分内容。
            emitted_event = False
            exact_usage: UsageUpdate | None = None
            estimated_output_parts: list[str] = []
            completed_attempt = False
            try:
                for event in self._model.stream(messages, tools):
                    if isinstance(event, UsageUpdate):
                        # 供应商可重复上报累计量，保留这次尝试的最后一份有效数据。
                        if _valid_usage(event):
                            exact_usage = event
                    else:
                        estimated_output_parts.append(self._event_token_text(event))
                        _check_stream_cancelled(should_cancel)
                        emitted_event = True
                        yield event
                    # 已收到的用量仍计入本次尝试。回调触发停止时不再等待下一个分片。
                    _check_stream_cancelled(should_cancel)
                # 最后一次读取可能只返回流结束，期间也可能收到停止请求。
                _check_stream_cancelled(should_cancel)
                completed_attempt = True
            except (ModelBudgetExceeded, ModelCancelledError):
                raise
            except Exception as error:
                _check_stream_cancelled(should_cancel)
                category, retryable, message = classify_model_error(error)
                retries_exhausted = attempt_index >= self._policy.max_retries

                if emitted_event:
                    duration = self._clock() - started_at
                    self._metrics.record_failure(duration)
                    self._logger.error(
                        "model_request_failed model=%s category=%s "
                        "partial=true attempts=%d duration=%.3f",
                        attempt_model,
                        category,
                        attempt_index + 1,
                        duration,
                    )
                    raise ModelCallError(
                        tr("{0}；流式输出已经开始，为避免重复内容未自动重试。", message),
                        category=category,
                        retryable=retryable,
                        partial=True,
                    ) from error

                if retryable and not retries_exhausted:
                    # 快照只用于跳过无意义的等待。下一次循环仍由 consume
                    # 原子检查并扣减所有额度，统一处理额度拒绝和统计。
                    if any(budget.snapshot()["remaining"] == 0 for budget in budgets):
                        continue
                    retry_number = attempt_index + 1
                    delay = self._policy.delay_for_retry(retry_number)
                    if self._policy.jitter_fraction > 0:
                        spread = delay * self._policy.jitter_fraction
                        delay += random.uniform(-spread, spread)
                    # 抖动不能缩短服务器要求的等待，也不能突破单次延迟上限。
                    retry_after = retry_after_seconds(error) or 0.0
                    delay = min(max(delay, retry_after), self._policy.max_delay_seconds)
                    self._logger.warning(
                        "model_request_retry model=%s category=%s "
                        "retry=%d delay=%.3f phase=scheduled",
                        attempt_model,
                        category,
                        retry_number,
                        delay,
                    )
                    self._wait_before_retry(delay, should_cancel)
                    continue

                duration = self._clock() - started_at
                self._metrics.record_failure(duration)
                self._logger.error(
                    "model_request_failed model=%s category=%s "
                    "partial=false attempts=%d duration=%.3f",
                    attempt_model,
                    category,
                    attempt_index + 1,
                    duration,
                )
                suffix = tr("，已达到最大重试次数") if retryable else ""
                raise ModelCallError(
                    f"{message}{suffix}。",
                    category=category,
                    retryable=retryable,
                    partial=False,
                ) from error

            finally:
                # 包括失败/重试/流被关闭的尝试；无 usage 的失败不能伪装成零用量。
                if exact_usage is not None:
                    self._record_exact_usage(attempt_model, exact_usage)
                else:
                    self._metrics.record_token_usage(
                        estimated_input_tokens,
                        estimate_text_tokens("\n".join(estimated_output_parts)), exact=False,
                    )
                    if not completed_attempt:
                        self._metrics.usage_unknown_attempts += 1

            duration = self._clock() - started_at
            self._metrics.record_success(duration)
            self._logger.info(
                "model_request_succeeded model=%s attempts=%d duration=%.3f",
                attempt_model,
                attempt_index + 1,
                duration,
            )
            return

    def _record_exact_usage(self, model: str, usage: UsageUpdate) -> None:
        self._metrics.record_token_usage(usage.input_tokens, usage.output_tokens, exact=True)
        if self._on_usage is not None:
            try:
                self._on_usage(model, usage)
            except Exception:
                # 写入失败不能触发模型重试，也不能把本机路径等异常细节写入日志。
                self._logger.warning("model_usage_callback_failed")

    def _wait_before_retry(
        self,
        delay_seconds: float,
        should_cancel: Callable[[], bool] | None,
    ) -> None:
        """等待退避时间，期间轮询取消信号以便界面停止按钮立即生效。"""
        if should_cancel is None:
            self._sleeper(delay_seconds)
            return
        remaining = delay_seconds
        while remaining > 0:
            if should_cancel():
                raise ModelCancelledError(tr("等待重试时收到停止请求。"))
            slice_seconds = min(CANCEL_POLL_INTERVAL_SECONDS, remaining)
            self._sleeper(slice_seconds)
            remaining -= slice_seconds
        if should_cancel():
            raise ModelCancelledError(tr("等待重试时收到停止请求。"))

    @staticmethod
    def _event_token_text(event: StreamEvent) -> str:
        if isinstance(event, (TextDelta, ReasoningDelta)):
            return event.content
        if isinstance(event, ToolCallRequest):
            return json.dumps(
                event.as_message_dict(),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        return ""
