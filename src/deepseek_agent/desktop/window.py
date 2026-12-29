"""Qt 主窗口。仅在主线程处理控件，后台任务通过队列回传事件。"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..memory import SessionConflictError, SessionStoreError
from ..presentation.chat_runner import AgentChatRunner
from ..tool_execution import ToolExecutionStatus
from .drafts import DraftQueue
from .quick_actions import QuickActions
from .sidebar import Sidebar
from .transcript import Transcript
from .updates import about, check_updates
from .viewer import ApprovalDialog, ConfirmationRequest, DetailDialog
from .widgets import Composer, ExitDialog, SaveNotice, SessionTitle, Welcome, button, label

if TYPE_CHECKING:
    from ..agent import Agent
    from ..desktop_profile import DesktopProfile
    from ..planning import TaskPlan
    from ..runtime import TurnOutcome
    from .bridge import ApprovalBridge, Pending


class WorkspaceWindow(QMainWindow):
    was_maximized = False
    ready_hint = "Enter 发送    ·    Shift+Enter 换行"
    stopping_hint = "正在停止，请稍候…"

    def __init__(
        self,
        agent: Agent,
        bridge: ApprovalBridge,
        profile: DesktopProfile,
        directory: Path,
        version: str,
        edit: Callable[[WorkspaceWindow], None],
    ) -> None:
        super().__init__()
        self.agent, self.bridge = agent, bridge
        self.profile, self.directory = profile, directory
        self.version, self.edit = version, edit
        self.worker: threading.Thread | None = None
        self.exiting = False
        self.pending_end: tuple[str, TurnOutcome | tuple[str | SessionConflictError, bool]] | None = None
        self.mode = "求职" if agent.career_enabled else "通用"
        self.drafts = DraftQueue()
        self._opening_draft = False
        self._submitted = ""
        self.current_id = agent.session_id
        self.setWindowTitle(f"职行助手    /    {self.mode}工作台")
        area = self.screen().availableGeometry()
        self.resize(min(1190, area.width() - 24), min(790, area.height() - 48))
        self.split = QSplitter()
        self.setCentralWidget(self.split)
        self.sidebar = Sidebar(self, agent)
        self.sidebar.changed.connect(self.reload)
        self.sidebar.operation_failed.connect(self.refresh_save_notice)
        self.sidebar.session_deleted.connect(self._discard_deleted_drafts)
        self.sidebar.session_conflict.connect(self._resolve_conflict)
        self.sidebar.settings_requested.connect(self.configure)
        self.sidebar.update_requested.connect(lambda: check_updates(self, version))
        self.split.addWidget(self.sidebar)
        host = QWidget()
        self.split.addWidget(host)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([252, 938])
        if area.width() < 1024:
            self.sidebar.hide()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(23, 18, 23, 16)
        layout.setSpacing(12)
        self.header(layout)
        self.stack = QStackedWidget()
        self.welcome = Welcome(agent.career_enabled, self.fill, self.resume)
        self.log = Transcript(self)
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.log)
        layout.addWidget(self.stack, 1)
        self.footer(layout)
        self.log.notice.connect(self._show_notice)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.drain)
        self.shortcuts = []
        for key, action in (
            ("Ctrl+N", self.new_session),
            ("Ctrl+F", self.find_text),
            ("Ctrl+Shift+F", self.filter),
            (
                "Ctrl+Down",
                lambda: self.log.verticalScrollBar().setValue(
                    self.log.verticalScrollBar().maximum()
                ),
            ),
            ("F3", self.find_next),
            ("Shift+F3", partial(self.find_next, True)),
            ("Alt+Up", lambda: self.log.go_turn(-1)),
            ("Alt+Down", lambda: self.log.go_turn(1)),
            ("Esc", self.escape),
            ("Ctrl+L", self.prompt.setFocus),
            ("Ctrl+,", self.configure),
            ("F11", self.fullscreen),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
            self.shortcuts.append(shortcut)
        self.reload()
        self.prompt.setFocus()

    def header(self, layout: QVBoxLayout) -> None:
        top = QHBoxLayout()
        top.addWidget(button("侧栏", lambda: self.sidebar.setVisible(not self.sidebar.isVisible())))
        top.addWidget(label(self.mode, "mode"))
        self.title = SessionTitle()
        top.addWidget(self.title, 1)
        self.model = QComboBox()
        self.model.addItems(list(self.agent.available_models))
        self.model.setCurrentText(self.agent.model_name)
        self.model.textActivated.connect(self.change_model)
        top.addWidget(self.model)
        top.addWidget(button("查找", self.find_text))
        self.open_settings = button("模式与设置", self.configure)
        top.addWidget(self.open_settings)
        layout.addLayout(top)
        tools = QHBoxLayout()
        buttons = []
        if self.agent.career_enabled:
            buttons = [
                button("导入简历", self.resume, "secondary"),
                button("简历诊断", lambda: self.fill("请结合我的简历，给出有依据的修改建议。")),
                button("岗位分析", lambda: self.fill("请询问我的目标岗位，再分析匹配依据与差距。")),
                button("项目面试", lambda: self.fill("请模拟一次项目面试，每次问一个问题。")),
                button("求职记忆", self.memory),
                button("求职报告", self.reports),
            ]
        if self.profile.developer.enabled:
            buttons.append(button("运行检查", self.inspect, "secondary"))
        self.quick = QuickActions(buttons)
        tools.addWidget(self.quick, 1)
        self.plan = button("执行计划", self.show_plan)
        tools.addWidget(self.plan)
        self.earlier = button("更早消息", self.load_earlier)
        tools.addWidget(self.earlier)
        layout.addLayout(tools)
        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "查找已载入的消息    Enter 下一处    Shift+F3 上一处    Esc 退出"
        )
        self.search.returnPressed.connect(self.find_next)
        layout.addWidget(self.search)
        self.search.hide()

    def footer(self, layout: QVBoxLayout) -> None:
        self.save_notice = SaveNotice(self._retry_save)
        layout.addWidget(self.save_notice)
        box = QFrame()
        box.setObjectName("composer")
        inner = QVBoxLayout(box)
        inner.setContentsMargins(14, 8, 14, 11)
        self.prompt = Composer()
        self.prompt.setPlaceholderText(
            "写下你的问题，或粘贴简历和岗位描述…"
            if self.agent.career_enabled
            else "描述要解决的问题，也可以粘贴代码…"
        )
        self.prompt.submitted.connect(self.send)
        inner.addWidget(self.prompt)
        row = QHBoxLayout()
        self.status = label(self.ready_hint)
        self.status.setMinimumWidth(40)
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.other_drafts = button("", self.open_next_draft, "secondary")
        self.other_drafts.setToolTip("保留当前输入，按暂存顺序切换到其他草稿，包括中断的问题")
        row.addWidget(self.other_drafts)
        self.clear = button("清空对话", self.clear_chat)
        row.addWidget(self.clear)
        self.submit = button("发送   ↗", self.send, "primary")
        self.submit.setMinimumWidth(98)
        row.addWidget(self.submit)
        inner.addLayout(row)
        layout.addWidget(box)
        info = QHBoxLayout()
        path = label(self.profile.workspace.name or str(self.profile.workspace))
        path.setToolTip(str(self.profile.workspace))
        path.setMinimumWidth(30)
        info.addWidget(path, 1)
        info.addWidget(label("对话和相关材料会发送给 DeepSeek，调用可能产生费用。"))
        more = button("关于", lambda: about(self, self.version, self.directory))
        info.addWidget(more)
        layout.addLayout(info)

    def _exchange_draft(self, target: str, *, oldest: bool) -> None:
        incoming = self.drafts.take(target, oldest=oldest)
        current = self.prompt.toPlainText()
        if self.current_id != target or current != incoming:
            self.drafts.store(self.current_id, current)
        self.current_id = target
        self.prompt.setPlainText(incoming)
        self.prompt.moveCursor(QTextCursor.MoveOperation.End)

    def _discard_deleted_drafts(self, session: str) -> None:
        # 列表可能暂时跳过读取失败的文件，只有明确的删除成功事件才能丢弃草稿。
        self.drafts.discard(session)
        if self.current_id == session:
            self.prompt.clear()

    def _refresh_draft_button(self) -> None:
        count = self.drafts.count()
        self.other_drafts.setText(f"其他草稿 · {count}")
        self.other_drafts.setVisible(count > 0)

    def reload(self, *, reset: bool = True) -> None:
        if self.current_id != self.agent.session_id:
            self._exchange_draft(self.agent.session_id, oldest=self._opening_draft)
            self.status.setText(self.ready_hint)
        self._refresh_draft_button()
        self.refresh_save_notice()
        self.log.show_history(self.agent, reset=reset)
        self.stack.setCurrentWidget(
            self.log if self.log.document().characterCount() > 1 else self.welcome
        )
        self.earlier.setVisible(bool(self.log.start))
        self.update_plan(self.agent.current_plan)

    def refresh_save_notice(self) -> None:
        if self.worker or self.current_id != self.agent.session_id:
            return
        self.title.set_title(self.agent.session_title)
        self.save_notice.set_pending(self.agent.has_unsaved_changes)

    def _retry_save(self) -> None:
        if self.worker or self.exiting or self.save_notice.isHidden():
            return
        if self.current_id != self.agent.session_id:
            return
        try:
            saved = self.agent.save_session()
        except SessionConflictError as error:
            self._resolve_conflict(error)
            return
        except (OSError, SessionStoreError):
            self.save_notice.show_failure()
            return
        # 只更新保存状态、标题和侧栏，保留阅读位置、选区和输入中的草稿。
        self.refresh_save_notice()
        message = "会话已保存。" if saved else "当前会话没有待保存的修改。"
        if not self.sidebar.refresh(show_error=False):
            message += "会话列表暂时无法刷新。"
        self.status.setText(message)

    def new_session(self) -> None:
        if not self.worker:
            self.sidebar.new_session()

    def clear_chat(self) -> None:
        if self.worker:
            return
        if (
            QMessageBox.question(
                self,
                "清空对话",
                "清空当前对话和计划？求职档案仍将保留。",
                defaultButton=QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            try:
                self.agent.clear_conversation()
                self.status.setText(self.ready_hint)
                self.sidebar.refresh()
                self.reload()
            except SessionConflictError as error:
                self._resolve_conflict(error)
            except (OSError, RuntimeError, ValueError):
                self.status.setText("清空失败，请检查会话存储目录。")

    def change_model(self, name: str) -> None:
        try:
            self.agent.select_model(name)
        except (ValueError, RuntimeError):
            self.model.setCurrentText(self.agent.model_name)
            self.status.setText("暂时无法切换模型。")

    def load_earlier(self) -> None:
        self.log.show_history(self.agent, earlier=True)
        self.earlier.setVisible(bool(self.log.start))

    def open_next_draft(self) -> None:
        if self.worker:
            return
        target = self.drafts.next_session()
        if target is None:
            return
        if target == self.current_id:
            self._exchange_draft(target, oldest=True)
            self._refresh_draft_button()
        else:
            # 侧栏仅在成功打开会话后同步触发 reload，失败时不取走草稿。
            self._opening_draft = True
            try:
                self.sidebar.open_session(target, reset_filter=True)
            finally:
                self._opening_draft = False
        if self.current_id == target:
            self.prompt.setFocus()
            self.status.setText("已切换到草稿，可继续编辑。")
        else:
            self.drafts.defer(target)
            self.status.setText("未能打开会话，草稿已保留。")

    def _draft_count(self) -> int:
        return int(bool(self.prompt.toPlainText().strip())) + self.drafts.count()

    def configure(self) -> None:
        if self.worker:
            self._show_progress("请先完成当前任务。")
            return
        drafts = self._draft_count()
        if drafts:
            self.status.setText(f"请先发送或清空 {drafts} 份草稿。")
            return
        self.edit(self)

    def update_plan(self, plan: TaskPlan | None) -> None:
        self.current_plan = plan
        self.plan.setVisible(bool(plan))
        if plan:
            done = sum(step.status.value == "completed" for step in plan.steps)
            self.plan.setText(f"计划 {done}/{len(plan.steps)}")

    def show_plan(self) -> None:
        assert self.current_plan is not None
        states = dict(
            completed="完成",
            pending="待处理",
            in_progress="进行中",
            waiting_user="待确认",
            failed="失败",
            skipped="跳过",
        )
        content = "\n\n".join(
            f"{i}. {states.get(s.status.value, s.status.value)}　{s.step}"
            for i, s in enumerate(self.current_plan.steps, 1)
        )
        dialog = DetailDialog(self, "当前计划", content)
        dialog.exec()
        dialog.deleteLater()

    def find_text(self) -> None:
        self.search.show()
        self.search.setFocus()
        self.search.selectAll()

    def find_next(self, backwards: bool = False) -> None:
        text = self.search.text()
        if not text:
            self.find_text()
            return
        flags = QTextDocument.FindFlag.FindBackward if backwards else QTextDocument.FindFlag(0)
        if not self.log.find(text, flags):
            cursor = self.log.textCursor()
            cursor.movePosition(
                QTextCursor.MoveOperation.End if backwards else QTextCursor.MoveOperation.Start
            )
            self.log.setTextCursor(cursor)
            if not self.log.find(text, flags):
                self._show_notice("已载入的消息中没有找到匹配内容。")

    def filter(self) -> None:
        self.sidebar.show()
        self.sidebar.search.setFocus()

    def fullscreen(self) -> None:
        if self.isFullScreen():
            self.showMaximized() if self.was_maximized else self.showNormal()
        else:
            self.was_maximized = self.isMaximized()
            self.showFullScreen()

    def escape(self) -> None:
        if self.search.isVisible():
            self.search.hide()
        elif self.isFullScreen():
            self.fullscreen()
        self.prompt.setFocus()

    def fill(self, text: str) -> None:
        current = self.prompt.toPlainText()
        if current.strip():
            self.prompt.appendPlainText(text)
        else:
            self.prompt.setPlainText(text)
        self.prompt.moveCursor(QTextCursor.MoveOperation.End)
        self.prompt.setFocus()

    def resume(self) -> None:
        from .career import choose_resume

        path = choose_resume(self, self.profile.workspace)
        if path:
            self.fill(f"请从我的工作区导入简历《{path}》，保存来源，指出最值得修改的三项问题。")
            self.status.setText("请核对消息，点击发送后开始诊断。")

    def memory(self) -> None:
        from .career import CareerMemoryDialog

        self.show_dialog(CareerMemoryDialog(self, self.agent.career_application))

    def reports(self) -> None:
        from .career import CareerReportDialog

        self.show_dialog(
            CareerReportDialog(self, self.agent.career_application, self.profile.workspace)
        )

    def inspect(self) -> None:
        from .inspection import InspectorDialog

        self.show_dialog(InspectorDialog(self, self.agent))

    @staticmethod
    def show_dialog(dialog: QDialog) -> None:
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def lock(self, busy: bool) -> None:
        for widget in (
            self.quick,
            self.save_notice.retry,
            self.sidebar,
            self.open_settings,
            self.model,
            self.earlier,
            self.other_drafts,
            self.clear,
        ):
            widget.setEnabled(not busy)
        self.submit.setText("停止" if busy else "发送   ↗")
        self.submit.setEnabled(True)

    def send(self) -> None:
        if self.worker:
            if self.sender() is self.submit:
                self.stop()
            return
        original = self.prompt.toPlainText()
        text = original.strip()
        if not text:
            return
        self._submitted = original
        self.prompt.clear()
        self.stack.setCurrentWidget(self.log)
        self.log.append_live(text, start_turn=True)
        self.status.setText("正在思考…")
        self.bridge.cancel.clear()
        self.lock(True)
        runner = AgentChatRunner(self.agent, self.bridge.events, self.bridge.cancel)
        self.worker = threading.Thread(target=runner.run, args=(text,), daemon=True)
        try:
            self.worker.start()
        except RuntimeError:
            self.worker = None
            self._submitted = ""
            self.lock(False)
            self.reload(reset=False)
            self.fill(original)
            self.status.setText("任务未启动，原问题已放回输入框。")
            return
        self.timer.start(24)

    def _restore_interrupted(self, original: str, preserved: bool) -> str:
        """只在运行时撤回问题后恢复草稿，绝不重新调用模型或工具。"""
        # 确认停止后仍可能因保存失败或冲突而留在工作台，先按普通停止处理草稿。
        if not original or self.current_id != self.agent.session_id:
            return ""
        outcome = self.agent.last_turn_outcome
        if outcome is None or outcome.succeeded:
            return "，请核对会话记录。"
        if preserved or outcome.history_preserved or outcome.tool_records:
            records = outcome.tool_records
            if any(record.status is ToolExecutionStatus.RESULT_UNKNOWN for record in records):
                return "，有操作可能已生效，请先核对，勿重复执行。"
            if records and all(not record.execution_started for record in records):
                return "，本轮工具均未执行。"
            return "，请核对工具记录。"
        return self._keep_prompt(original)

    def _keep_prompt(self, original: str) -> str:
        current = self.prompt.toPlainText()
        if not current.strip():
            self.fill(original)
        elif current != original:
            self.drafts.store(self.current_id, original)
            return "，原问题在“其他草稿”中。"
        return "，原问题已保留在输入框。"

    def resolve_settings_conflict(self, error: SessionConflictError) -> None:
        """切换设置前保存受阻，留在原工作区处理当前会话。"""
        self.status.setText("设置未更改，仍在原工作区。")
        self._resolve_conflict(
            error, "设置未更改",
            hint="当前模式和工作区已保留。核对会话后，如需切换，请重新打开“模式与设置”。",
        )

    def _resolve_conflict(
        self, error: SessionConflictError, title: str = "会话已变化", *, hint: str = "",
    ) -> None:
        """只在用户选择后重载或另存，不重复原来的操作。"""
        self.refresh_save_notice()
        source_id = self.current_id
        dialog = QMessageBox(self)
        dialog.setWindowTitle(title)
        dialog.setText(str(error))
        if hint:
            dialog.setInformativeText(hint)
        action = dialog.addButton(
            "另存本地副本" if error.pending else "重新载入", QMessageBox.ButtonRole.AcceptRole
        )
        back = dialog.addButton("返回工作台", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(back)
        dialog.setEscapeButton(back)
        dialog.exec()
        accepted = dialog.clickedButton() is action
        dialog.deleteLater()
        if not accepted or self.worker:
            return
        if source_id != self.current_id or source_id != self.agent.session_id:
            return
        try:
            if error.pending:
                # 保留当前输入框中的草稿，原会话的其他草稿仍随原会话。
                self.current_id = self.agent.save_session_copy().id
                notice = "已另存本地副本，请核对会话和已执行的操作。"
            else:
                self.agent.load_session(self.current_id)
                notice = "已重新载入，请核对后再操作。"
        except (OSError, SessionStoreError):
            self.status.setText("操作未完成，已保留当前内容，请检查会话文件。")
            return
        self.reload()
        self.sidebar.refresh()
        self.status.setText(notice)

    @property
    def _stopping(self) -> bool:
        # 停止信号到下一轮才会清除，只有当前任务仍在收尾时需要保留提示。
        return self.worker is not None and self.bridge.cancel.is_set()

    def _show_progress(self, text: str) -> None:
        if not self._stopping:
            self.status.setText(text)

    def _show_notice(self, text: str) -> None:
        """等待停止时仍可查找、复制，操作反馈与停止提示同时可见。"""
        self.status.setText(f"{self.stopping_hint}　{text}" if self._stopping else text)

    def stop(self) -> None:
        self.bridge.cancel.set()
        self.submit.setEnabled(False)
        self.status.setText(self.stopping_hint)

    def approve(self, pending: Pending) -> None:
        try:
            if self.bridge.cancel.is_set():
                return
            dialog = ApprovalDialog(self, ConfirmationRequest(pending.tool, pending.arguments))
            self.show_dialog(dialog)
            if dialog.decision == "stop":
                self.stop()
            pending.allowed = dialog.decision == "allow"
        finally:
            pending.finished.set()

    def drain(self) -> None:
        chunks: list[str] = []
        for _ in range(256):
            try:
                kind, value = self.bridge.events.get_nowait()
            except queue.Empty:
                break
            if chunks and kind != "text":
                self.log.append_live("".join(chunks))
                chunks.clear()
            if kind == "text":
                chunks.append(value)
            elif kind == "plan_updated":
                self.update_plan(value)
            elif kind == "tool_call":
                # 日志记录请求，当前进度由状态栏显示。排队的请求可能已结束或被拒绝。
                self.log.append_live(f"\n工具请求　{value.name}\n")
                self._show_progress(f"正在调用 {value.name}")
            elif kind == "tool_result":
                self._show_progress("工具已返回，正在整理…")
            elif kind == "approval":
                self.approve(value)
            else:
                self.pending_end = kind, value
                break
        if chunks:
            self.log.append_live("".join(chunks))
        if self.pending_end and self.worker is not None and not self.worker.is_alive():
            kind, value = self.pending_end
            self.pending_end = self.worker = None
            self.timer.stop()
            self.lock(False)
            original, self._submitted = self._submitted, ""
            if kind == "error" and isinstance(value, tuple) and isinstance(value[0], SessionConflictError):
                self.exiting = False
                self.prompt.setReadOnly(False)
                if value[0].during_turn:
                    self.status.setText("本轮未完成" + self._restore_interrupted(original, value[1]))
                else:
                    self.status.setText("问题未发送" + self._keep_prompt(original))
                self.reload(reset=False)
                self.sidebar.refresh()
                self._resolve_conflict(value[0])
                return
            note = ""
            if kind in ("error", "cancelled") and isinstance(value, tuple):
                note = self._restore_interrupted(original, value[1])
            self.reload(reset=False)
            self.sidebar.refresh()
            state = {
                "error": "本轮未完成",
                "cancelled": "已停止",
                "budget_exhausted": "已达调用上限",
                "step_limit_reached": "已达步数上限",
                "waiting_user": "等待你的回复",
            }
            self.status.setText(state.get(kind, "已完成") + note)
            if kind == "error":
                assert isinstance(value, tuple)
                message = QMessageBox(self)
                message.setWindowTitle("本轮未完成")
                message.setTextFormat(Qt.TextFormat.PlainText)
                message.setText(str(value[0]))
                self.show_dialog(message)
            if self.exiting:
                self.close()

    def _confirm_exit(self) -> bool:
        drafts = self._draft_count()
        if not drafts and not self.worker:
            return True
        dialog = ExitDialog(self, drafts, self.worker is not None)
        self.show_dialog(dialog)
        if dialog.clickedButton() is not dialog.exit_button:
            return False
        # 模态对话框仍会处理任务结束事件，原确认不包含期间找回的草稿。
        return self._draft_count() <= drafts or self._confirm_exit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.exiting and not self._confirm_exit():
            event.ignore()
            return
        # 确认框打开期间计时器仍会处理任务结束事件，必须重新判断是否还需等待。
        if self.worker:
            if not self.exiting:
                self.exiting = True
                self.prompt.setReadOnly(True)
                self.stop()
            event.ignore()
            return
        try:
            self.agent.save_session()
        except SessionConflictError as error:
            event.ignore()
            self.exiting = False
            self.prompt.setReadOnly(False)
            self._resolve_conflict(error)
        except Exception:
            self.exiting = False
            self.prompt.setReadOnly(False)
            QMessageBox.warning(self, "暂时无法退出", "当前会话无法保存，请检查数据目录。")
            event.ignore()
        else:
            event.accept()
