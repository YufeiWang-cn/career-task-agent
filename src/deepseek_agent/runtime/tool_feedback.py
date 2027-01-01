"""仅在当前轮次内引导模型纠错，并跳过无效的重复工具请求。"""

import hashlib
import json

from ..i18n import tr
from ..models import ToolCallRequest
from ..tool_execution import ToolExecutionRecord, ToolExecutionStatus

_CallKey = tuple[str, bytes]
_REPEATED = (
    "同一工具和参数已连续失败两次。请根据工具结果修正参数或改用其他可行方法，"
    "不要原样重试。没有可行方法时，说明阻碍并指出需要补充的信息。"
)
_REJECTED = "用户已拒绝此操作。请尊重用户决定，不要重复申请或绕过确认。"
_UNKNOWN = "先前操作的结果未知，可能已产生副作用。请先只读核对实际状态，无法核对时明确告知用户。"


def _call_key(name: str, raw: str) -> _CallKey:
    # 忽略调用 ID、对象键顺序、缩进和转义差异，保留数组顺序和字符串内部空格。
    try:
        normalized = json.dumps(json.loads(raw or "{}"), sort_keys=True, separators=(",", ":"))
    except (ValueError, RecursionError):
        # 损坏的 JSON 仍由原执行器报错，只比较原样重复的请求。
        normalized = raw
    return name, hashlib.sha256(normalized.encode("utf-8", "surrogatepass")).digest()


class ToolFeedback:
    """普通失败按连续次数处理，拒绝或结果未知的请求在本轮持续受保护。"""

    def __init__(self) -> None:
        self._protected: dict[_CallKey, str] = {}
        self._last_failure: _CallKey | None = None
        self._repeated = False
        self._guidance = ""

    def skip_reason(self, request: ToolCallRequest) -> str | None:
        if not self._protected and not self._repeated:
            return None
        key = _call_key(request.name, request.arguments)
        if key in self._protected:
            self._guidance = self._protected[key]
        elif self._repeated and self._last_failure == key:
            self._guidance = _REPEATED
        else:
            return None
        return tr("本次重复请求已跳过，未执行。") + self._guidance

    def observe(self, record: ToolExecutionRecord) -> None:
        if record.status is ToolExecutionStatus.SKIPPED:
            return
        if record.status is ToolExecutionStatus.FAILED:
            key = _call_key(record.tool_name, record.raw_arguments)
            self._repeated = self._last_failure == key
            self._last_failure = key
            if self._repeated:
                self._guidance = _REPEATED
            elif record.arguments is None:
                self._guidance = tr("工具调用失败。请检查工具是否可用，并按定义提交有效的 JSON 对象。")
            else:
                self._guidance = tr("工具调用失败。请根据工具结果检查参数和前置条件，修正后再继续。")
            return

        self._last_failure = None
        self._repeated = False
        self._guidance = ""
        if record.status in {ToolExecutionStatus.REJECTED, ToolExecutionStatus.RESULT_UNKNOWN}:
            self._guidance = (
                _REJECTED if record.status is ToolExecutionStatus.REJECTED else _UNKNOWN
            )
            self._protected[_call_key(record.tool_name, record.raw_arguments)] = self._guidance

    def runtime_context(self) -> str:
        # 只传递固定指令，不把工具名、参数或错误正文提升到系统提示。
        return "\n\n[工具反馈]\n" + self._guidance if self._guidance else ""
