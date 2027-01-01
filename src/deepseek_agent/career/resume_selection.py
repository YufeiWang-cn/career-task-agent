"""准备简历的工作区相对路径。仅复制用户选定并确认的单个文件。"""

import ctypes
import os
import re
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path, PureWindowsPath

from ..i18n import tr
from ..workspace import WorkspaceAccessError, WorkspaceGuard
from ..workspace.guard import DEFAULT_BLOCKED_NAMES, DEFAULT_BLOCKED_PREFIXES

_LIMIT = 5_000_000
_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
_SENSITIVE = re.compile(
    r"(?:^|[ ._-])(?:passwords?|credentials?|secrets?|tokens?|api[_-]?key|private[_-]?key|"
    r"id_rsa|id_ed25519)(?:$|[ ._-])|密码|密钥",
    re.IGNORECASE,
)
_UNSAFE_ATTRIBUTES = (
    stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_REPARSE_POINT
)


class ResumeSelectionError(Exception):
    pass


def _check_drive(path: Path) -> None:
    # 先拦截 UNC、设备命名空间和映射网络盘，避免 resolve/stat 触发网络访问。
    if not path.is_absolute() or str(path).replace("\\", "/").startswith("//"):
        raise ResumeSelectionError(tr("请选择本机磁盘上的文件，不支持网络或设备路径。"))
    if os.name == "nt":
        drive_type = ctypes.WinDLL("kernel32.dll", winmode=0x0800).GetDriveTypeW
        drive_type.argtypes = [ctypes.c_wchar_p]
        drive_type.restype = ctypes.c_uint
        if drive_type(path.anchor) not in {2, 3, 5, 6}:
            raise ResumeSelectionError(tr("请选择本机磁盘上的文件，不支持映射网络盘。"))


def _inspect(path: Path) -> os.stat_result:
    _check_drive(path)
    if path.suffix.lower() not in _EXTENSIONS:
        raise ResumeSelectionError(tr("请选择 PDF、DOCX、TXT 或 Markdown（.md）简历。"))
    current = Path(path.anchor)
    for part in path.parts[1:]:
        if (
            part.startswith(".")
            or part.rstrip(" .") != part
            or ":" in part
            or not part.isprintable()
            or PureWindowsPath(part).is_reserved()
            or part.casefold() in DEFAULT_BLOCKED_NAMES
            or _SENSITIVE.search(part)
        ):
            raise ResumeSelectionError(tr("请选择普通简历文件，不能使用隐藏、敏感或设备路径。"))
        current /= part
        if any(current.match(str(prefix)) for prefix in DEFAULT_BLOCKED_PREFIXES):
            raise ResumeSelectionError(tr("请勿选择应用的档案或日志目录中的文件。"))
        info = current.lstat()
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & _UNSAFE_ATTRIBUTES
        ):
            raise ResumeSelectionError(tr("请选择本机可见文件，不能使用隐藏文件、链接或特殊目录。"))
    if not stat.S_ISREG(info.st_mode):
        raise ResumeSelectionError(tr("请选择一个普通简历文件。"))
    if info.st_size > _LIMIT:
        raise ResumeSelectionError(tr("简历不能超过 5 MB，请先精简文件。"))
    return info


def _copy(path: Path, selected: os.stat_result, guard: WorkspaceGuard) -> str:
    # 确认期间文件可能被移动或替换。读取前重新校验路径，并核对已打开的文件。
    _inspect(path)
    with path.open("rb") as source:
        opened = os.fstat(source.fileno())
        if not os.path.samestat(selected, opened) or selected.st_mtime_ns != opened.st_mtime_ns:
            raise ResumeSelectionError(tr("所选文件已变化，请重新选择。"))
        data = source.read(_LIMIT + 1)
        if len(data) > _LIMIT or len(data) != selected.st_size:
            raise ResumeSelectionError(tr("文件大小已变化，请重新选择不超过 5 MB 的简历。"))

    # 排他创建随机文件名，既不覆盖已有文件，也不将原始文件名带入提示词。
    destination = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=guard.root, prefix=tr("简历-"), suffix=path.suffix.lower(), delete=False
        ) as target:
            destination = Path(target.name)
            if not guard.is_accessible(destination):
                raise ResumeSelectionError(tr("工作区不可用，请检查工作区设置。"))
            target.write(data)
        return guard.relative_path(destination)
    except Exception:
        if destination is not None:
            destination.unlink(missing_ok=True)
        raise


def select_resume(
    workspace: Path, choose: Callable[[Path], str], confirm: Callable[[str], bool]
) -> str | None:
    """按界面回调选择和确认。验证完成之前不读取内容或创建副本。"""
    try:
        _check_drive(workspace)
        guard = WorkspaceGuard(workspace, _LIMIT)
        chosen = choose(guard.root)
        if not chosen:
            return None
        if not isinstance(chosen, str):
            raise ResumeSelectionError(tr("请一次选择一份简历。"))
        path = Path(chosen)
        selected = _inspect(path)
        if path.is_relative_to(guard.root):
            relative = guard.relative_path(path)
            if not guard.is_accessible(path) or relative != relative.strip() or len(relative) > 500:
                raise ResumeSelectionError(tr("无法使用此工作区路径，请选择路径较短的普通简历文件。"))
            return relative

        if not confirm(
            tr("所选文件不在工作区内。是否将「{0}」复制到以下文件夹？\n\n{1}\n\n副本将使用新名称并保留在本机，原文件不变。这一步只填写输入框，点击发送后才会交给模型处理。", path.name, guard.root),
        ):
            return None
        return _copy(path, selected, guard)
    except (OSError, ValueError, WorkspaceAccessError) as error:
        raise ResumeSelectionError(
            tr("无法读取简历或创建副本。请确认文件仍存在、工作区可写且磁盘空间充足。")
        ) from error
