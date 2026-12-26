"""只在 --self-check 中使用真实 SDK 和本地模拟的聊天补全流。"""

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

from openai import DefaultHttpxClient, OpenAI

from ..agent import Agent
from ..config import Settings
from ..models import DeepSeekModel
from ..tools import CalculatorTool, ToolRegistry


def _http_module() -> ModuleType:
    # SDK 2.x 与 3.x 的默认传输不同。只接受 SDK 已加载且类型匹配的实现。
    for name in ("httpx2", "httpx"):
        module = sys.modules.get(name)
        if module is not None and issubclass(DefaultHttpxClient, module.Client):
            return module
    raise RuntimeError("缺少匹配的 SDK 离线传输，已停止自检。")


def _stream(tool_turn: bool) -> Iterator[bytes]:
    """按 SSE 协议传递参数增量、单独的用量分片和结束标记。"""
    def frame(choices: list[dict[str, Any]], **extra: Any) -> bytes:
        chunk = dict(id="offline", model="offline", created=1, object="chat.completion.chunk",
                     choices=choices, **extra)
        return ("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode()

    def delta(finish: str | None = None, **fields: Any) -> bytes:
        return frame([dict(index=0, delta=fields, finish_reason=finish)])

    if tool_turn:
        yield delta(role="assistant", reasoning_content="offline-marker")
        yield delta(tool_calls=[{
            "index": 0, "id": "call_offline", "type": "function",
            "function": {"name": "calculator", "arguments": '{"expression":"6'},
        }])
        yield delta(tool_calls=[{"index": 0, "function": {"arguments": '*7"}'}}])
        yield delta("tool_calls")
    else:
        yield delta(role="assistant", content="结果")
        yield delta(content="是 42")
        yield delta("stop")
    yield frame([], usage=dict(prompt_tokens=5, completion_tokens=3, total_tokens=8))
    yield b"data: [DONE]\n\n"


def check_chat(directory: Path) -> None:
    """在独立的临时目录里完成一次计算，不监听端口、不使用实际密钥。"""
    http = _http_module()
    requests: list[dict[str, Any]] = []

    def respond(request: Any) -> Any:
        if request.method != "POST" or str(request.url) != "https://example.invalid/v1/chat/completions":
            raise RuntimeError("聊天补全请求地址异常。")
        requests.append(json.loads(request.content))
        return http.Response(200, headers={"Content-Type": "text/event-stream"},
                             content=_stream(tool_turn=len(requests) == 1))

    directory.mkdir()
    settings = Settings(
        api_key="offline", base_url="https://example.invalid/v1", model="offline",
        system_prompt="离线自检", storage_root=directory, workspace_root=directory,
        max_retries=0, max_model_calls_per_turn=2,
    )
    visible: list[str] = []
    with (
        http.Client(transport=http.MockTransport(respond), trust_env=False) as transport,
        OpenAI(
            api_key=settings.api_key, base_url=settings.base_url, max_retries=0,
            http_client=transport,
        ) as client,
    ):
        agent = Agent(
            settings, model=DeepSeekModel(settings, client=client),
            tools=ToolRegistry([CalculatorTool()]),
        )
        outcome = agent.chat("计算 6*7", on_text=visible.append)

    if len(requests) != 2 or not all(
        body.get("stream") is True and body.get("stream_options") == {"include_usage": True}
        for body in requests
    ):
        raise RuntimeError("SDK 流式请求不完整。")
    assistant, result = requests[1]["messages"][-2:]
    if (
        assistant.get("reasoning_content") != "offline-marker"
        or result.get("role") != "tool"
        or result.get("tool_call_id") != "call_offline"
        or result.get("content") != "42"
        or outcome.tool_calls_completed != 1
    ):
        raise RuntimeError("SDK 未正确回传工具结果。")
    if not outcome.succeeded or outcome.final_text != "结果是 42" or "".join(visible) != "结果是 42":
        raise RuntimeError("SDK 流式回复异常。")
    metrics = agent.runtime_metrics
    if (metrics.usage_api_reports, metrics.input_tokens, metrics.output_tokens) != (2, 10, 6):
        raise RuntimeError("SDK 未正确统计流式用量。")
