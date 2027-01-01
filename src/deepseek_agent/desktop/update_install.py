"""Download without touching Qt objects, then hand the verified installer to the OS."""

import os
import sys
from collections.abc import Callable
from pathlib import Path
from threading import Event, Lock, Thread

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox

from ..i18n import get_language, tr
from ..update_download import VerifiedInstaller, download_installer
from ..updates import UpdateChanged, UpdateError, UpdateInfo
from .removal import installed_target


def _windows_registration() -> tuple[str, str]:
    import winreg

    key = (r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
           r"\{A04B7830-F937-4C57-B0ED-96F2C3B761DD}_is1")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as record:
        return (
            winreg.QueryValueEx(record, "InstallLocation")[0],
            winreg.QueryValueEx(record, "DisplayVersion")[0],
        )


def supports_install(version: str) -> bool:
    if sys.platform != "win32":
        return installed_target() is not None
    if not getattr(sys, "frozen", False):
        return False
    try:
        folder, registered = _windows_registration()
        return (registered == version and Path(folder).is_absolute()
                and Path(folder) / "CareerTask.exe" == Path(sys.executable))
    except (OSError, TypeError, ValueError):
        return False


class Download:
    """只保留最新下载进度。窗口关闭后，迟到的结果不能启动安装。"""

    def __init__(self) -> None:
        self.progress = 0
        self.version_changed = False
        self._stop = Event()
        self._lock = Lock()
        self._result: VerifiedInstaller | str | None = None

    def start(self, info: UpdateInfo) -> None:
        Thread(target=self._run, args=(info,), daemon=True).start()

    def _progress(self, count: int, total: int) -> None:
        self.progress = count * 100 // total

    def _run(self, info: UpdateInfo) -> None:
        result: VerifiedInstaller | str
        try:
            result = download_installer(info, progress=self._progress, cancelled=self._stop.is_set)
        except UpdateError as error:
            self.version_changed = isinstance(error, UpdateChanged)
            result = str(error)
        except Exception:
            result = tr("下载失败，请检查网络和临时目录可用空间后重试。")
        with self._lock:
            if not self._stop.is_set():
                self._result = result
                return
        if isinstance(result, VerifiedInstaller):
            result.discard()

    def take(self) -> VerifiedInstaller | str | None:
        with self._lock:
            result, self._result = self._result, None
            return result

    def cancel(self) -> None:
        self._stop.set()
        result = self.take()
        if isinstance(result, VerifiedInstaller):
            result.discard()


def launch_installer(path: Path) -> bool:
    if sys.platform == "win32":
        # Preserve the Internet origin for Windows' normal security checks.
        with open(str(path) + ":Zone.Identifier", "w", encoding="ascii") as zone:
            zone.write("[ZoneTransfer]\nZoneId=3\n")
        language = "en" if get_language() == "en" else "zhcn"
        arguments = f"/SILENT /NORESTART /NOCLOSEAPPLICATIONS /CAREERTASKUPDATE=1 /LANG={language}"
        os.startfile(str(path), "open", arguments, str(path.parent))
        return True
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def handoff(package: VerifiedInstaller, leave: Callable[[], bool]) -> None:
    """Keep the workspace open until the OS accepts the verified package."""
    try:
        if not package.available():
            raise OSError
        if not leave():
            package.discard()
            return
        # Recheck on disk after the user has reviewed any unsaved drafts.
        if not package.matches():
            raise OSError
    except OSError:
        QMessageBox.warning(None, tr("更新失败"), tr("安装包或校验文件验证失败，请重新下载。"))
        return
    try:
        if not launch_installer(package.path):
            raise OSError
    except OSError:
        package.discard()
        QMessageBox.warning(None, tr("更新失败"), tr("无法启动安装程序。请从官方发布页手动更新。"))
        return
    # Exit the startup dialog's nested loop too, without a second close request.
    QApplication.exit(0)
