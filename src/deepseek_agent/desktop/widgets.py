"""原生工作台的对话编辑器、欢迎页和通用控件。"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..i18n import get_language, tr


def label(text: str, name: str = "muted") -> QLabel:
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setText(text)
    widget.setObjectName(name)
    return widget


def button(text: str, action: Callable[[], None], role: str | None = None) -> QPushButton:
    item = QPushButton(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.clicked.connect(action)
    if role:
        item.setProperty(role, True)
    return item


class SaveNotice(QFrame):
    """独立于任务状态的保存提示，避免被查找、复制等短时反馈覆盖。"""

    pending_text = "当前会话尚未保存，请保留此窗口。"

    def __init__(self, retry: Callable[[], None]) -> None:
        super().__init__()
        self.setObjectName("saveNotice")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 6, 8, 6)
        self.message = label(tr(self.pending_text), "saveMessage")
        self.message.setWordWrap(True)
        row.addWidget(self.message, 1)
        self.retry = button(tr("重试保存"), retry)
        self.retry.setToolTip(tr("仅保存当前对话和计划，不会重发问题或再次执行工具"))
        self.retry.setAccessibleDescription(self.retry.toolTip())
        row.addWidget(self.retry)
        self.hide()

    def set_pending(self, pending: bool) -> None:
        if not pending:
            self.message.setText(tr(self.pending_text))
        self.setVisible(pending)

    def show_failure(self) -> None:
        self.message.setText(tr("保存失败，请检查磁盘空间和写入权限后重试。"))


class SessionTitle(QLabel):
    """根据工具栏的剩余宽度省略长标题，保留完整的悬停提示和无障碍名称。"""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName("title")
        self.setMinimumWidth(28)

    def set_title(self, text: str) -> None:
        self.setToolTip(text)
        self.setAccessibleName(text)
        self._refresh()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._refresh()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._refresh()

    def _refresh(self) -> None:
        self.setText(self.fontMetrics().elidedText(
            self.toolTip(), Qt.TextElideMode.ElideRight, self.contentsRect().width()
        ))


class ExitDialog(QMessageBox):
    """只显示未发送的草稿数量，默认保留窗口与当前任务。"""

    def __init__(self, parent: QWidget, drafts: int, running: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("退出职行助手"))
        self.setIcon(QMessageBox.Icon.Warning)
        self.setTextFormat(Qt.TextFormat.PlainText)
        if drafts:
            message = tr("还有 {0} 份未发送的草稿，退出后无法恢复。", drafts)
            if running:
                message += tr("\n当前任务也会停止。")
            action = tr("丢弃草稿并退出")
        else:
            message = tr("当前任务仍在运行，退出将停止任务。")
            action = tr("停止并退出")
        self.setText(message)
        self.exit_button = self.addButton(action, QMessageBox.ButtonRole.DestructiveRole)
        back = self.addButton(tr("返回工作台"), QMessageBox.ButtonRole.RejectRole)
        self.setDefaultButton(back)
        self.setEscapeButton(back)


class Composer(QPlainTextEdit):
    submitted = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("prompt")
        self.setTabChangesFocus(True)
        self.setFixedHeight(64)
        self.document().documentLayout().documentSizeChanged.connect(
            lambda size: self.setFixedHeight(
                min(146, max(64, int(size.height()) * self.fontMetrics().height() + 24))
            )
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
        ):
            if not event.isAutoRepeat():
                self.submitted.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class Welcome(QFrame):
    def __init__(
        self, career: bool, fill: Callable[[str], None], resume: Callable[[], None]
    ) -> None:
        super().__init__()
        self.career = career
        self.setObjectName("start")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 18, 32, 18)
        layout.addStretch(2)
        heading = QHBoxLayout()
        heading.addWidget(
            label(tr("CAREER    /    求职工作台") if career else tr("TASK    /    通用工作台"), "eyebrow")
        )
        language = label(tr("右下角可切换至 English"))
        language.setWordWrap(True)
        heading.addSpacing(10)
        heading.addWidget(language, 1)
        layout.addLayout(heading)
        layout.addSpacing(10)
        hero = label(tr("今天，想为哪份工作做准备？") if career else tr("今天，想完成什么任务？"), "hero")
        self.hero = hero
        hero.setWordWrap(True)
        layout.addWidget(hero)
        sub = label(
            tr("从一份简历或一段经历开始。你可以随时查看建议的依据。")
            if career
            else tr("告诉我目标，或从下面选个起点。修改文件前会请你确认。")
        )
        sub.setWordWrap(True)
        layout.addWidget(sub)
        layout.addSpacing(22)
        grid = QGridLayout()
        grid.setSpacing(12)
        items: list[tuple[str, str | None]] = (
            [
                (tr("导入简历"), None),
                (tr("从零整理经历"), tr("我还没有简历。请从一段经历开始，每次问我一个具体的问题。")),
                (
                    tr("分析目标岗位"),
                    tr("请对照我的经历分析目标岗位，先询问岗位描述，再列出有依据的匹配点和缺口。"),
                ),
                (tr("模拟项目面试"), tr("请围绕我的项目进行模拟面试，每次问一个问题，根据我的回答追问。")),
            ]
            if career
            else [
                (tr("了解工作区"), tr("请只读查看工作区，概括目录结构和重要文件。")),
                (tr("制定执行计划"), tr("请帮我把以下目标拆成可检查的步骤，先等我确认计划。")),
                (tr("审阅代码"), tr("请只读检查当前项目，优先指出影响用户的缺陷，给出文件位置和理由。")),
                (tr("整理文档"), tr("请阅读当前文档，提出整理建议，等我确认后再修改文件。")),
            ]
        )
        for i, (title, prompt) in enumerate(items):
            if prompt is None:
                action = resume
            else:
                prompt_text = prompt

                def fill_prompt(checked: bool = False, text: str = prompt_text) -> None:
                    fill(text)

                action = fill_prompt
            caption = title if get_language() == "en" else f"0{i + 1}      {title}    ↗"
            card = button(caption, action, "secondary" if not i else None)
            card.setObjectName("example")
            grid.addWidget(card, i // 2, i % 2)
        layout.addLayout(grid)
        layout.addStretch(3)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        # 在宽窗口的标题留白中绘制两种工作模式的标识，小窗口优先保留文字。
        if self.width() < 690 or self.height() < 300:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() - 150, self.hero.y() - 32)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#D4EFE5"))
        painter.drawEllipse(-20, 2, 114, 91)
        painter.save()
        painter.translate(24, 4)
        painter.rotate(12)
        painter.setBrush(QColor("#79BCA8"))
        painter.drawRoundedRect(0, 0, 64, 76, 8, 8)
        painter.restore()
        painter.setPen(QPen(QColor("#397D70"), 2))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRoundedRect(0, 0, 66, 81, 8, 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#106757"))
        for i, width in enumerate((25, 45, 37, 42)):
            painter.drawRoundedRect(11, 14 + i * 14, width, 5 if i == 0 else 3, 1, 1)
        painter.setBrush(QColor("#106757" if self.career else "#244878"))
        painter.drawEllipse(46, 47, 44, 44)
        painter.setPen(QPen(QColor("#FFFFFF"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if self.career:
            painter.drawLine(58, 69, 65, 76)
            painter.drawLine(65, 76, 79, 61)
        else:
            for x, step in ((63, -7), (73, 7)):
                painter.drawLine(x, 62, x + step, 69)
                painter.drawLine(x + step, 69, x, 76)
        painter.end()
