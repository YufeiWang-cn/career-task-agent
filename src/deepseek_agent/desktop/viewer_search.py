"""在详情和审批窗口的当前页签中查找，不读取或改写原文副本。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTabWidget, QWidget,
)

from ..i18n import tr


class ViewerSearch(QWidget):
    active_changed = Signal(bool)

    def __init__(self, dialog: QWidget, tabs: QTabWidget) -> None:
        super().__init__(dialog)
        self._tabs = tabs
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setAccessibleName(tr("查找当前页"))
        self.search.setPlaceholderText(tr("查找当前页    Enter 下一处"))
        self.search.setClearButtonEnabled(True)
        row.addWidget(self.search, 1)
        self.find_status = QLabel()
        self.find_status.setObjectName("muted")
        row.addWidget(self.find_status)
        self.previous_button = QPushButton(tr("上一处"))
        self.next_button = QPushButton(tr("下一处"))
        self.close_find_button = QPushButton(tr("收起  Esc"))
        for button, hint in (
            (self.previous_button, tr("上一处  Shift+F3")),
            (self.next_button, tr("下一处  F3")),
            (self.close_find_button, tr("收起查找  Esc")),
        ):
            button.setAutoDefault(False)
            button.setToolTip(hint)
            row.addWidget(button)
        self.next_button.clicked.connect(self._next)
        self.previous_button.clicked.connect(self._previous)
        self.close_find_button.clicked.connect(self._dismiss)
        self.search.textChanged.connect(self.find_status.clear)
        tabs.currentChanged.connect(self.find_status.clear)
        QShortcut(QKeySequence.StandardKey.Find, dialog).activated.connect(self.open_search)
        QShortcut(QKeySequence("F3"), dialog).activated.connect(self._next)
        QShortcut(QKeySequence("Shift+F3"), dialog).activated.connect(self._previous)
        QShortcut(QKeySequence("Esc"), self).activated.connect(self._dismiss)
        # 查找栏内的回车不能触发审批窗口的默认拒绝按钮。
        for key in ("Return", "Enter"):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self._enter)
        self.hide()

    def open_search(self) -> None:
        self.show()
        self.active_changed.emit(True)
        self.search.setFocus()
        self.search.selectAll()

    def _dismiss(self) -> None:
        self.hide()
        self.active_changed.emit(False)
        self.find_status.clear()
        self._tabs.currentWidget().setFocus()

    def _enter(self) -> None:
        focused = self.focusWidget()
        if focused is self.previous_button:
            self._previous()
        elif focused is self.close_find_button:
            self._dismiss()
        else:
            self._next()

    def _next(self) -> None:
        self._find(backward=False)

    def _previous(self) -> None:
        self._find(backward=True)

    def _find(self, *, backward: bool) -> None:
        query = self.search.text()
        if self.isHidden() or not query:
            self.open_search()
        if not query:
            return
        editor = self._tabs.currentWidget()
        if not isinstance(editor, QPlainTextEdit):
            return
        # 先用独立光标查找。只有命中时才移动控件的选区和滚动条。
        cursor = editor.textCursor()
        document = editor.document()
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        start = cursor.selectionStart() if backward else cursor.selectionEnd()
        match = document.find(query, start, flags)
        status = ""
        if match.isNull():
            edge = document.characterCount() - 1 if backward else 0
            match = document.find(query, edge, flags)
            status = tr("已回到末尾") if backward else tr("已回到开头")
        if match.isNull():
            self.find_status.setText(tr("未找到"))
            return
        self.find_status.setText(status)
        editor.setTextCursor(match)
        editor.ensureCursorVisible()
