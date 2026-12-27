"""跨轮保留已核对的工具状态，不持有工具参数、返回正文或历史消息。"""

from collections import OrderedDict

from ..conversation import Message
from .outcome import TurnOutcome

STATUS_LIMIT = 1024


def _signature(message: Message) -> int | None:
    """进程内核对重载的工具消息。散列值不写入会话，也不作为授权依据。"""
    if message.get("role") != "tool":
        return None
    fields = (message.get("tool_call_id"), message.get("name"), message.get("content"))
    if not all(isinstance(field, str) for field in fields):
        return None
    return hash(fields)


class ToolHistory:
    """每个 Agent 独立维护，位置与 history_page 一致，不计 system 消息。"""

    def __init__(self) -> None:
        self._entries: OrderedDict[tuple[str, int], tuple[int, str]] = OrderedDict()

    def remember(
        self, session_id: str, messages: list[Message], checkpoint: int, outcome: TurnOutcome
    ) -> None:
        records = outcome.tool_records
        if not records or not outcome.history_preserved or outcome.session_id != session_id:
            return
        if not 1 <= checkpoint < len(messages) or messages[checkpoint].get("role") != "user":
            return

        # 仅检查本轮尾部。中断后补齐的 skipped 也有消息，但没有实时事件。
        verified: list[tuple[int, int, str]] = []
        for index in range(len(messages) - 1, checkpoint, -1):
            message = messages[index]
            if message.get("role") == "user":
                return
            if message.get("role") != "tool":
                continue
            if len(verified) == len(records):
                return
            record = records[-1 - len(verified)]
            signature = _signature(message)
            if (
                signature is None
                or message.get("tool_call_id") != record.call_id
                or message.get("name") != record.tool_name
                or message.get("content") != record.model_result
            ):
                return
            verified.append((index - 1, signature, record.status.value))
            if len(verified) == STATUS_LIMIT:
                break

        if len(verified) != min(STATUS_LIMIT, len(records)):
            return
        for position, signature, status in reversed(verified):
            key = (session_id, position)
            self._entries[key] = (signature, status)
            self._entries.move_to_end(key)
            if len(self._entries) > STATUS_LIMIT:
                self._entries.popitem(last=False)

    def page(self, session_id: str, start: int, messages: list[Message]) -> dict[int, str]:
        statuses = {}
        for position, message in enumerate(messages, start):
            entry = self._entries.get((session_id, position))
            if entry is not None and _signature(message) == entry[0]:
                statuses[position] = entry[1]
        return statuses

    def discard(self, session_id: str) -> None:
        for key in list(self._entries):
            if key[0] == session_id:
                del self._entries[key]

    def reconcile(self, session_id: str, messages: list[Message]) -> None:
        # 切回的会话可能已被其他实例截短或改写。只核对缓存涉及的位置。
        for key in list(self._entries):
            owner, position = key
            if owner != session_id:
                continue
            index = position + 1
            if index >= len(messages) or _signature(messages[index]) != self._entries[key][0]:
                del self._entries[key]
