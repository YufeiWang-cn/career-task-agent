"""只下载、核对本机正式版安装包。调用方决定何时安装及清理成功的下载。"""

import hashlib
import io
import os
import stat
import tempfile
from collections.abc import Callable
from contextlib import closing, suppress
from dataclasses import dataclass
from http.client import HTTPSConnection
from pathlib import Path
from time import monotonic
from typing import BinaryIO
from urllib.parse import urlsplit

from . import updates
from .i18n import tr
from .updates import InstallerAsset, UpdateError, UpdateInfo


_MAX_REDIRECTS = 3
_ASSET_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}


class UpdateCancelled(UpdateError):
    """用户取消下载。不要继续启动安装程序。"""


def _check_cancelled(cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise UpdateCancelled(tr("本次更新已取消。"))


def _copy_asset(
    asset: InstallerAsset,
    output: BinaryIO,
    cancelled: Callable[[], bool],
    progress: Callable[[int, int], None] | None = None,
) -> None:
    url = asset.url
    deadline = monotonic() + 30 * 60
    for _ in range(_MAX_REDIRECTS + 1):
        _check_cancelled(cancelled)
        # 只允许原始仓库下载路径和精确的 GitHub 附件域名。不转发任何会话或凭据。
        if not url.isascii() or not url.isprintable() or any(c in url for c in (" ", "\\", "#")):
            break
        parts = urlsplit(url)
        if parts.scheme != "https" or (url != asset.url and parts.netloc not in _ASSET_HOSTS):
            break
        if not parts.path.startswith("/") or parts.path.startswith("//"):
            break
        path = parts.path + ("?" + parts.query if parts.query else "")
        with closing(HTTPSConnection(parts.netloc, timeout=10)) as connection:
            connection.request("GET", path, headers={"User-Agent": "CareerTask"})
            with connection.getresponse() as response:
                if response.headers.defects:
                    break
                if response.status in (301, 302, 303, 307, 308):
                    locations = response.headers.get_all("Location", [])
                    if len(locations) != 1:
                        break
                    url = locations[0]
                    continue
                if response.status != 200:
                    raise UpdateError(tr("下载失败，请检查网络和临时目录可用空间后重试。"))
                length = response.getheader("Content-Length")
                if length is not None and length != str(asset.size):
                    raise UpdateError(tr("安装包或校验文件验证失败，请重新下载。"))
                digest = hashlib.sha256()
                count = 0
                while True:
                    _check_cancelled(cancelled)
                    if monotonic() > deadline:
                        raise UpdateError(tr("下载超时，请重试。"))
                    # read1 每次只等一次底层读取，慢连接也能及时响应取消。
                    chunk = response.read1(min(128 * 1024, asset.size - count + 1))
                    if not chunk:
                        break
                    count += len(chunk)
                    if count > asset.size or output.write(chunk) != len(chunk):
                        raise UpdateError(tr("安装包或校验文件验证失败，请重新下载。"))
                    digest.update(chunk)
                    if progress and count < asset.size:
                        progress(count, asset.size)
                if count != asset.size or digest.hexdigest() != asset.digest:
                    raise UpdateError(tr("安装包或校验文件验证失败，请重新下载。"))
                return
    raise UpdateError(tr("下载地址与官方发布不符，已停止下载。"))


def _regular_entry(path: Path) -> bool:
    meta = path.lstat()
    return not (stat.S_ISLNK(meta.st_mode) or
                getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


@dataclass(frozen=True, slots=True)
class VerifiedInstaller:
    """经校验的安装包。交接和清理前再次核对本地文件。"""

    path: Path
    digest: str

    def discard(self) -> None:
        # 只清理内容仍匹配的安装包和空目录，不递归删除。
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


def download_installer(
    info: UpdateInfo,
    *,
    progress: Callable[[int, int], None],
    cancelled: Callable[[], bool],
) -> VerifiedInstaller:
    """重新核对最新发布和两份摘要，成功后将独立临时目录交给调用方。"""
    directory: Path | None = None
    pending: Path | None = None
    try:
        _check_cancelled(cancelled)
        installer, checksum = updates.resolve_download(info)
        _check_cancelled(cancelled)
        progress(0, installer.size)
        data = io.BytesIO()
        _copy_asset(checksum, data, cancelled)
        expected = f"{installer.digest}  {installer.name}".encode("ascii")
        if data.getvalue() not in (expected, expected + b"\n", expected + b"\r\n"):
            raise UpdateError(tr("安装包或校验文件验证失败，请重新下载。"))

        _check_cancelled(cancelled)
        directory = Path(tempfile.mkdtemp(prefix="CareerTask-update-")).absolute()
        partial = directory / "download.part"
        target = directory / installer.name
        with open(partial, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as output:
            pending = partial
            _copy_asset(installer, output, cancelled, progress)
        _check_cancelled(cancelled)
        progress(installer.size, installer.size)
        _check_cancelled(cancelled)
        pending = partial.rename(target)
        result = VerifiedInstaller(target, installer.digest)
        directory = None
        return result
    except UpdateError:
        raise
    except Exception:
        # HTTP 错误可能带有临时下载地址，本地错误可能带有个人目录路径。
        _check_cancelled(cancelled)
        raise UpdateError(tr("下载失败，请检查网络和临时目录可用空间后重试。")) from None
    finally:
        if directory is not None:
            with suppress(OSError):
                if pending is not None:
                    pending.unlink(missing_ok=True)
                directory.rmdir()
