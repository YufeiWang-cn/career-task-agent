"""闭合中断时的最后一批工具请求，生成可随会话保存的提示。"""

from collections import Counter
from collections.abc import Iterator, Sequence

from ..i18n import tr
from ..conversation import Message
from ..models import ToolCallRequest
from ..tool_execution import ToolExecutionRecord, ToolExecutionStatus
from .outcome import RunStatus


def pending_requests(messages: Sequence[Message]) -> Iterator[ToolCallRequest]:
    """工具按请求顺序串行处理，只有末批可能缺少后缀结果，调用 ID 可跨批复用。"""
    answered = 0
    for message in reversed(messages):
        if message["role"] == "tool":
            answered += 1
            continue
        for call in message.get("tool_calls", [])[answered:]:
            function = call["function"]
            yield ToolCallRequest(call["id"], function["name"], function["arguments"])
        return


def interruption_message(
    status: RunStatus, records: Sequence[ToolExecutionRecord], *, conflict: bool = False,
) -> str:
    """只使用固定文案和计数，避免把工具输出、参数或异常提升为助手消息。"""
    reason = tr("本轮已停止。") if status is RunStatus.CANCELLED else tr("本轮因调用失败而中断。")
    if conflict:
        reason = tr("会话已变化或无法读取，本轮已中断。")
    counts = Counter(record.status for record in records)
    labels = {
        ToolExecutionStatus.RESULT_UNKNOWN: tr("待核对"),
        ToolExecutionStatus.SUCCEEDED: tr("成功"),
        ToolExecutionStatus.FAILED: tr("失败"),
        ToolExecutionStatus.REJECTED: tr("已拒绝"),
        ToolExecutionStatus.SKIPPED: tr("已跳过"),
    }
    details = tr("，").join(tr("{0} {1} 项", label, counts[key]) for key, label in labels.items() if counts[key])
    if counts[ToolExecutionStatus.RESULT_UNKNOWN]:
        advice = tr("结果未知的操作可能已经生效。请先以只读方式核对实际状态，不要重复执行。")
    elif any(record.may_have_side_effect for record in records):
        advice = tr("已执行的操作不会自动撤销。请先核对结果，避免重复执行。")
    elif all(not record.execution_started for record in records):
        advice = tr("本轮工具均未执行。")
    else:
        advice = tr("请核对工具结果后再继续。")
    return tr("{0}{1}。\n\n{2}工具记录已保留在当前对话中。", reason, details, advice)
