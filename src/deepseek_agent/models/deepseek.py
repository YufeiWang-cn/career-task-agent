"""通过 OpenAI 兼容接口将 DeepSeek 流式响应转换为内部事件。"""

from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from openai import OpenAI as Client
    from openai.types.chat import ChatCompletionChunk
    from ..config import Settings

from ..i18n import tr
from ..conversation import Message
from .base import (
    ModelProtocolError,
    ReasoningDelta,
    StreamEvent,
    TextDelta,
    ToolCallRequest,
    UsageUpdate,
)


DEEPSEEK_MODELS = (
    "deepseek-v4-flash",
    "deepseek-v4-pro",
)


def _create_client(*, api_key: str, base_url: str, timeout: float, max_retries: int) -> "Client":
    """推迟导入模型 SDK，打开本地会话和审阅报告无需创建 HTTP 客户端。"""
    from openai import OpenAI as SDKClient

    return SDKClient(api_key=api_key, base_url=base_url, timeout=timeout, max_retries=max_retries)


# 保留调用方注入客户端工厂的入口。
OpenAI = _create_client


@dataclass(slots=True)
class _PendingToolCall:
    """按调用索引累计 SDK 分批返回的工具调用字段。"""

    call_id: str = ""
    name_parts: list[str] = field(default_factory=list)
    argument_parts: list[str] = field(default_factory=list)

    def append(self, tool_call: Any) -> None:
        """合并一个工具调用增量，并拒绝互相冲突的调用标识。"""
        if tool_call.id:
            if self.call_id and self.call_id != tool_call.id:
                raise ModelProtocolError(tr("同一工具调用索引返回了不同的调用 ID。"))
            self.call_id = tool_call.id
        if tool_call.function:
            if tool_call.function.name:
                self.name_parts.append(tool_call.function.name)
            if tool_call.function.arguments:
                self.argument_parts.append(tool_call.function.arguments)

    def build(self, index: int) -> ToolCallRequest:
        """生成完整工具调用，并确保模型已经返回工具名称。"""
        name = "".join(self.name_parts)
        if not name:
            raise ModelProtocolError(tr("索引 {0} 的工具调用缺少工具名称。", index))
        return ToolCallRequest(
            id=self.call_id or f"tool_call_{index}",
            name=name,
            arguments="".join(self.argument_parts) or "{}",
        )


