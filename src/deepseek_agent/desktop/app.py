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

from ..i18n import load_language, tr, using_language
from ..desktop_profile import DesktopProfile, ProfileError, data_directory, read_profile, save_profile
from ..desktop_secrets import SecretError, protect_key, unprotect_key
from ..developer_config import DeveloperConfig
from ..memory import SessionConflictError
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
        return tr("源码版")


def build_window(
    profile: DesktopProfile, directory: Path, edit: Callable[["WorkspaceWindow"], None],
) -> "WorkspaceWindow":
    from ..agent import Agent
    from .account import DesktopUsage
    from .bridge import ApprovalBridge
    from .window import WorkspaceWindow

    settings = profile.settings(directory)
    bridge = ApprovalBridge()
    logger = build_file_logger(directory / "logs" / "agent.log", settings.log_level)
    usage = DesktopUsage(directory)
    agent = Agent(settings, confirmer=bridge, logger=logger, on_usage=usage.record)
    return WorkspaceWindow(agent, bridge, profile, directory, app_version(), edit, usage=usage)


def self_check() -> None:
    """离屏检查实际控件、业务模式、密钥保护和打包资源，不使用个人档案。"""
    from pypdf import PdfReader

    from .career import CareerMemoryDialog, CareerReportDialog
    from .inspection import InspectorDialog
    from .sdk_check import check_chat
    from .uninstall import UninstallDialog
    from .usage import UsageDialog
    from .viewer import DetailDialog

    if QApplication.platformName() != "offscreen" or not callable(PdfReader):
        raise RuntimeError(tr("缺少离屏检查依赖"))
    if sys.platform == "win32" and unprotect_key(protect_key("offline")) != "offline":
        raise RuntimeError(tr("密钥保护不可用"))
    with tempfile.TemporaryDirectory() as temp, ExitStack() as cleanup:
        check_chat(Path(temp) / "sdk")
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
                raise RuntimeError(tr("配置读取失败"))
            main = build_window(profile, directory, lambda _: None)
            dialogs = [SettingsDialog(main, profile, app_version(), lambda: None),
                       UsageDialog(main, main.balance, main.usage),
                       DetailDialog(main, tr("离线"), "1 + 1", language="python")]
            if sys.platform in ("darwin", "linux"):
                uninstall = UninstallDialog(main)
                if uninstall.choice.isChecked() or uninstall.confirm.isDefault():
                    raise RuntimeError("Unsafe uninstall default")
                dialogs.append(uninstall)
            if mode == "career":
                application = main.agent.career_application
                dialogs.extend([CareerReportDialog(main, application, workspace),
                                CareerMemoryDialog(main, application)])
            else:
                dialogs.append(InspectorDialog(main, main.agent))
            for widget in [main, *dialogs]:
                widget.ensurePolished()
                if widget.grab().isNull():
                    raise RuntimeError(tr("控件绘制失败"))
            main.agent.save_session()
            main.deleteLater()
        if "deepseek_agent.web.server" in sys.modules or "deepseek_agent.cli" in sys.modules:
            raise RuntimeError(tr("桌面入口意外加载其他前端"))


class Application:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.window: WorkspaceWindow | None = None

    def start(self) -> bool:
        try:
            profile = read_profile(self.directory)
        except SecretError as error:
            QMessageBox.warning(None, tr("请重新配置密钥"), str(error))
            profile = read_profile(self.directory, load_key=False)
        if profile.key:
            try:
                profile.settings(self.directory)
            except (ProfileError, OSError):
                QMessageBox.warning(None, tr("请更新设置"), tr("密钥或工作区已不可用，请重新选择。"))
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
        window.balance.refresh()
        if old is not None:
            old.hide()
            old.deleteLater()
        if window.agent.recovery_issues:
            warning = QMessageBox(window)
            warning.setWindowTitle(tr("请先核对上次任务"))
            warning.setText("\n".join(issue.message for issue in window.agent.recovery_issues[:5]))
            warning.exec()
            warning.deleteLater()

    def edit(self, parent: "WorkspaceWindow") -> None:
        self.configure(parent.profile, parent)

    def configure(self, profile: DesktopProfile, parent: "WorkspaceWindow | None") -> bool:
        version_text = app_version()

        def leave() -> bool:
            if dialog.profile != profile or dialog.has_unsaved_settings():
                answer = QMessageBox.question(
                    dialog, tr("设置未保存"), tr("本次设置尚未保存。放弃更改并继续更新？"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return False
            return parent is None or parent.prepare_update()

        def update() -> None:
            check_updates(
                dialog, version_text, leave=leave, busy=parent.is_busy if parent else None,
            )

        dialog = SettingsDialog(parent, profile, version_text, update)
        dialog.directory = self.directory
        conflict: SessionConflictError | None = None
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                updated = dialog.profile
                if parent is not None and updated == profile:
                    return True
                replacement = None
                try:
                    updated.settings(self.directory)
                    if parent is not None:
                        try:
                            parent.agent.save_session()
                        except SessionConflictError as error:
                            # 结束本次设置流程。处理冲突后也不能自动切换工作区。
                            conflict = error
                            break
                        parent.refresh_save_notice()
                    replacement = build_window(updated, self.directory, self.edit)
                    save_profile(self.directory, updated)
                except (ProfileError, SecretError) as error:
                    message = str(error)
                except Exception:
                    message = tr("无法保存会话或打开新工作区，请检查个人目录和工作区的访问权限。")
                else:
                    self.show(replacement)
                    return True
                if replacement is not None:
                    replacement.deleteLater()
                QMessageBox.warning(parent, tr("设置未保存"), message)
        finally:
            dialog.deleteLater()
        if conflict is not None and parent is not None:
            parent.resolve_settings_conflict(conflict)
        return False


def main() -> int:
    check = sys.argv[1:] == ["--self-check"]
    if check:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if not check:
        load_language()
    app = QApplication([sys.argv[0]])
    app.setApplicationName(tr("职行助手"))
    apply_theme(app)
    icon = Path(__file__).resolve().parents[1] / "icon.ico"
    if not icon.exists():
        icon = Path(__file__).resolve().parents[3] / "packaging/windows/CareerTask.ico"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    if check:
        try:
            for language in ("zh", "en"):
                with using_language(language):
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
        QMessageBox.critical(None, tr("无法启动职行助手"), str(error))
        return 1
    except Exception:
        QMessageBox.critical(None, tr("无法启动职行助手"), tr("请检查个人数据目录的访问权限或重新安装。"))
        return 1
    return 0
