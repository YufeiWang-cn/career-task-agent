"""安装版与源码默认入口。Qt 事件循环始终在主线程运行。"""

import os
import sys
import tempfile
from collections.abc import Callable
from contextlib import ExitStack
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from ..desktop_profile import DesktopProfile, ProfileError, data_directory, read_profile, save_profile
from ..desktop_secrets import SecretError, protect_key, unprotect_key
from ..developer_config import DeveloperConfig
from ..observability import build_file_logger
from .settings import SettingsDialog
from .theme import apply_theme
from .updates import check_updates

if TYPE_CHECKING:
    from .window import WorkspaceWindow


def app_version() -> str:
    if getattr(sys, "frozen", False):
        # 覆盖安装后可能有多个版本的 dist-info，固定位置的资源随程序一起更新。
        resource = Path(__file__).resolve().parents[1] / "desktop-version.txt"
        return resource.read_text(encoding="ascii").strip()
    try:
        return version("deepseek-agent")
    except PackageNotFoundError:
        return "源码版"


def build_window(
    profile: DesktopProfile, directory: Path, edit: Callable[["WorkspaceWindow"], None],
) -> "WorkspaceWindow":
    from ..agent import Agent
    from .bridge import ApprovalBridge
    from .window import WorkspaceWindow

    settings = profile.settings(directory)
    bridge = ApprovalBridge()
    logger = build_file_logger(directory / "logs" / "agent.log", settings.log_level)
    agent = Agent(settings, confirmer=bridge, logger=logger)
    return WorkspaceWindow(agent, bridge, profile, directory, app_version(), edit)


def self_check() -> None:
    """离屏检查实际控件、业务模式、密钥保护和打包资源，不使用个人档案。"""
    from pypdf import PdfReader
    from ..models.deepseek import OpenAI

    from .career import CareerMemoryDialog, CareerReportDialog
    from .inspection import InspectorDialog
    from .viewer import DetailDialog

    if QApplication.platformName() != "offscreen" or not callable(PdfReader):
        raise RuntimeError("缺少离屏检查依赖")
    if sys.platform == "win32" and unprotect_key(protect_key("offline")) != "offline":
        raise RuntimeError("密钥保护不可用")
    # 自检额外检查延迟加载的 SDK，构造本地客户端后即关闭，不发起请求。
    with OpenAI(api_key="offline", base_url="https://example.invalid", timeout=1.0, max_retries=0):
        pass
    with tempfile.TemporaryDirectory() as temp, ExitStack() as cleanup:
        directory = Path(temp) / "profile"
        logger = build_file_logger(directory / "logs" / "agent.log")
        for handler in list(logger.handlers):
            cleanup.callback(handler.close)
            cleanup.callback(logger.removeHandler, handler)
        workspace = Path(temp) / "workspace"
        workspace.mkdir()
        for mode in ("career", "general"):
            options = DeveloperConfig(enabled=True, tool_mode="search") if mode == "general" else DeveloperConfig()
            profile = DesktopProfile(workspace, mode, "offline", options)
            save_profile(directory, profile)
            loaded = read_profile(directory)
            if loaded.mode != mode or loaded.developer != options:
                raise RuntimeError("配置读取失败")
            main = build_window(profile, directory, lambda _: None)
            dialogs = [SettingsDialog(main, profile, app_version(), lambda: None),
                       DetailDialog(main, "离线", "1 + 1", language="python")]
            if mode == "career":
                application = main.agent.career_application
                dialogs.extend([CareerReportDialog(main, application, workspace),
                                CareerMemoryDialog(main, application)])
            else:
                dialogs.append(InspectorDialog(main, main.agent))
            for widget in [main, *dialogs]:
                widget.ensurePolished()
                if widget.grab().isNull():
                    raise RuntimeError("控件绘制失败")
            main.agent.save_session()
            main.deleteLater()
        if "tkinter" in sys.modules or "deepseek_agent.web.server" in sys.modules:
            raise RuntimeError("桌面入口意外加载其他前端")


class Application:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.window: WorkspaceWindow | None = None

    def start(self) -> bool:
        try:
            profile = read_profile(self.directory)
        except SecretError as error:
            QMessageBox.warning(None, "请重新配置密钥", str(error))
            profile = read_profile(self.directory, load_key=False)
        if profile.key:
            try:
                profile.settings(self.directory)
            except (ProfileError, OSError):
                QMessageBox.warning(None, "请更新设置", "密钥或工作区已不可用，请重新选择。")
            else:
                self.show(build_window(profile, self.directory, self.edit))
                return True
        return self.configure(profile, None)

    def show(self, window: "WorkspaceWindow") -> None:
        old = self.window
        self.window = window
        if old is not None:
            window.restoreGeometry(old.saveGeometry())
        window.show()
        if old is not None:
            old.hide()
            old.deleteLater()
        if window.agent.recovery_issues:
            warning = QMessageBox(window)
            warning.setWindowTitle("请先核对上次任务")
            warning.setText("\n".join(issue.message for issue in window.agent.recovery_issues[:5]))
            warning.exec()
            warning.deleteLater()

    def edit(self, parent: "WorkspaceWindow") -> None:
        self.configure(parent.profile, parent)

    def configure(self, profile: DesktopProfile, parent: "WorkspaceWindow | None") -> bool:
        version_text = app_version()
        dialog = SettingsDialog(parent, profile, version_text, lambda: check_updates(dialog, version_text))
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                updated = dialog.profile
                if parent is not None and updated == profile:
                    return True
                replacement = None
                try:
                    updated.settings(self.directory)
                    if parent is not None:
                        parent.agent.save_session()
                    replacement = build_window(updated, self.directory, self.edit)
                    save_profile(self.directory, updated)
                except (ProfileError, SecretError) as error:
                    message = str(error)
                except Exception:
                    message = "无法保存会话或打开新工作区，请检查个人目录和工作区的访问权限。"
                else:
                    self.show(replacement)
                    return True
                if replacement is not None:
                    replacement.deleteLater()
                QMessageBox.warning(parent, "设置未保存", message)
            return False
        finally:
            dialog.deleteLater()


def main() -> int:
    check = sys.argv[1:] == ["--self-check"]
    if check:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([sys.argv[0]])
    app.setApplicationName("职行助手")
    apply_theme(app)
    icon = Path(__file__).resolve().parents[1] / "icon.ico"
    if not icon.exists():
        icon = Path(__file__).resolve().parents[3] / "packaging/windows/CareerTask.ico"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    if check:
        try:
            self_check()
        except Exception:
            if not getattr(sys, "frozen", False):
                raise
            return 1
        return 0
    controller = Application(data_directory())
    try:
        if controller.start():
            return app.exec()
    except (SecretError, ProfileError) as error:
        QMessageBox.critical(None, "无法启动职行助手", str(error))
        return 1
    except Exception:
        QMessageBox.critical(None, "无法启动职行助手", "请检查个人数据目录的访问权限或重新安装。")
        return 1
    return 0
