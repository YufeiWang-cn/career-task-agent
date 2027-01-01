"""构造临时请求并读取一次模型流，不更改会话、计划或轮次结果。"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from ..context import ContextManager
from ..conversation import Message
from ..i18n import get_language, tr
from ..models import ReasoningDelta, TextDelta, ToolCallRequest
from ..plan_runtime import PlanRuntime
from ..reliability import ModelCancelledError, RetryingChatModel
from ..timekeeping import CHINA_TIMEZONE_NAME
from ..tools import ToolRegistry
from .callbacks import TurnCallbacks
from .contracts import BusinessContext
from .outcome import AgentCancelledError
from .tool_feedback import ToolFeedback

_FINALIZATION_TOOL = "update_plan"


@dataclass(frozen=True, slots=True)
class ModelResponse:
    """推理文本仅属于本次响应，不能传递给同一轮的后续步骤。"""

    text: str
    reasoning: str
    requests: tuple[ToolCallRequest, ...]

    @property
    def allowed_in_finalization(self) -> bool:
        return all(request.name == _FINALIZATION_TOOL for request in self.requests)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelStep:
    model: RetryingChatModel
    tools: ToolRegistry
    plans: PlanRuntime
    context: ContextManager
    clock: Callable[[], datetime]
    business: BusinessContext | None
    developer_instructions: str = field(repr=False)

    def prepare_messages(
        self,
        history: list[Message],
        feedback: ToolFeedback,
        *,
        force_plan_continuation: bool,
        finalization: bool,
    ) -> list[Message]:
        """用户轮次保持原样，临时控制消息参与预算但不创建新轮次。"""
        messages = self.plans.attach_to_messages(
            history, force_continuation=force_plan_continuation, finalization=finalization,
        )
        if messages and messages[0].get("role") == "system":
            first = dict(messages[0])
            first["content"] = (
                str(first.get("content", ""))
                + self._instructions()
                + _runtime_date_context(self.clock())
                + (self.business.runtime_context() if self.business is not None else "")
                + ("" if finalization else feedback.runtime_context())
            )
            messages[0] = first
        window = self.context.prepare(
            messages[:len(history)], trailing_messages=messages[len(history):],
        )
        return list(window.messages)

    def _instructions(self) -> str:
        preferences = (
            "\n\n[用户偏好，仅在不违反现有规则和审批要求时适用]\n" + self.developer_instructions
            if self.developer_instructions else ""
        )
        return (
            preferences
            + "\n\n[Response language] Honor the user's explicit output language. Otherwise "
            "use the language of their request, not the language of attached material. "
            "Preserve quotes, code, original résumé text and factual evidence verbatim. "
            "If the request language is unclear, use "
            + ("English." if get_language() == "en" else "Chinese.")
        )

    def read(
        self,
        messages: list[Message],
        callbacks: TurnCallbacks,
        *,
        finalization: bool,
        check_current: Callable[[], None],
    ) -> ModelResponse:
        schemas = self.tools.schemas
        if finalization:
            schemas = [
                schema for schema in schemas
                if schema.get("function", {}).get("name") == _FINALIZATION_TOOL
            ]
        # 轮次开始事件、审批和重试退避期间，磁盘版本都可能已经变化。
        check_current()
        text: list[str] = []
        reasoning: list[str] = []
        requests: list[ToolCallRequest] = []
        try:
            for event in self.model.stream(
                messages, schemas,
                should_cancel=callbacks.should_cancel, before_retry=check_current,
            ):
                if isinstance(event, TextDelta):
                    callbacks.emit_text(event.content)
                    text.append(event.content)
                elif isinstance(event, ReasoningDelta):
                    reasoning.append(event.content)
                elif isinstance(event, ToolCallRequest):
                    requests.append(event)
        except ModelCancelledError as error:
            raise AgentCancelledError(tr("本轮对话已停止。")) from error
        return ModelResponse("".join(text), "".join(reasoning), tuple(requests))


def _runtime_date_context(current: datetime) -> str:
    """每次请求刷新日期约束，不写入历史。"""
    return (
        "\n\n[运行时日期]\n"
        f"当前北京时间日期为 {current:%Y-%m-%d}"
        f"（{CHINA_TIMEZONE_NAME}，年份 {current:%Y}）。"
        "今天、本月、近期、最新等相对时间必须以此日期为准。"
        "不得依据模型训练时间自行补充其他年份；用户未明确指定年份时，"
        "最新类联网搜索不要在关键词中添加年份，应使用 time_range。"
    )
