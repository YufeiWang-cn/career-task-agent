"""工作台快捷操作按可用宽度排列，放不下的入口移入原生菜单。"""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QAction, QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QMenu, QPushButton, QSizePolicy, QWidget

from ..i18n import tr


class WorkspaceActions(QWidget):
    """窄窗口给账户入口单独一行，保留快捷操作、计划和翻页的可用宽度。"""

    def __init__(
        self, quick: "QuickActions", plan: QPushButton, earlier: QPushButton,
        usage: QPushButton, account: QPushButton,
    ) -> None:
        super().__init__()
        self.quick = quick
        self.extra = (plan, earlier)
        self.tools = QHBoxLayout()
        self.tools.addWidget(quick, 1)
        self.tools.addWidget(plan)
        self.tools.addWidget(earlier)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.addLayout(self.tools)
        self.links = QHBoxLayout()
        self.links.addWidget(usage)
        self.links.addWidget(account)
        self.row.addLayout(self.links)
        self.row.setAlignment(self.links, Qt.AlignmentFlag.AlignRight)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def event(self, event: QEvent) -> bool:
        result = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:
            self._fit()
        return result

    def _fit(self) -> None:
        space = self.width() - self.links.sizeHint().width() - self.row.spacing()
        required = self.quick.preferred_width() + sum(
            button.sizeHint().width() + self.tools.spacing()
            for button in self.extra if not button.isHidden()
        )
        direction = QBoxLayout.Direction
        self.row.setDirection(direction.TopToBottom if space < required else direction.LeftToRight)


class QuickActions(QWidget):
    def __init__(self, buttons: list[QPushButton]) -> None:
        super().__init__()
        self.buttons = buttons
        self._shown = len(buttons)
        self.more = QPushButton(tr("更多"))
        self.more.setObjectName("moreActions")
        self.more.setAccessibleName(tr("更多快捷操作"))
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu = QMenu(self.more)
        self.more.setMenu(self.menu)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(6)
        for item in buttons:
            self.row.addWidget(item)
            action = QAction(item.text(), self.menu)
            # 复用原按钮的回调和禁用状态，避免菜单绕过运行期间的锁定。
            action.triggered.connect(item.click)
            action.setVisible(False)
            self.menu.addAction(action)
        self.more.hide()
        self.row.addWidget(self.more)
        self.row.addStretch()

    def preferred_width(self) -> int:
        return sum(item.sizeHint().width() for item in self.buttons) + (
            self.row.spacing() * max(len(self.buttons) - 1, 0)
        )

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        hint.setWidth(self.more.sizeHint().width() if self.buttons else 0)
        return hint

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def event(self, event: QEvent) -> bool:
        handled = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest:
            # 字体或系统缩放变化时，容器可能没有改变宽度。
            self._fit()
        return handled

    def _fit(self) -> None:
        gap = self.row.spacing()
        widths = [item.sizeHint().width() for item in self.buttons]
        count = len(widths)
        if self.preferred_width() > self.width():
            space = self.width() - self.more.sizeHint().width()
            count = 0
            for width in widths:
                space -= width + gap
                if space < 0:
                    break
                count += 1

        if count == self._shown:
            return
        previous, self._shown = self._shown, count
        overflow = count < len(widths)
        returning = not overflow and self.more.hasFocus()
        self.menu.close()
        self.more.setVisible(overflow)
        for index, (item, action) in enumerate(zip(self.buttons, self.menu.actions())):
            if index >= count and item.hasFocus():
                self.more.setFocus()
            item.setVisible(index < count)
            action.setVisible(index >= count)
        if returning:
            self.buttons[previous].setFocus()
        self.row.activate()
