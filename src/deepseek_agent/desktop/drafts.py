"""仅在窗口内保留草稿，原问题与下一条输入始终分开。"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class _Draft:
    session: str
    text: str = field(repr=False)


class DraftQueue:
    """输入框外的草稿按暂存顺序排列，同一会话可以有多份。"""

    def __init__(self) -> None:
        self._items: list[_Draft] = []

    def store(self, session: str, text: str) -> None:
        if not text:
            return
        draft = _Draft(session, text)
        if draft in self._items:
            self._items.remove(draft)
        self._items.append(draft)

    def discard(self, session: str) -> None:
        self._items = [item for item in self._items if item.session != session]

    def defer(self, session: str) -> None:
        """会话暂不可用时整组后移，组内的暂存顺序不变。"""
        self._items.sort(key=lambda item: item.session == session)

    def count(self) -> int:
        return sum(bool(item.text.strip()) for item in self._items)

    def next_session(self) -> str | None:
        return next((item.session for item in self._items if item.text.strip()), None)

    def take(self, session: str, *, oldest: bool) -> str:
        # 从侧栏切回时继续最近的编辑。点“其他草稿”时轮换最早暂存的有效内容。
        items = iter(self._items) if oldest else reversed(self._items)
        for item in items:
            if item.session == session and (not oldest or item.text.strip()):
                self._items.remove(item)
                return item.text
        return ""
