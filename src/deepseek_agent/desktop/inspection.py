"""Qt 开发者检查器，仅显示打开窗口时的脱敏快照。"""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from ..agent import Agent
from ..presentation.inspector import snapshot
from .viewer import DetailDialog


class InspectorDialog(QDialog):
    """工具结构、调用顺序与运行计数。不持有 Agent 或真实调用内容。"""

    def __init__(self, parent: QWidget | None, agent: Agent) -> None:
        super().__init__(parent)
        report = snapshot(agent)
        self._definitions = report.definitions
        self.setWindowTitle(tr("开发者检查器"))
        self.resize(930, 690)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        self.summary = QLabel()
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setText(report.summary)
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet(
            "background: #E5F2ED; color: #172E2C; padding: 12px; border-radius: 10px"
        )
        layout.addWidget(self.summary)
        if report.steps:
            layout.addWidget(QLabel(tr("当前会话上一轮工具记录（{0}）", len(report.steps))))
        self.trace = QTreeWidget()
        self.trace.setRootIsDecorated(False)
        self.trace.setHeaderLabels([tr("顺序"), tr("工具"), tr("状态")])
        header = self.trace.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(False)
        for index, (name, state) in enumerate(report.steps, 1):
            QTreeWidgetItem(self.trace, [str(index), name, state])
        self.trace.setVisible(bool(report.steps))
        layout.addWidget(self.trace, 1)

        tools = QHBoxLayout()
        tools.addWidget(QLabel(tr("已注册工具（{0}）", len(self._definitions))))
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("搜索工具名或参数名"))
        self.search.setClearButtonEnabled(True)
        tools.addWidget(self.search, 1)
        layout.addLayout(tools)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.names = QListWidget()
        self.schema = QPlainTextEdit()
        self.schema.setReadOnly(True)
        self.schema.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.schema.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        split.addWidget(self.names)
        split.addWidget(self.schema)
        split.setSizes([260, 610])
        layout.addWidget(split, 2)

        actions = QHBoxLayout()
        actions.addWidget(QLabel(tr("仅显示参数结构，隐藏调用内容及默认值。")))
        actions.addStretch()
        self.copy_button = QPushButton(tr("复制 JSON"))
        self.view_button = QPushButton(tr("全屏查看  F11"))
        self.view_button.setProperty("primary", True)
        close_button = QPushButton(tr("关闭  Esc"))
        for button in (self.copy_button, self.view_button, close_button):
            button.setAutoDefault(False)
            actions.addWidget(button)
        layout.addLayout(actions)
        close_button.clicked.connect(self.reject)
        self.copy_button.clicked.connect(self._copy)
        self.view_button.clicked.connect(self._fullscreen)
        self._shortcut = QShortcut(QKeySequence("F11"), self)
        self._shortcut.activated.connect(self._fullscreen)
        self.search.textChanged.connect(self._filter)
        self.names.currentTextChanged.connect(self._select)
        self.names.itemDoubleClicked.connect(self._fullscreen)
        self._filter("")
        self.search.setFocus()

    def _filter(self, query: str) -> None:
        query = query.strip().casefold()
        matches = [
            name for name, definition in self._definitions.items()
            if query in name.casefold() or query in definition.casefold()
        ]
        current = self.names.currentItem()
        name = current.text() if current else ""
        if name not in matches:
            name = matches[0] if matches else ""
        with QSignalBlocker(self.names):
            self.names.clear()
            self.names.addItems(matches)
            if matches:
                self.names.setCurrentRow(matches.index(name))
        self._select(name)

    def _select(self, name: str) -> None:
        definition = self._definitions.get(name, "")
        empty = tr("没有匹配的工具。") if self._definitions else tr("当前没有注册工具。")
        self.schema.setPlainText(definition or empty)
        # 快照对未提供 schema 的工具返回一条提示，不把它当作 JSON。
        self._source = definition if definition.startswith("{") else ""
        self.copy_button.setEnabled(bool(self._source))
        self.view_button.setEnabled(bool(self._source))

    def _copy(self) -> None:
        if self._source:
            QApplication.clipboard().setText(self._source)

    def _fullscreen(self) -> None:
        if not self._source:
            return
        dialog = DetailDialog(self, tr("工具参数结构"), self._source, language="json")
        try:
            dialog.showFullScreen()
            dialog.exec()
        finally:
            dialog.deleteLater()
