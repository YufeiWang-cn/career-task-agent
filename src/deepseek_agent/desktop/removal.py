"""Verify removal of the running desktop package before touching this user's preferences."""

import os
import plistlib
import stat
import subprocess
import sys
from enum import Enum, auto
from pathlib import Path
from xml.parsers.expat import ExpatError


_PACKAGE = "career-task-agent"
_LAUNCHER = Path("/opt") / _PACKAGE / "CareerTask"
_BUNDLE_ID = "io.github.yufeiwang-cn.CareerTask"
_PREFERENCES = ("settings.json", "language.txt")
_SYSTEM_ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}


class Removal(Enum):
    FAILED = auto()
    KEPT = auto()
    CLEARED = auto()
    INCOMPLETE = auto()


def installed_target() -> Path | None:
    """Only our installed, frozen program. Never a source checkout, DMG or unpacked DEB."""
    if not getattr(sys, "frozen", False):
        return None
    launcher = Path(sys.executable)
    if sys.platform == "linux" and launcher == _LAUNCHER:
        return launcher
    if sys.platform == "darwin":
        for folder in (Path("/Applications"), Path.home() / "Applications"):
            bundle = folder / "CareerTask.app"
            if launcher == bundle / "Contents/MacOS/CareerTask":
                return bundle
    return None


def package_tools_available() -> bool:
    return all(os.access(path, os.X_OK) for path in (
        "/usr/bin/pkexec", "/usr/bin/dpkg", "/usr/bin/dpkg-query",
    ))


def _remove_mac(target: Path, version: str) -> bool:
    from PySide6.QtCore import QFile

    try:
        info = plistlib.loads((target / "Contents/Info.plist").read_bytes())
    except (plistlib.InvalidFileException, ExpatError):
        return False
    if not isinstance(info, dict) or (
        info.get("CFBundleIdentifier") != _BUNDLE_ID
        or info.get("CFBundleExecutable") != "CareerTask"
        or info.get("CFBundleShortVersionString") != version
    ):
        return False
    # The instance overload returns a boolean. Never fall back to permanent deletion.
    return QFile(str(target)).moveToTrash()


def _package_status() -> str:
    query = subprocess.run(
        ["/usr/bin/dpkg-query", "-W", "-f=${Status}\t${Version}", _PACKAGE],
        capture_output=True, timeout=10, env=_SYSTEM_ENV,
    )
    if query.returncode == 0:
        return query.stdout.decode("utf-8").strip()
    if query.returncode == 1 and query.stderr.strip() == (
        f"dpkg-query: no packages found matching {_PACKAGE}".encode()
    ):
        return "absent"
    raise OSError("Unverified package state")


def _remove_deb(target: Path, version: str) -> bool:
    if target != _LAUNCHER or _package_status() != f"install ok installed\t{version}":
        return False
    # Only the package manager receives system authorization. Never pass a user path,
    # API key, PyInstaller library path or a shell command to the elevated process.
    result = subprocess.run(
        ["/usr/bin/pkexec", "--disable-internal-agent", "/usr/bin/dpkg", "--remove", _PACKAGE],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=_SYSTEM_ENV,
    )
    return result.returncode == 0 and _package_status() in (
        "absent", f"deinstall ok config-files\t{version}",
    )


def _snapshot(directory: Path) -> list[tuple[int, ...] | None]:
    """Detect new or replaced settings while system authorization is pending."""
    snapshot: list[tuple[int, ...] | None] = []
    for path in (directory, *(directory / name for name in _PREFERENCES)):
        try:
            info = path.lstat()
        except FileNotFoundError:
            snapshot.append(None)
        else:
            stamp = () if path == directory else (info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            snapshot.append((info.st_dev, info.st_ino, *stamp))
    return snapshot


def _clear_preferences(directory: Path) -> None:
    """Pin the directory and validate both entries before unlinking either one."""
    if os.name != "posix" or not directory.is_absolute() or directory.name not in (
        "CareerTask", _PACKAGE,
    ):
        raise OSError("Unexpected personal data directory")
    directory_only = getattr(os, "O_DIRECTORY", None)
    no_follow = getattr(os, "O_NOFOLLOW", None)
    if directory_only is None or no_follow is None:
        raise OSError("Missing safe directory access")
    try:
        fd = os.open(directory, os.O_RDONLY | directory_only | no_follow)
    except FileNotFoundError:
        return
    try:
        files = []
        for name in _PREFERENCES:
            try:
                entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(entry.st_mode):
                raise OSError("Unexpected preference file")
            files.append(name)
        for name in files:
            os.unlink(name, dir_fd=fd)
    finally:
        os.close(fd)


def uninstall(directory: Path, version: str, *, clear: bool = False) -> Removal:
    """One explicit request. No durable flag, delayed retry, or cleanup on normal exit."""
    target = installed_target()
    if target is None:
        return Removal.FAILED
    try:
        before = _snapshot(directory) if clear else None
        if target.resolve(strict=True) != target:
            return Removal.FAILED
        remove = _remove_mac if sys.platform == "darwin" else _remove_deb
        if not remove(target, version):
            return Removal.FAILED
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        else:
            return Removal.FAILED
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return Removal.FAILED
    if not clear:
        return Removal.KEPT
    try:
        if before != _snapshot(directory):
            return Removal.INCOMPLETE
        _clear_preferences(directory)
    except OSError:
        return Removal.INCOMPLETE
    return Removal.CLEARED
