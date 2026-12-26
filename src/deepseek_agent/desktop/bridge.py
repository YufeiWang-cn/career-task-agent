"""让同步工具审批等待用户，窗口关闭和取消均以拒绝结束。"""

from __future__ import annotations

from dataclasses import dataclass, field
from queue import Queue
from threading import Event
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..tools import Tool


@dataclass
class Pending:
    tool: Tool
    arguments: str
    finished: Event = field(default_factory=Event)
    allowed: bool = False


class ApprovalBridge:
    def __init__(self) -> None:
        self.events: Queue[tuple[str, Any]] = Queue()
        self.cancel = Event()

    def confirm(self, tool: Tool, arguments: str) -> bool:
        if self.cancel.is_set():
            return False
        pending = Pending(tool, arguments)
        self.events.put(("approval", pending))
        while not pending.finished.wait(0.1):
            if self.cancel.is_set():
                return False
        return pending.allowed and not self.cancel.is_set()
