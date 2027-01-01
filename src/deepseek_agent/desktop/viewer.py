"""Qt 只读详情与工具审批窗口。审批仅返回决定，不执行工具。"""

import json
import re
from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QFontDatabase,
    QKeySequence,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from ..presentation.json_preview import json_preview
from ..tools import Tool
from .viewer_search import ViewerSearch


@dataclass(frozen=True, slots=True)
class ConfirmationRequest:
    tool: Tool
    arguments: str


_HUNK = re.compile(r"^@@ -(\d{1,12})(?:,(\d{1,12}))? \+(\d{1,12})(?:,(\d{1,12}))? @@")


def _show_diff(editor: QPlainTextEdit, source: str) -> str:
    """根据每个区块的行数识别文件头，以免将正文中的 --- 和 +++ 误读为路径。"""
    styles = {}
    for kind, fg, bg in (
        ("file", "#172E2C", "#E0EBE8"),
        ("hunk", "#11538B", "#E1F2FF"),
        ("add", "#10613A", "#DBF6E6"),
        ("delete", "#982B39", "#FFE6E8"),
        ("context", "#374E4B", "#FFFFFF"),
    ):
        style = QTextCharFormat()
        style.setForeground(QColor(fg))
        style.setBackground(QColor(bg))
        styles[kind] = style

    files = added = deleted = 0
    old = new = old_left = new_left = 0
    cursor = QTextCursor(editor.document())
    cursor.beginEditBlock()
    for line in source.splitlines():
        left = right = ""
        kind = "context"
        match = _HUNK.match(line)
        if match:
            old, old_left, new, new_left = map(int, match.groups("1"))
            kind = "hunk"
        elif not (old_left or new_left) and line.startswith(("--- ", "+++ ")):
            files += int(line.startswith("+++ "))
            kind = "file"
        elif line.startswith("+"):
            kind = "add"
            added += 1
            if new_left:
                right = str(new)
                new += 1
                new_left -= 1
        elif line.startswith("-"):
            kind = "delete"
            deleted += 1
            if old_left:
                left = str(old)
                old += 1
                old_left -= 1
        elif line.startswith(" ") and old_left and new_left:
            left, right = str(old), str(new)
            old += 1
            new += 1
            old_left -= 1
            new_left -= 1
        cursor.insertText(f"{left:>6} {right:>6}  {line}\n", styles[kind])
    cursor.endEditBlock()
    editor.moveCursor(QTextCursor.MoveOperation.Start)
    return tr("修改差异 · 旧行 / 新行 · {0} 个文件  +{1}  −{2}", files, added, deleted)


