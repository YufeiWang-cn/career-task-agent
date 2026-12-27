"""从源码运行一轮离线对话。脚本模型提出请求，真实计算器返回结果。"""

import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

# 允许直接运行本文件。安装包的使用者可以省略这行。
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from deepseek_agent import Agent, AgentEvent, AgentEventType, Settings, TurnOutcome
from deepseek_agent.conversation import Message
from deepseek_agent.models import StreamEvent, TextDelta, ToolCallRequest
from deepseek_agent.tools import CalculatorTool, ToolRegistry


class ScriptedModel:
    """实现 ChatModel.stream 协议，第二次调用直接使用工具返回值。"""

    model_name = "offline-calculator"

    def stream(
        self, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> Iterable[StreamEvent]:
        if messages[-1]["role"] == "tool":
            yield TextDelta("共需准备 ")
            yield TextDelta(f"{messages[-1]['content']} 份材料。")
        else:
            yield ToolCallRequest(
                id="calculate-1", name="calculator", arguments='{"expression":"3 * 14"}'
            )


@contextmanager
def offline_agent() -> Iterator[Agent]:
    """在临时工作区里复用同一个计算器 Agent，离开时清理会话和文件。"""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        workspace = root / "workspace"
        workspace.mkdir()
        settings = Settings(
            api_key="",
            base_url="https://example.invalid",
            model=ScriptedModel.model_name,
            system_prompt="请使用计算器核对数量。",
            workspace_root=workspace,
            storage_root=root / "state",
        )
        yield Agent(settings, model=ScriptedModel(), tools=ToolRegistry([CalculatorTool()]))


def run_demo(
    *,
    on_event: Callable[[AgentEvent], None] | None = None,
    on_text: Callable[[str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> TurnOutcome:
    with offline_agent() as agent:
        return agent.chat(
            "3 个小组，每组需要 14 份材料，一共要准备多少份？",
            on_event=on_event,
            on_text=on_text,
            should_cancel=should_cancel,
        )


def show_event(event: AgentEvent) -> None:
    if event.type == AgentEventType.TOOL_CALL and event.tool_call:
        print(f"调用 {event.tool_call.name}")
    elif event.type == AgentEventType.TOOL_RESULT and event.tool_record:
        print(f"工具状态 {event.tool_record.status.value}")


if __name__ == "__main__":
    outcome = run_demo(on_event=show_event, on_text=lambda chunk: print(chunk, end="", flush=True))
    print(f"\n本轮状态 {outcome.status.value}，完成 {outcome.tool_calls_completed} 次工具调用。")
    if not outcome.succeeded or not all(record.status.succeeded for record in outcome.tool_records):
        raise SystemExit(1)
