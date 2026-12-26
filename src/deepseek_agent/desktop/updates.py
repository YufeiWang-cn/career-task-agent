"""Qt 版本信息与按需更新检查。后台线程不持有任何界面对象。"""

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

from ..updates import UpdateError, UpdateInfo, check_update


def _check(version: str, results: Queue[UpdateInfo | str | None]) -> None:
    try:
        results.put(check_update(version))
    except UpdateError as error:
        results.put(str(error))
    except Exception:
        results.put("暂时无法检查更新，请稍后再试。")


class _UpdateDialog(QDialog):
    def __init__(self, parent: QWidget, version: str) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("职行助手 · 检查更新")
        self.setMinimumWidth(360)
        self.resize(450, 190)
        self._release: UpdateInfo | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        title = QLabel(f"职行助手 · 当前版本 {version}")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setStyleSheet("font-size: 17px; font-weight: 600; color: #172E2C")
        layout.addWidget(title)
        self.status = QLabel("正在检查 GitHub 上的最新稳定版本…")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setWordWrap(True)
        layout.addWidget(self.status, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        close = QPushButton("关闭")
        close.setDefault(True)
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.visit = QPushButton("打开 GitHub 发布页")
        self.visit.setAutoDefault(False)
        self.visit.setProperty("primary", True)
        self.visit.hide()
        self.visit.clicked.connect(self._open_release)
        buttons.addWidget(self.visit)
        layout.addLayout(buttons)
        self.results: Queue[UpdateInfo | str | None] = Queue()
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
            self._release = result
            self.status.setText(
                f"发现新版本 {result.version}。是否打开官方发布页？\n"
                "请自行下载安装包，退出应用后再安装。"
            )
            self.visit.show()
        else:
            self.status.setText(result or "当前已是最新稳定版本。")

    def _open_release(self) -> None:
        # 仅在用户主动点击时打开经 check_update 核对过的官方发布页。
        if self._release is None:
            return
        if QDesktopServices.openUrl(QUrl(self._release.page_url)):
            self.accept()
        else:
            self.status.setText("未能打开浏览器。请手动访问\n" + self._release.page_url)


def check_updates(parent: QWidget, version: str) -> None:
    """重复点击复用当前窗口，不启动并发检查。"""
    for existing in parent.findChildren(_UpdateDialog):
        if existing.isVisible():
            existing.raise_()
            return
    _UpdateDialog(parent, version).open()


def about(parent: QWidget, version: str, directory: Path) -> None:
    """本机数据位置、发布说明和第三方许可入口。"""
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle("关于职行助手")
    dialog.resize(510, 365)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(12)
    title = QLabel(f"职行助手   CareerTask Agent  ·  {version}")
    title.setTextFormat(Qt.TextFormat.PlainText)
    title.setStyleSheet("font-size: 18px; font-weight: 600; color: #106757")
    layout.addWidget(title)
    notes = QPlainTextEdit()
    notes.setReadOnly(True)
    notes.setPlainText(
        f"本机数据目录\n{directory}\n\n"
        "当前安装包未签名。请从项目官方发布页获取更新。\n\n"
        "Open Source Notices · 开源许可\n"
        f"本应用动态链接 Qt {qVersion()}、PySide6 {PySide6.__version__} 和 "
        f"Shiboken {shiboken6.__version__}，按 LGPLv3 使用。\n"
        "第三方许可、对应源码获取方式及替换说明请参阅安装目录中的 "
        "THIRD-PARTY-NOTICES.txt。"
    )
    layout.addWidget(notes)
    close = QPushButton("关闭")
    close.setDefault(True)
    close.clicked.connect(dialog.accept)
    layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
    dialog.open()
