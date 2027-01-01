"""每轮独立分配事件序号，同时兼容各客户端的分项回调。"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ..i18n import tr
from ..models import ToolCallRequest
from ..tool_execution import ToolExecutionStatus
from .events import AgentEvent
from .outcome import AgentCancelledError
from .state import TurnRuntimeState

TextCallback = Callable[[str], None]
ToolCallCallback = Callable[[ToolCallRequest], None]
ToolResultCallback = Callable[[ToolCallRequest, str, ToolExecutionStatus], None]
AgentEventCallback = Callable[[AgentEvent], None]
CancelCheck = Callable[[], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnCallbacks:
    """只在本轮调用栈中传递，不在运行时长期保存界面引用。"""

    run_id: str
    turn: TurnRuntimeState = field(repr=False)
    on_text: TextCallback | None = None
    on_tool_call: ToolCallCallback | None = None
    on_tool_result: ToolResultCallback | None = None
    on_event: AgentEventCallback | None = None
    should_cancel: CancelCheck | None = None

    def emit(self, event: AgentEvent) -> None:
        # 同一轮可以分批调度工具，也可以更换订阅者。序号始终跟随轮次。
        self.turn.event_sequence += 1
        if self.on_event is not None:
            self.on_event(
                replace(
                    event, run_id=self.run_id, turn_id=self.turn.id,
                    sequence=self.turn.event_sequence,
                )
            )

    def emit_text(self, content: str) -> None:
        self.emit(AgentEvent.text_delta(content))
        if self.on_text is not None:
            self.on_text(content)

    def check_cancelled(self) -> None:
        if self.should_cancel is not None and self.should_cancel():
            raise AgentCancelledError(tr("本轮对话已停止。"))
