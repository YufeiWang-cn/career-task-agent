"""Qt 版本信息与按需更新检查。后台线程不持有任何界面对象。"""

import sys
from enum import Enum
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

import PySide6
import shiboken6
from PySide6.QtCore import Qt, QTimer, QUrl, qVersion
from PySide6.QtGui import QDesktopServices, QHideEvent
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..i18n import tr
from ..updates import LATEST_RELEASE_PAGE, UpdateError, UpdateInfo, UpdateRateLimited, check_update
from .removal import installed_target
from .uninstall import request_uninstall


class _Fallback(Enum):
    RATE_LIMITED = "rate_limited"


_Result = UpdateInfo | _Fallback | str | None


def _check(version: str, results: Queue[_Result]) -> None:
    try:
        results.put(check_update(version))
    except UpdateRateLimited:
        results.put(_Fallback.RATE_LIMITED)
    except UpdateError as error:
        results.put(str(error))
    except Exception:
        results.put(tr("暂时无法检查更新，请稍后再试。"))


class _UpdateDialog(QDialog):
    def __init__(self, parent: QWidget, version: str) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("职行助手 · 检查更新"))
        self.setMinimumWidth(360)
        self.resize(450, 190)
        self._page: str | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        title = QLabel(tr("职行助手 · 当前版本 {0}", version))
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet("font-size: 17px; font-weight: 600; color: #172E2C")
        layout.addWidget(title)
        self.status = QLabel(tr("正在检查 GitHub 上的最新稳定版本…"))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setWordWrap(True)
        layout.addWidget(self.status, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        close = QPushButton(tr("关闭"))
        close.setDefault(True)
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.visit = QPushButton(tr("打开 GitHub 发布页"))
        self.visit.setAutoDefault(False)
        self.visit.setProperty("primary", True)
        self.visit.hide()
        self.visit.clicked.connect(self._open_release)
        buttons.addWidget(self.visit)
        layout.addLayout(buttons)
        self.results: Queue[_Result] = Queue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(100)
        Thread(target=_check, args=(version, self.results), daemon=True).start()

    def hideEvent(self, event: QHideEvent) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def _poll(self) -> None:
        try:
            result = self.results.get_nowait()
        except Empty:
            return
        self.timer.stop()
        if isinstance(result, UpdateInfo):
            self._page = result.page_url
            self.status.setText(
                tr("发现新版本 {0}。是否打开官方发布页？\n请自行下载安装包，退出应用后再安装。", result.version)
            )
            self.visit.show()
        elif result is _Fallback.RATE_LIMITED:
            self._page = LATEST_RELEASE_PAGE
            self.status.setText(
                tr("GitHub 暂时限制了访问，尚未确定是否有更新。\n你可以稍后再试，或在官方发布页手动核对版本号。")
            )
            self.visit.setText(tr("手动查看最新版"))
            self.visit.show()
        else:
            self.status.setText(result if isinstance(result, str) else tr("当前已是最新稳定版本。"))

    def _open_release(self) -> None:
        # 仅接收已核对的正式版本页或固定的官方地址，不读取错误响应中的链接。
        if self._page is None:
            return
        if QDesktopServices.openUrl(QUrl(self._page)):
            self.accept()
        else:
            self.status.setText(tr("未能打开浏览器。请手动访问\n") + self._page)


def check_updates(parent: QWidget, version: str) -> None:
    """重复点击复用当前窗口，不启动并发检查。"""
    for existing in parent.findChildren(_UpdateDialog):
        if existing.isVisible():
            existing.raise_()
            return
    _UpdateDialog(parent, version).open()


def about(parent: QWidget, version: str, directory: Path, *, busy: bool = False) -> None:
    """本机数据位置、发布说明和第三方许可入口。"""
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(tr("关于职行助手"))
    dialog.resize(540, 430)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    title = QLabel(tr("职行助手   CareerTask Agent  ·  {0}", version))
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setStyleSheet("font-size: 18px; font-weight: 600; color: #106757")
    layout.addWidget(title)
    language = QLabel(tr("简体中文 / English · 在工作台右下角切换语言。下次打开时会沿用你的选择。"))
    language.setWordWrap(True)
    layout.addWidget(language)
    notes = QPlainTextEdit()
    notes.setReadOnly(True)
    installed = sys.platform == "win32" and getattr(sys, "frozen", False)
    uninstall = (
        tr("卸载前请退出职行助手。在 Windows 的“已安装的应用”或“应用和功能”中找到 CareerTask Agent，选择卸载。“清除个人设置”默认不勾选，勾选后将删除本机保存的密钥、模式、工作区路径、开发者设置和语言偏好。会话、求职档案、用量记录、日志和工作区文件会保留。\n\n")
        if installed else ""
    )
    notes.setPlainText(
        tr("本机数据目录\n{0}\n\n当前安装包未签名。请从项目官方发布页获取更新。\n\n{1}Open Source Notices · 开源许可\n本应用动态链接 Qt {2}、PySide6 {3} 和 Shiboken {4}，按 LGPLv3 使用。\n第三方许可、对应源码获取方式及替换说明请参阅安装目录中的 THIRD-PARTY-NOTICES.txt。", directory, uninstall, qVersion(), PySide6.__version__, shiboken6.__version__)
    )
    layout.addWidget(notes)
    actions = QHBoxLayout()
    update = QPushButton(tr("检查更新"))
    update.setAutoDefault(False)
    update.clicked.connect(lambda: check_updates(dialog, version))
    actions.addWidget(update)
    if installed:
        manage = QPushButton(tr("管理安装"))
        manage.setToolTip(tr("打开 Windows 应用管理页，不会自动卸载"))
        manage.setAutoDefault(False)
        hint = QLabel(tr("未能打开系统设置。请在 Windows 设置中选择“应用”管理安装。"))
        hint.setWordWrap(True)
        hint.hide()
        layout.addWidget(hint)

        def open_settings() -> None:
            hint.setVisible(not QDesktopServices.openUrl(QUrl("ms-settings:appsfeatures")))

        manage.clicked.connect(open_settings)
        actions.addWidget(manage)
    elif installed_target() is not None:
        def leave_workspace() -> bool:
            dialog.reject()
            return parent.close()

        remove = QPushButton(tr("卸载选项"))
        remove.setAutoDefault(False)
        remove.setEnabled(not busy)
        if busy:
            remove.setToolTip(tr("请等待当前任务结束后再打开卸载选项。"))
        remove.clicked.connect(lambda: request_uninstall(dialog, directory, version, leave_workspace))
        actions.addWidget(remove)
    actions.addStretch()
    close = QPushButton(tr("关闭"))
    close.setDefault(True)
    close.clicked.connect(dialog.accept)
    actions.addWidget(close)
    layout.addLayout(actions)
    dialog.open()
