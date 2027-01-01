"""职行助手的 Qt 设置窗口。只收集设置，配置验证与持久化由桌面入口负责。"""

import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPaintEvent, QPolygonF, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLayout, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from ..i18n import get_language, set_language, tr
from ..desktop_profile import DesktopProfile
from ..developer_config import DeveloperConfig, LIMITS, MAX_INSTRUCTIONS
from .removal import installed_target
from .uninstall import request_uninstall


_KEY_URL = "https://platform.deepseek.com/api_keys"
_STYLE = """
QDialog, QWidget#page, QScrollArea { background: #F4F7F6; border: 0; }
QWidget { color: #172E2C; font-size: 14px; }
QFrame[card=true] { background: white; border: 1px solid #DCE7E3; border-radius: 14px; }
QLabel, QCheckBox { background: transparent; border: 0; }
QLabel[role=title] { font-size: 21px; font-weight: 700; }
QLabel[role=heading], QCheckBox { font-weight: 600; }
QLabel[role=hint] { color: #536B66; font-size: 13px; }
QLabel[role=notice] { background: #E5F2ED; color: #2A594F; padding: 11px 15px;
                       border-radius: 10px; font-size: 13px; }
QLabel[role=error] { color: #A03429; font-size: 13px; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QRadioButton {
    background: #FBFCFC; border: 1px solid #CDDCD7; border-radius: 8px; padding: 8px 10px;
    selection-background-color: #106757; selection-color: white;
}
QRadioButton { padding: 11px; spacing: 8px; }
QRadioButton:checked { background: #E6F5EE; color: #0B5D4C; border-color: #68AB99; }
QPushButton { background: white; border: 1px solid #D2E0DB; border-radius: 8px;
              padding: 8px 13px; font-weight: 500; }
QPushButton:hover { background: #EBF5F1; }
QPushButton[link=true] { color: #106757; border: 0; font-size: 13px; padding: 4px; }
QPushButton[primary=true] { color: white; background: #106757; border-color: #106757; font-weight: 600; }
QPushButton[primary=true]:hover { background: #0B5044; }
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus,
QPushButton:focus, QRadioButton:focus { border: 1px solid #188871; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #89A69B; border-radius: 5px;
                       background: white; }
QCheckBox::indicator:checked { background: #106757; border: 1px solid #106757; }
QCheckBox::indicator:focus { border-color: #106757; }
"""


class _Mark(QWidget):
    """使用 Qt 逻辑坐标绘制与 Web 工作台一致的图标。"""

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#106757"))
            painter.drawPolygon(QPolygonF([
                QPointF(20, 1), QPointF(37, 10), QPointF(37, 30),
                QPointF(20, 39), QPointF(3, 30), QPointF(3, 10),
            ]))
            painter.setBrush(QColor("white"))
            painter.drawPolygon(QPolygonF([
                QPointF(20, 7), QPointF(24, 16), QPointF(33, 20), QPointF(24, 24),
                QPointF(20, 33), QPointF(16, 24), QPointF(7, 20), QPointF(16, 16),
            ]))


def _label(text: str, role: str = "hint") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("role", role)
    label.setWordWrap(role in {"hint", "error", "notice"})
    return label


def _button(text: str, action: Callable[[], None]) -> QPushButton:
    button = QPushButton(text)
    button.setAutoDefault(False)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(action)
    return button


def _card(body: QVBoxLayout) -> QVBoxLayout:
    panel = QFrame()
    panel.setProperty("card", True)
    box = QVBoxLayout(panel)
    box.setContentsMargins(18, 14, 18, 14)
    box.setSpacing(9)
    body.addWidget(panel)
    return box


