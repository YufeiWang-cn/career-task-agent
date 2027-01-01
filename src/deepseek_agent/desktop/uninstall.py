"""One-shot uninstall flow for the installed macOS and Linux clients."""

import sys
from collections.abc import Callable
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ..i18n import tr
from .removal import Removal, package_tools_available, uninstall


class UninstallDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("卸载选项"))
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        action = (
            tr("退出后将把当前的 CareerTask.app 移至废纸篓。")
            if sys.platform == "darwin" else
            tr("退出后将请求系统授权，移除 career-task-agent 软件包。")
        )
        self.choice = QCheckBox(tr("清除个人设置"))
        self.choice.setChecked(False)
        for text in (
            action + tr("请先关闭其他正在运行的职行助手窗口。"),
            tr("默认保留设置。勾选后，仅在系统卸载成功时清除本用户的模式、工作区路径、开发者设置和语言偏好。Web 工作台也会重置语言。"),
            tr("会话、求职档案、用量记录、日志和工作区文件都会保留。"),
        ):
            label = QLabel(text)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.insertWidget(1, self.choice)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton(tr("取消"))
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.confirm = QPushButton(tr("退出并卸载"))
        self.confirm.setAutoDefault(False)
        if sys.platform == "linux" and not package_tools_available():
            warning = QLabel(tr("缺少系统授权或卸载组件。请用软件管理器移除应用，个人设置会保留。"))
            warning.setWordWrap(True)
            layout.addWidget(warning)
            self.choice.setEnabled(False)
            self.confirm.setEnabled(False)
        self.confirm.clicked.connect(self.accept)
        actions.addWidget(self.confirm)
        layout.addLayout(actions)
        self.ensurePolished()
        self.setMinimumHeight(max(260, layout.totalHeightForWidth(self.minimumWidth())))
        self.resize(self.minimumSize())
        cancel.setFocus()


def _run(directory: Path, version: str, clear: bool, results: SimpleQueue[Removal]) -> None:
    try:
        results.put(uninstall(directory, version, clear=clear))
    except Exception:
        results.put(Removal.FAILED)


class _RemovalProgress(QDialog):
    """Keep the UI responsive while the system owns the authorization prompt."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(tr("卸载职行助手"))
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.resize(410, 155)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        self.status = QLabel(tr("正在等待系统完成卸载…"))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.done_button = QPushButton(tr("关闭"))
        self.done_button.clicked.connect(self.accept)
        self.done_button.hide()
        layout.addWidget(self.done_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.results: SimpleQueue[Removal] = SimpleQueue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)

    def run(self, directory: Path, version: str, clear: bool) -> None:
        self.timer.start(100)
        Thread(target=_run, args=(directory, version, clear, self.results), daemon=True).start()
        self.exec()

    def _poll(self) -> None:
        try:
            result = self.results.get_nowait()
        except Empty:
            return
        self.timer.stop()
        self.status.setText({
            Removal.KEPT: tr("卸载成功。已保留个人设置。"),
            Removal.CLEARED: tr("卸载成功。已清除个人设置，工作区文件和会话已保留。"),
            Removal.INCOMPLETE: tr("卸载成功，但未能清除全部设置。请只核对个人数据目录中的 settings.json 和 language.txt。"),
            Removal.FAILED: tr("未能确认卸载成功，已保留个人设置。请检查应用是否还在原位置，或使用系统卸载方式。"),
        }[result])
        self.done_button.show()
        layout = self.layout()
        if layout is not None:
            self.setMinimumHeight(layout.totalHeightForWidth(self.width()))
        self.done_button.setFocus()

    def reject(self) -> None:
        if not self.timer.isActive():
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.timer.isActive():
            event.ignore()
        else:
            super().closeEvent(event)


def request_uninstall(
    parent: QWidget, directory: Path, version: str, leave: Callable[[], bool],
) -> None:
    dialog = UninstallDialog(parent)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    clear = dialog.choice.isChecked()
    dialog.deleteLater()
    if not accepted:
        return
    # Keep Qt alive across the normal draft/save checks and the system transaction.
    previous = QApplication.quitOnLastWindowClosed()
    QApplication.setQuitOnLastWindowClosed(False)
    try:
        if not leave():
            return
        _RemovalProgress().run(directory, version, clear)
    finally:
        QApplication.setQuitOnLastWindowClosed(previous)
    QApplication.quit()
