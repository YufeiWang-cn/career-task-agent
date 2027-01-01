"""工作台草稿与会话的对应关系。切换语言会重建输入框，不在这里持有控件。"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtGui import QTextCursor

from ..i18n import tr
from .drafts import DraftQueue

if TYPE_CHECKING:
    from ..presentation.recovery import TurnRecovery
    from .widgets import Composer


class DraftEditor:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.queue = DraftQueue()
        self._opening: str | None = None

    def count(self, prompt: Composer) -> int:
        return int(bool(prompt.toPlainText().strip())) + self.queue.count()

    def discard(self, prompt: Composer, session_id: str) -> None:
        # 列表可能暂时跳过读取失败的文件，只有明确的删除成功事件才能丢弃草稿。
        self.queue.discard(session_id)
        if self.session_id == session_id:
            prompt.clear()

    def select(self, prompt: Composer, target: str) -> None:
        incoming = self.queue.take(target, oldest=self._opening == target)
        current = prompt.toPlainText()
        if self.session_id != target or current != incoming:
            self.queue.store(self.session_id, current)
        self.session_id = target
        prompt.setPlainText(incoming)
        prompt.moveCursor(QTextCursor.MoveOperation.End)

    def open_next(self, prompt: Composer, open_session: Callable[[str], None]) -> str:
        target = self.queue.next_session()
        if target is None:
            return ""
        # 跨会话时侧栏只在成功打开后同步触发 select，失败时不取走草稿。
        self._opening = target
        try:
            if target == self.session_id:
                self.select(prompt, target)
            else:
                open_session(target)
        finally:
            self._opening = None
        if self.session_id == target:
            prompt.setFocus()
            return tr("已切换到草稿，可继续编辑。")
        self.queue.defer(target)
        return tr("未能打开会话，草稿已保留。")

    @staticmethod
    def fill(prompt: Composer, text: str) -> None:
        if prompt.toPlainText().strip():
            prompt.appendPlainText(text)
        else:
            prompt.setPlainText(text)
        prompt.moveCursor(QTextCursor.MoveOperation.End)
        prompt.setFocus()

    def recover(
        self, prompt: Composer, session_id: str, original: str, recovery: TurnRecovery,
    ) -> str:
        """只在运行时撤回问题后恢复草稿，绝不重新调用模型或工具。"""
        if not original or self.session_id != session_id:
            return ""
        recovery = recovery.for_session(self.session_id)
        if not recovery.restore_prompt:
            return recovery.notice
        current = prompt.toPlainText()
        if not current.strip():
            self.fill(prompt, original)
        elif current != original:
            self.queue.store(self.session_id, original)
            return tr("，原问题在“其他草稿”中。")
        return tr("，原问题已保留在输入框。")
