"""独立版的用户数据和配置，与源码模式的 .env 及当前目录隔离。"""

import hashlib
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .i18n import tr
from .config import API_KEY_PLACEHOLDERS, DEFAULT_PROMPT_PATH, Settings
from .desktop_secrets import protect_key, unprotect_key
from .developer_config import DeveloperConfig


class ProfileError(RuntimeError):
    """可向用户显示，不含密钥。"""


def data_directory() -> Path:
    home = Path.home()
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        base = local if local.is_absolute() else home / "AppData" / "Local"
        return base / "CareerTask"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "CareerTask"
    xdg = Path(os.environ.get("XDG_DATA_HOME", ""))
    return (xdg if xdg.is_absolute() else home / ".local" / "share") / "career-task-agent"


@dataclass(frozen=True)
class DesktopProfile:
    workspace: Path
    mode: str = "career"
    key: str = field(default="", repr=False)
    developer: DeveloperConfig = DeveloperConfig()

    def settings(self, directory: Path) -> Settings:
        if not self.key or self.key.lower() in API_KEY_PLACEHOLDERS or not self.key.isascii() or (
            not self.key.isprintable() or any(ch.isspace() for ch in self.key)
        ):
            raise ProfileError(tr("请填写有效的 DeepSeek API Key，不能包含空格或换行。"))
        if self.mode not in {"career", "general"}:
            raise ProfileError(tr("请选择求职或通用模式。"))
        if not self.workspace.is_absolute() or not self.workspace.is_dir():
            raise ProfileError(tr("工作区不可用，请选择一个已有的文件夹。"))
        workspace = self.workspace.resolve(strict=True)
        private = directory.resolve()
        if private.is_relative_to(workspace) or workspace.is_relative_to(private):
            raise ProfileError(tr("工作区与个人档案目录不能互相包含，请选择单独的项目文件夹。"))
        if getattr(sys, "frozen", False):
            program = Path(sys.executable).resolve().parent
            if program.is_relative_to(workspace) or workspace.is_relative_to(program):
                raise ProfileError(tr("工作区不能与程序安装目录重叠。"))
        workspace_id = hashlib.sha256(os.fsencode(os.path.normcase(str(workspace)))).hexdigest()
        settings = Settings(
            api_key=self.key,
            base_url="https://api.deepseek.com",
            model="deepseek-v4-pro",
            system_prompt=DEFAULT_PROMPT_PATH.read_text(encoding="utf-8").strip(),
            workspace_root=workspace,
            agent_mode=self.mode,
            storage_root=private / "workspaces" / workspace_id,
        )
        return self.developer.apply(settings)


def read_profile(directory: Path, *, load_key: bool = True) -> DesktopProfile:
    """首次运行才准备默认工作区。损坏的配置不自动覆盖。"""
    file = directory / "settings.json"
    try:
        raw = file.read_bytes()
    except FileNotFoundError:
        workspace = Path.home() / "CareerTaskWorkspace"
        workspace.mkdir(mode=0o700, exist_ok=True)
        return DesktopProfile(workspace)
    try:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or type(data.get("schema")) is not int or data["schema"] != 1:
            raise ValueError
        developer = DeveloperConfig.from_json(data.get("developer", {}))
        workspace_path, mode = data["workspace"], data["mode"]
        if not isinstance(workspace_path, str) or mode not in ("general", "career"):
            raise ValueError
        encoded = data.get("protected_key", "")
        if not isinstance(encoded, str):
            raise ValueError
    except (ValueError, KeyError, RecursionError):
        raise ProfileError(tr("设置文件损坏或版本不兼容。请先备份 settings.json，再移出该文件。")) from None
    key = unprotect_key(encoded) if load_key and encoded and sys.platform == "win32" else ""
    return DesktopProfile(Path(workspace_path), mode, key, developer)


def save_profile(directory: Path, profile: DesktopProfile) -> None:
    settings = profile.settings(directory)
    content = dict(schema=1, mode=profile.mode, workspace=str(settings.workspace_root))
    if profile.developer.enabled:
        content["developer"] = asdict(profile.developer)
    if sys.platform == "win32":
        content["protected_key"] = protect_key(profile.key)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = directory / "settings.json"
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as out:
            temporary = Path(out.name)
            json.dump(content, out, ensure_ascii=False, indent=2)
            out.flush()
            os.fsync(out.fileno())
        temporary.replace(file)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