class _Viewer(QDialog):
    def __init__(self, parent: QWidget | None, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(960, 660)
        self._sources: list[str] = []
        self._was_maximized = False
        self._scroll_before_fullscreen: dict[QScrollBar, int] = {}
        self._pending_scroll: dict[QScrollBar, int] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        heading = QLabel()
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setText(title)
        heading.setWordWrap(True)
        heading.setStyleSheet("font-size: 17px; font-weight: 600; color: #172E2C")
        self.tabs = QTabWidget()
        self.find_bar = ViewerSearch(self, self.tabs)
        header = QHBoxLayout()
        header.addWidget(heading, 1)
        self.find_button = QPushButton(tr("查找"))
        self.find_button.setAutoDefault(False)
        find_key = QKeySequence(QKeySequence.StandardKey.Find)
        self.find_button.setToolTip(
            tr("查找当前页  ") + find_key.toString(QKeySequence.SequenceFormat.NativeText)
        )
        self.find_button.clicked.connect(self.find_bar.open_search)
        header.addWidget(self.find_button)
        layout.addLayout(header)
        layout.addWidget(self.find_bar)
        layout.addWidget(self.tabs, 1)
        self._actions = QHBoxLayout()
        layout.addLayout(self._actions)
        self.fullscreen_button = self._button(tr("切换全屏  F11"))
        self.fullscreen_button.clicked.connect(self._toggle_fullscreen)
        self._shortcut = QShortcut(QKeySequence("F11"), self)
        self._shortcut.activated.connect(self._toggle_fullscreen)
        self.copy_button = self._button(tr("复制原文"))
        self.copy_button.clicked.connect(self._copy)
        self._actions.addStretch()

    def _button(self, label: str) -> QPushButton:
        button = QPushButton(label)
        button.setAutoDefault(False)
        self._actions.addWidget(button)
        return button

    def _reject_button(self, label: str) -> QPushButton:
        hint = f"{label}  Esc"
        button = self._button(hint)
        button.clicked.connect(self.reject)
        self.find_bar.active_changed.connect(
            lambda active: button.setText(label if active else hint)
        )
        return button

    def _add_text(
        self, title: str, source: str, *, diff: bool = False, preview: str | None = None
    ) -> None:
        editor = QPlainTextEdit()
        editor.setReadOnly(True)
        editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSize(11)
        editor.setFont(font)
        editor.setStyleSheet(
            "QPlainTextEdit { background: white; color: #172E2C; padding: 8px; "
            "border: 1px solid #D7E4E0; selection-background-color: #106757; "
            "selection-color: white; }"
        )
        if diff:
            title = _show_diff(editor, source)
        else:
            editor.setPlainText(source if preview is None else preview)
        self._sources.append(source)
        for bar in (editor.horizontalScrollBar(), editor.verticalScrollBar()):
            bar.valueChanged.connect(self._scroll_moved)
            bar.rangeChanged.connect(self._restore_scroll)
        self.tabs.addTab(editor, title)
        if diff:
            self.tabs.setCurrentWidget(editor)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self._sources[self.tabs.currentIndex()])

    def _scroll_moved(self, value: int) -> None:
        # 离开过边界，即使又滚回最末端，也以新的阅读位置为准。
        bar = self.sender()
        if isinstance(bar, QScrollBar) and value < bar.maximum():
            self._scroll_before_fullscreen.pop(bar, None)
            self._pending_scroll.pop(bar, None)

    def _restore_scroll(self, _minimum: int, maximum: int) -> None:
        # 窗口尺寸变化可能异步生效，隐藏页签则要等到重新显示才更新滚动范围。
        bar = self.sender()
        if isinstance(bar, QScrollBar) and bar in self._pending_scroll:
            if maximum >= self._pending_scroll[bar]:
                bar.setValue(self._pending_scroll.pop(bar))

    def _toggle_fullscreen(self) -> None:
        if not self.isFullScreen():
            self._was_maximized = self.isMaximized()
            self._scroll_before_fullscreen = {
                bar: self._pending_scroll.get(bar, bar.value())
                for editor in self.tabs.findChildren(QPlainTextEdit)
                for bar in (editor.horizontalScrollBar(), editor.verticalScrollBar())
            }
            self._pending_scroll.clear()
            self.showFullScreen()
            return

        # 全屏使可滚动范围缩小。只还原被截到边界的方向，保留用户主动滚动的位置。
        self._pending_scroll = {
            bar: offset for bar, offset in self._scroll_before_fullscreen.items()
            if offset > bar.maximum() and bar.value() == bar.maximum()
        }
        self._scroll_before_fullscreen.clear()
        if self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()


class DetailDialog(_Viewer):
    """完整保留输入文本供复制，包括 Qt 控件会归一化的换行符。"""

    def __init__(
        self, parent: QWidget | None, title: str, content: str, *,
        language: str = "", preview_json: bool = False,
    ) -> None:
        super().__init__(parent, title)
        if preview_json:
            preview = json_preview(content)
            if preview is not None:
                self._add_text(tr("JSON 预览"), content, preview=preview)
            self._add_text(tr("原文"), content)
        else:
            self._add_text(language.upper() or tr("原文"), content, diff=language.lower() == "diff")
        self._reject_button(tr("关闭"))


class ApprovalDialog(_Viewer):
    """只有明确点击同意才能授权。回车、Esc 和关闭窗口均默认拒绝。"""

    def __init__(self, parent: QWidget | None, request: ConfirmationRequest) -> None:
        tool = request.tool
        description = tr(tool.confirmation_description or tool.description)
        super().__init__(parent, tr("确认调用 {0} · {1}", tool.name, description))
        self.decision: Literal["allow", "deny", "stop"] = "deny"
        self._add_text(tr("完整参数"), request.arguments)
        try:
            params = json.loads(request.arguments)
        except (ValueError, RecursionError):
            params = None
        if isinstance(params, dict):
            for key, title in (
                ("content", tr("内容预览")),
                ("text", tr("文本预览")),
                ("old_text", tr("原文本")),
                ("new_text", tr("新文本")),
                ("replacement", tr("替换内容")),
                ("diff", tr("修改差异")),
            ):
                value = params.get(key)
                if isinstance(value, str) and value:
                    self._add_text(title, value, diff=key == "diff")

        self.stop_button = self._button(tr("停止本轮"))
        self.stop_button.clicked.connect(self._stop)
        self.deny_button = self._reject_button(tr("拒绝"))
        self.deny_button.setDefault(True)
        self.deny_button.setFocus()
        self.allow_button = self._button(tr("同意执行"))
        self.allow_button.setProperty("primary", True)
        self.allow_button.clicked.connect(self._allow)

    def _allow(self) -> None:
        self.decision = "allow"
        self.accept()

    def _stop(self) -> None:
        self.decision = "stop"
        self.reject()
