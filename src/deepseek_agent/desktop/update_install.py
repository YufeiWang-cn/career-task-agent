"""Download without touching Qt objects, then hand the verified installer to the OS."""

import hashlib
import os
import stat
import sys
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock, Thread

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import updates
from ..i18n import get_language, tr
from ..update_download import UpdateCancelled, download_installer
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


def _regular_entry(path: Path) -> bool:
    meta = path.lstat()
    return not (stat.S_ISLNK(meta.st_mode) or
                getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


@dataclass(frozen=True)
class Installer:
    path: Path
    digest: str

    def discard(self) -> None:
        # Never recursively remove a directory or delete a replacement file.
        with suppress(OSError):
            if self.matches():
                self.path.unlink()
                self.path.parent.rmdir()

    def available(self) -> bool:
        if (not self.path.is_absolute() or not self.path.parent.name.startswith("CareerTask-update-")
                or not _regular_entry(self.path.parent) or not _regular_entry(self.path)):
            return False
        meta = self.path.stat()
        return stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1 and 0 < meta.st_size <= updates.MAX_INSTALLER

    def matches(self) -> bool:
        if not self.available():
            return False
        digest = hashlib.sha256()
        with self.path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest() == self.digest


class Download:
    """Only keep the latest progress. Closing the dialog revokes the handoff."""

    def __init__(self) -> None:
        self.progress = 0
        self.version_changed = False
        self._stop = Event()
        self._lock = Lock()
        self._result: Installer | str | None = None

    def start(self, info: UpdateInfo) -> None:
        Thread(target=self._run, args=(info,), daemon=True).start()

    def _progress(self, count: int, total: int) -> None:
        self.progress = count * 100 // total

    def _run(self, info: UpdateInfo) -> None:
        digests: list[str] = []
        result: Installer | str
        try:
            path = download_installer(
                info, progress=self._progress, cancelled=self._stop.is_set, verified=digests.append,
            )
            if len(digests) != 1:
                raise UpdateError(tr("安装包或校验文件验证失败，请重新下载。"))
            result = Installer(path, digests[0])
        except UpdateCancelled:
            result = tr("本次更新已取消。")
        except UpdateError as error:
            self.version_changed = isinstance(error, UpdateChanged)
            result = str(error)
        except Exception:
            result = tr("下载失败，请检查网络和临时目录可用空间后重试。")
        with self._lock:
            if not self._stop.is_set():
                self._result = result
                return
        if isinstance(result, Installer):
            result.discard()

    def take(self) -> Installer | str | None:
        with self._lock:
            result, self._result = self._result, None
            return result

    def cancel(self) -> None:
        self._stop.set()
        result = self.take()
        if isinstance(result, Installer):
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


def handoff(package: Installer, leave: Callable[[], bool]) -> None:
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
