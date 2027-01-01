"""按需匿名检查官方稳定发布，只返回发布页，不下载或执行安装包。"""

import json
import re
import sys
from contextlib import closing
from dataclasses import dataclass
from http.client import HTTPException, HTTPSConnection
from platform import libc_ver, machine

from .i18n import tr


_REPOSITORY = "YufeiWang-cn/career-task-agent"
_RELEASES = f"https://github.com/{_REPOSITORY}/releases"
LATEST_RELEASE_PAGE = f"{_RELEASES}/latest"
_MAX_RESPONSE_BYTES = 512 * 1024
_ARCHITECTURES = {
    "amd64": "x86_64", "x86_64": "x86_64",
    "aarch64": "arm64", "arm64": "arm64",
}
_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


class UpdateError(RuntimeError):
    """可直接显示的检查失败原因，不携带响应正文或底层异常细节。"""


class UpdateRateLimited(UpdateError):
    """匿名检查受限，允许用户自行浏览固定的官方发布页。"""


@dataclass(frozen=True, slots=True)
class UpdateInfo:
    version: str
    page_url: str


def _version_numbers(version: str) -> tuple[int, int, int]:
    match = _VERSION.fullmatch(version) if len(version) <= 64 else None
    if not match:
        raise UpdateError(tr("无法识别稳定版本号，版本应采用 X.Y.Z 格式。"))
    return int(match[1]), int(match[2]), int(match[3])


def _latest_release() -> dict[str, object]:
    # 直接向固定主机发起一次 HTTPS 请求，不跟随重定向或附带本地凭据。
    try:
        with closing(HTTPSConnection("api.github.com", timeout=5)) as connection:
            connection.request(
                "GET",
                f"/repos/{_REPOSITORY}/releases/latest",
                headers={
                    "User-Agent": "CareerTask",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2026-03-10",
                },
            )
            with connection.getresponse() as response:
                if response.status == 404:
                    raise UpdateError(tr("暂未找到公开的稳定版本，仓库可能尚未发布或需要访问权限。"))
                if response.status in (403, 429):
                    raise UpdateRateLimited(tr("GitHub 暂时限制了访问，无法确定最新版本。"))
                if response.status != 200:
                    raise UpdateError(tr("暂时无法获取官方发布信息，请稍后再试。"))
                body = response.read(_MAX_RESPONSE_BYTES + 1)
    except (OSError, HTTPException, ValueError):
        raise UpdateError(tr("暂时无法连接 GitHub，请检查网络后重试。")) from None

    if len(body) > _MAX_RESPONSE_BYTES:
        raise UpdateError(tr("官方发布信息过大，已停止检查。"))
    try:
        release = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise UpdateError(tr("无法解析官方发布信息，请稍后再试。")) from None
    if not isinstance(release, dict):
        raise UpdateError(tr("官方发布信息格式异常，请稍后再试。"))
    return release


def _installer_names(platform: str) -> tuple[str, ...]:
    if platform not in ("win32", "darwin", "linux"):
        raise UpdateError(tr("当前系统暂无对应安装包。"))
    arch = _ARCHITECTURES.get(machine().lower())
    if arch is None:
        raise UpdateError(tr("当前处理器架构暂无对应安装包。"))
    if platform == "win32":
        if arch == "arm64":
            return ("CareerTask-Setup-{}-arm64.exe",)
        return ("CareerTask-Setup-{}.exe",)
    if platform == "darwin":
        return ("CareerTask-{}-macos-" + arch + ".dmg", "CareerTask-{}.dmg")
    if arch == "arm64":
        name, version = libc_ver()
        glibc = re.match(r"^(\d+)\.(\d+)", version)
        if name == "glibc" and glibc and (int(glibc[1]), int(glibc[2])) < (2, 39):
            return ("CareerTask-{}-linux-jammy-arm64.deb",)
    deb_arch = "amd64" if arch == "x86_64" else "arm64"
    return ("CareerTask-{}-linux-" + deb_arch + ".deb", "CareerTask-{}.AppImage")


def check_update(current_version: str, *, platform: str | None = None) -> UpdateInfo | None:
    """同步检查当前系统的稳定版。已是最新时返回 None，无法确认时抛出 UpdateError。"""
    installers = _installer_names(sys.platform if platform is None else platform)
    current = _version_numbers(current_version.removeprefix("v"))
    release = _latest_release()
    tag = release.get("tag_name")
    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise UpdateError(tr("暂未找到可用的正式发布版本。"))
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise UpdateError(tr("官方发布标签应采用 vX.Y.Z 格式。"))
    version = tag[1:]
    if _version_numbers(version) <= current:
        return None

    page = f"{_RELEASES}/tag/{tag}"
    if release.get("html_url") != page:
        raise UpdateError(tr("发布页地址与官方仓库不一致，已停止检查。"))
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise UpdateError(tr("无法确认新版本的安装包信息。"))
    for installer in installers:
        name = installer.format(version)
        matches = [item for item in assets if isinstance(item, dict) and item.get("name") == name]
        if matches:
            break
    else:
        raise UpdateError(tr("新版本暂未提供当前系统的安装包。"))
    asset = matches[0]
    size = asset.get("size")
    if (
        len(matches) != 1
        or asset.get("state") != "uploaded"
        or type(size) is not int
        or size <= 0
        or asset.get("browser_download_url") != f"{_RELEASES}/download/{tag}/{name}"
    ):
        raise UpdateError(tr("无法核实官方安装包信息，已停止检查。"))
    return UpdateInfo(version=version, page_url=page)