class DeepSeekModel:
    """封装 DeepSeek 客户端、模型切换和流式工具调用片段拼接。"""

    def __init__(self, settings: "Settings", *, client: "Client | None" = None) -> None:
        """未注入客户端时按需创建，外部传入的客户端由调用方关闭。"""
        self._model_name = settings.model
        self._max_output_tokens = settings.max_output_tokens
        self._settings = settings
        self._client: Client | None = client

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def available_models(self) -> tuple[str, ...]:
        if self._model_name in DEEPSEEK_MODELS:
            return DEEPSEEK_MODELS
        return (self._model_name, *DEEPSEEK_MODELS)

    def select_model(self, model_name: str) -> None:
        normalized_name = model_name.strip()
        if normalized_name not in self.available_models:
            raise ValueError(tr("不支持的模型：{0}", normalized_name))
        self._model_name = normalized_name

    def stream(
        self,
        messages: Sequence[Message],
        tools: Sequence[dict[str, Any]],
    ) -> Iterable[StreamEvent]:
        request: dict[str, Any] = {
            "model": self._model_name,
            "messages": list(messages),
            "stream": True,
            "max_tokens": self._max_output_tokens,
            # OpenAI 兼容端点默认不在流式分片中返回用量，
            # 不带这个开关 UsageUpdate 永远不会触发，token 统计只能靠估算。
            "stream_options": {"include_usage": True},
        }
        if tools:
            request["tools"] = list(tools)
        # 旧会话无法恢复原始协议内容；保留历史，并在本次请求禁用思考模式。
        # 只看最后一条助手消息：更早的旧回复缺 reasoning_content 不应把
        # 整个会话永久锁定在无思考模式，新回复一旦带回 reasoning 即恢复。
        last_assistant = next(
            (
                message
                for message in reversed(messages)
                if message.get("role") == "assistant"
            ),
            None,
        )
        if last_assistant is not None and not isinstance(
            last_assistant.get("reasoning_content"), str
        ):
            request["extra_body"] = {"thinking": {"type": "disabled"}}

        if self._client is None:
            self._client = OpenAI(
                api_key=self._settings.api_key,
                base_url=self._settings.base_url,
                timeout=self._settings.request_timeout,
                # 重试由运行时统一计费和控制。
                max_retries=0,
            )
        response = self._client.chat.completions.create(**request)
        try:
            yield from self._decode_stream(response)
        finally:
            # 提前停止时 SDK 可能仍持有迭代器。只释放本次响应，保留可复用的客户端。
            close = getattr(response, "close", None)
            if callable(close):
                # 清理失败不能覆盖原始错误，也不能让已返回的内容触发重试。
                with suppress(Exception):
                    close()

    @staticmethod
    def _decode_stream(response: Iterable["ChatCompletionChunk"]) -> Iterable[StreamEvent]:
        # SDK 会把同一个工具调用拆成多个增量，因此需要按索引重新拼接。
        pending_tool_calls: dict[int, _PendingToolCall] = {}
        finish_reasons: set[str] = set()

        for chunk in response:
            usage = getattr(chunk, "usage", None)
            if usage is not None:
                prompt_tokens = getattr(usage, "prompt_tokens", None)
                completion_tokens = getattr(usage, "completion_tokens", None)
                total_tokens = getattr(usage, "total_tokens", None)
                if (
                    isinstance(prompt_tokens, int)
                    and not isinstance(prompt_tokens, bool)
                    and isinstance(completion_tokens, int)
                    and not isinstance(completion_tokens, bool)
                    and isinstance(total_tokens, int)
                    and not isinstance(total_tokens, bool)
                ):
                    yield UsageUpdate(
                        input_tokens=prompt_tokens,
                        output_tokens=completion_tokens,
                        total_tokens=total_tokens,
                    )
            if not chunk.choices:
                continue

            choice = chunk.choices[0]
            if finish_reasons and choice.delta and choice.delta.tool_calls:
                raise ModelProtocolError(tr("模型已结束响应，不能继续追加工具调用。"))
            if choice.finish_reason:
                finish_reasons.add(choice.finish_reason)
            delta = choice.delta
            if delta is None:
                continue
            reasoning = getattr(delta, "reasoning_content", None)
            if isinstance(reasoning, str) and reasoning:
                yield ReasoningDelta(reasoning)
            if delta.content:
                yield TextDelta(delta.content)

            for tool_call in delta.tool_calls or ():
                index = tool_call.index
                if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                    raise ModelProtocolError(tr("工具调用分片缺少有效的非负索引。"))
                pending_tool_calls.setdefault(index, _PendingToolCall()).append(
                    tool_call
                )

        unsupported_reasons = finish_reasons - {"stop", "tool_calls"}
        if unsupported_reasons:
            reasons = "、".join(sorted(unsupported_reasons))
            raise ModelProtocolError(tr("模型流式响应异常结束：{0}。", reasons))

        if not pending_tool_calls:
            if "tool_calls" in finish_reasons:
                raise ModelProtocolError(tr("模型声明工具调用结束，但未返回任何调用。"))
            return
        if finish_reasons != {"tool_calls"}:
            raise ModelProtocolError(tr("工具调用缺少明确的 tool_calls 结束标记，已取消整批调用。"))

        # 先校验整批，避免后续调用损坏时已发出前面的请求。
        requests = [pending_tool_calls[i].build(i) for i in sorted(pending_tool_calls)]
        if len({request.id for request in requests}) != len(requests):
            raise ModelProtocolError(tr("不同工具调用索引返回了重复的调用 ID。"))
        yield from requests