class SettingsDialog(QDialog):
    """首次启动与设置共用。取消时 profile 保持为调用方传入的不可变对象。"""

    def __init__(
        self, parent: QWidget | None, profile: DesktopProfile, version: str,
        on_check: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.profile = profile
        self.directory: Path | None = None
        self._version = version
        self._check = on_check
        self.setStyleSheet(_STYLE)
        self.setMinimumSize(380, 320)
        available = self.screen().availableGeometry()
        height = 770 if profile.developer.enabled else 605
        self.resize(min(625, available.width() - 40), min(height, available.height() - 60))
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._build_form()

    def _build_form(self) -> None:
        profile = self.profile
        parent = self.parentWidget()
        self.setWindowTitle(tr("职行助手 · ") + (tr("启动设置") if parent is None else tr("设置")))
        self._form = QWidget()
        self._outer.addWidget(self._form)
        layout = QVBoxLayout(self._form)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        header = QHBoxLayout()
        mark = _Mark()
        mark.setFixedSize(40, 40)
        header.addWidget(mark)
        header.addWidget(_label(tr("职行助手"), "title"))
        self.subtitle = _label("CareerTask Agent")
        header.addWidget(self.subtitle)
        header.addStretch()
        self._version_label = _label(tr("版本 {0}", self._version))
        header.addWidget(self._version_label)
        if parent is None:
            self.language_button = _button(tr("English / 中文"), self.switch_language)
            self.language_button.setToolTip(tr("切换到英文并记住选择，保留对话原文。"))
            self.language_button.setProperty("link", True)
            header.addWidget(self.language_button)
        layout.addLayout(header)

        self.form_scroll = QScrollArea()
        self.form_scroll.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        body = QVBoxLayout(page)
        body.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        body.setContentsMargins(0, 0, 4, 0)
        body.setSpacing(12)
        self._basic(_card(body))
        self._developer(_card(body), profile.developer)
        storage = tr("密钥由当前 Windows 用户保护。") if sys.platform == "win32" else tr("密钥只在本次运行中使用。")
        body.addWidget(_label(
            storage + tr("配置和会话保存在本机。\n对话和相关材料会发送给 DeepSeek，调用可能产生费用。"),
            "notice",
        ))
        body.addStretch()
        self.form_scroll.setWidget(page)
        layout.addWidget(self.form_scroll, 1)

        self.feedback = _label("", "error")
        self.feedback.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.feedback.hide()
        layout.addWidget(self.feedback)
        actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._actions = actions
        self.check = _button(tr("检查更新"), self._check)
        if parent is None and installed_target() is not None:
            maintenance = QHBoxLayout()
            maintenance.addWidget(self.check)
            maintenance.addWidget(_button(tr("卸载选项"), self._uninstall))
            actions.addLayout(maintenance)
        else:
            actions.addWidget(self.check)
        actions.addStretch()
        actions.addWidget(_button(tr("取消"), self.reject))
        self.save = _button(tr("启动工作台") if parent is None else tr("保存并切换"), self.accept)
        self.save.setProperty("primary", True)
        self.save.setDefault(True)
        actions.addWidget(self.save)
        layout.addLayout(actions)
        (self.folder if profile.key else self.key).setFocus()

        self._adapt(self.width())

    def _uninstall(self) -> None:
        if self.directory is not None:
            request_uninstall(self, self.directory, self._version, self.close)

    def has_unsaved_settings(self) -> bool:
        try:
            developer = self._options()
        except ValueError:
            return True
        return (
            bool(self.key.text()) or self.folder.text() != str(self.profile.workspace)
            or self.general.isChecked() != (self.profile.mode == "general")
            or developer != self.profile.developer
        )

    def switch_language(self) -> None:
        try:
            set_language("zh" if get_language() == "en" else "en", self.directory)
        except OSError:
            self._error(tr("无法保存语言设置，请检查个人目录的写入权限。"), self.language_button)
            return
        key, folder = self.key.text(), self.folder.text()
        general, enabled = self.general.isChecked(), self.enabled.isChecked()
        instructions, tools = self.instructions.toPlainText(), self.tools.currentIndex()
        values = {name: field.value() for name, field in self.limits.items()}
        self.key.clear()
        self._form.hide()
        self._outer.removeWidget(self._form)
        self._form.deleteLater()
        self._build_form()
        self.key.setText(key)
        self.folder.setText(folder)
        (self.general if general else self.career).setChecked(True)
        self.enabled.setChecked(enabled)
        self.instructions.setPlainText(instructions)
        self.tools.setCurrentIndex(tools)
        for name, value in values.items():
            self.limits[name].setValue(value)

    def _basic(self, box: QVBoxLayout) -> None:
        row = QHBoxLayout()
        key_title = _label("DeepSeek API Key", "heading")
        key_title.setWordWrap(True)
        row.addWidget(key_title, 1)
        row.addStretch()
        self.get_key = _button(tr("获取密钥 ↗"), self._obtain_key)
        self.get_key.setProperty("link", True)
        row.addWidget(self.get_key)
        box.addLayout(row)
        self.key = QLineEdit()
        self.key.setAccessibleName("DeepSeek API Key")
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(tr("已配置，留空沿用原密钥") if self.profile.key else tr("首次使用请填写密钥"))
        box.addWidget(self.key)
        box.addSpacing(5)
        box.addWidget(_label(tr("工作区文件夹"), "heading"))
        row = QHBoxLayout()
        self.folder = QLineEdit(str(self.profile.workspace))
        self.folder.setAccessibleName(tr("工作区文件夹"))
        row.addWidget(self.folder, 1)
        self.browse = _button(tr("选择文件夹…"), self._browse)
        row.addWidget(self.browse)
        box.addLayout(row)
        box.addWidget(_label(tr("每个工作区使用独立的会话和求职档案。")))
        box.addSpacing(5)
        box.addWidget(_label(tr("工作模式"), "heading"))
        self.modes = QHBoxLayout()
        self.career = QRadioButton(tr("求职助手\n简历诊断与岗位匹配"))
        self.general = QRadioButton(tr("通用助手\n问答、代码与文件"))
        for button in (self.career, self.general):
            self.modes.addWidget(button, 1)
        box.addLayout(self.modes)
        (self.general if self.profile.mode == "general" else self.career).setChecked(True)

    def _developer(self, box: QVBoxLayout, options: DeveloperConfig) -> None:
        self.enabled = QCheckBox(tr("开发者模式"))
        self.enabled.setChecked(options.enabled)
        box.addWidget(self.enabled)
        box.addWidget(_label(tr("自定义工具加载方式、执行上限和指令。开启后仍需确认敏感操作。")))
        self.advanced = QWidget()
        grid = QGridLayout(self.advanced)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setColumnStretch(0, 1)
        self.tools = QComboBox()
        self.tools.setAccessibleName(tr("工具加载方式"))
        self.tools.addItem(tr("全部加载"), "all")
        self.tools.addItem(tr("按需检索"), "search")
        self.tools.setCurrentIndex(self.tools.findData(options.tool_mode))
        grid.addWidget(_label(tr("工具加载方式"), "heading"), 0, 0)
        grid.addWidget(self.tools, 0, 1)
        grid.addWidget(_label(tr("按需检索可节省上下文。提高调用上限可能增加费用。")), 1, 0, 1, 2)
        self.limits: dict[str, QSpinBox] = {}
        for row, (key, title, low, high) in enumerate(LIMITS, start=2):
            field = QSpinBox()
            field.setAccessibleName(tr(title))
            field.setRange(low, high)
            field.setValue(getattr(options, key))
            field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.limits[key] = field
            grid.addWidget(_label(f"{tr(title)} · {low}–{high}"), row, 0)
            grid.addWidget(field, row, 1)
        self.instructions = QPlainTextEdit()
        self.instructions.setAccessibleName(tr("自定义指令"))
        self.instructions.setPlaceholderText(tr("指令会发送给模型，请勿填写密钥等敏感信息。"))
        self.instructions.setPlainText(options.instructions)
        self.instructions.setTabChangesFocus(True)
        self.instructions.setFixedHeight(110)
        self.counter = _label("")
        grid.addWidget(_label(tr("自定义指令（可选）"), "heading"), 5, 0)
        grid.addWidget(self.counter, 5, 1, Qt.AlignmentFlag.AlignRight)
        grid.addWidget(self.instructions, 6, 0, 1, 2)
        self.instructions.textChanged.connect(self._count)
        self._count()
        box.addWidget(self.advanced)
        self.advanced.setVisible(options.enabled)
        self.enabled.toggled.connect(self.advanced.setVisible)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._adapt(event.size().width())

    def _adapt(self, width: int) -> None:
        compact = width < (700 if get_language() == "en" else 510)
        self._version_label.setVisible(width >= 600 or self.parentWidget() is not None)
        self._actions.setDirection(
            QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        )
        self.subtitle.setVisible(not compact and get_language() == "zh")
        self.modes.setDirection(
            QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        )

    def _count(self) -> None:
        self.counter.setText(f"{len(self.instructions.toPlainText())} / {MAX_INSTRUCTIONS}")

    def _options(self) -> DeveloperConfig:
        if not self.enabled.isChecked():
            return DeveloperConfig()
        return DeveloperConfig(
            enabled=True, tool_mode=self.tools.currentData(),
            max_agent_steps=self.limits["max_agent_steps"].value(),
            max_model_calls_per_turn=self.limits["max_model_calls_per_turn"].value(),
            max_output_tokens=self.limits["max_output_tokens"].value(),
            instructions=self.instructions.toPlainText(),
        )

    def _obtain_key(self) -> None:
        if not QDesktopServices.openUrl(QUrl(_KEY_URL)):
            self._error(tr("请在浏览器打开 {0}", _KEY_URL), self.key)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("选择工作区文件夹"), self.folder.text())
        if path:
            self.folder.setText(str(Path(path)))

    def _error(self, text: str, field: QWidget) -> None:
        self.feedback.setText(text)
        self.feedback.show()
        field.setFocus()
        self.form_scroll.ensureWidgetVisible(field)

    def accept(self) -> None:
        key = self.key.text().strip() or self.profile.key
        folder = self.folder.text().strip()
        if not key:
            self._error(tr("请填写 DeepSeek API Key。"), self.key)
            return
        if not folder:
            self._error(tr("请填写或选择工作区文件夹。"), self.folder)
            return
        try:
            developer = self._options()
        except ValueError as error:
            self._error(str(error), self.instructions)
            return
        mode = "general" if self.general.isChecked() else "career"
        self.profile = DesktopProfile(Path(folder), mode, key, developer)
        self.key.clear()
        super().accept()

    def reject(self) -> None:
        self.key.clear()
        super().reject()
