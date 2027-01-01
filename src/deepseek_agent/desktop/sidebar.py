"""桌面项目和会话导航。树的选中状态与实际加载会话互相独立。"""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QPoint, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..i18n import get_language, tr
from ..agent import Agent
from ..memory import Session, SessionConflictError, SessionListChangedError, SessionWriteConflictError

_ID = Qt.ItemDataRole.UserRole


def _confirm(parent: QWidget, title: str, message: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(message)
    remove = box.addButton(tr("删除"), QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton(tr("取消"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is remove


class Sidebar(QWidget):
    changed = Signal()
    operation_failed = Signal()
    session_deleted = Signal(str)
    session_conflict = Signal(object, str)
    settings_requested = Signal()
    update_requested = Signal()

    def __init__(self, parent: QWidget, agent: Agent) -> None:
        super().__init__(parent)
        self._agent = agent
        self._projects: dict[str, str] = {}
        self._groups: dict[str | None, dict[str, Session]] = {}
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumWidth(204)
        self.setStyleSheet(
            "QWidget#sidebar {background:white; border-right:1px solid #E1EAE6;}"
            "QLabel {background:transparent;}"
            "QTreeWidget {background:white; border:0; outline:0;}"
            "QTreeView::branch:selected {background:white;}"
            "QTreeWidget::item {border-radius:7px; padding:7px 4px;}"
            "QTreeWidget::item:hover {background:#F1F6F4;}"
            "QTreeWidget::item:selected {background:#DCF0E7; color:#106757;}"
            "QLineEdit {padding:8px; background:#F4F7F6; border:1px solid #E3ECE8; border-radius:9px;}"
            "QLineEdit:focus {border:1px solid #106757;}"
            "QPushButton[minor=true] {border:none; padding:6px; background:transparent; color:#44665F;}"
            "QPushButton[minor=true]:hover {background:#EDF6F1;}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 18, 14, 14)
        layout.setSpacing(12)
        brand = QHBoxLayout()
        icon = QLabel()
        logo = QApplication.windowIcon()
        if logo.isNull():
            icon.setText(tr("职"))
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setStyleSheet("background:#106757; color:white; border-radius:9px; font-weight:700;")
        else:
            icon.setPixmap(logo.pixmap(QSize(34, 34)))
        icon.setFixedSize(34, 34)
        brand.addWidget(icon)
        title = QLabel(tr("职行助手"))
        title.setStyleSheet("font-weight:700; font-size:19px;")
        brand.addWidget(title)
        brand.addStretch()
        layout.addLayout(brand)
        self._new = QPushButton(tr("＋   新建对话"))
        self._new.setProperty("primary", True)
        self._new.clicked.connect(self.new_session)
        layout.addWidget(self._new)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("搜索项目或会话"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._render)
        layout.addWidget(self.search)

        heading = QHBoxLayout()
        self._count = QLabel()
        self._count.setStyleSheet("color:#647D76; font-size:12px; font-weight:600;")
        heading.addWidget(self._count)
        heading.addStretch()
        self._add = QPushButton(tr("＋ 新建项目"))
        self._add.setProperty("minor", True)
        self._add.clicked.connect(self._create)
        heading.addWidget(self._add)
        layout.addLayout(heading)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(tr("项目与会话"))
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(15)
        self.tree.setUniformRowHeights(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context)
        # 只处理主动打开，不在筛选、右键选中或重建树时切换会话。
        self.tree.itemClicked.connect(self._open)
        self.tree.itemActivated.connect(self._open)
        layout.addWidget(self.tree, 1)
        footer = QVBoxLayout() if get_language() == "en" else QHBoxLayout()
        self._settings = QPushButton(tr("模式与设置"))
        self._update = QPushButton(tr("检查更新"))
        self._settings.clicked.connect(self.settings_requested.emit)
        self._update.clicked.connect(self.update_requested.emit)
        for button in (self._settings, self._update):
            button.setProperty("minor", True)
            footer.addWidget(button)
        layout.addLayout(footer)
        self.refresh()

    def sizeHint(self) -> QSize:
        return QSize(248, super().sizeHint().height())

    def refresh(self, *, show_error: bool = True) -> bool:
        try:
            projects = {p.id: p.name for p in self._agent.list_projects()}
            sessions = self._agent.list_sessions(include_messages=False)
        except Exception as error:
            if show_error:
                self._failure(error)
            return False
        self._projects = projects
        self._groups = {key: {} for key in [*projects, None]}
        for session in sessions:
            key = session.project_id if session.project_id in projects else None
            self._groups[key][session.id] = session
        self._render()
        return True

    def _render(self) -> None:
        query = self.search.text().strip().casefold()
        count = 0
        with QSignalBlocker(self.tree):
            self.tree.clear()
            for project_id, sessions in self._groups.items():
                name = self._projects[project_id] if project_id else tr("未分类")
                matches = query in name.casefold()
                rows = [s for s in sessions.values() if matches or query in s.title.casefold()]
                if not rows and not matches:
                    continue
                count += len(rows)
                group = QTreeWidgetItem(self.tree, [f"{name}  ·  {len(rows)}"])
                group.setData(0, _ID, project_id)
                font = group.font(0)
                font.setBold(True)
                group.setFont(0, font)
                group.setForeground(0, QColor("#43665D"))
                for session in rows:
                    item = QTreeWidgetItem(group, [session.title])
                    item.setData(0, _ID, session.id)
                    if session.id == self._agent.session_id:
                        self.tree.setCurrentItem(item)
                        item.setFont(0, font)
                        item.setForeground(0, QColor("#106757"))
                group.setExpanded(True)
            if self.tree.currentItem():
                self.tree.scrollToItem(self.tree.currentItem())
        self._count.setText(tr("会话  ·  {0}", count) if count or not query else tr("没有匹配项"))

    def _failure(self, error: Exception) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(tr("会话未删除") if isinstance(error, SessionListChangedError) else tr("项目或会话操作失败"))
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(str(error))
        box.addButton(tr("关闭"), QMessageBox.ButtonRole.AcceptRole)
        box.exec()

    def _change(
        self, operation: Callable[[], object], *,
        reset_filter: bool = False, conflict_title: str | None = None,
        refresh_on_failure: bool = False,
    ) -> None:
        if not self.isEnabled():
            return
        try:
            operation()
        except SessionListChangedError as error:
            # 只更新列表，不能对正在编辑的另一条会话执行重载或另存。
            self.refresh()
            self._failure(error)
            return
        except SessionConflictError as error:
            # 由主窗口提供重载或另存。恢复操作成功也不能继续原来的删除或切换。
            self._render()
            self.session_conflict.emit(error, conflict_title or tr("会话已变化"))
            return
        except Exception as error:
            # 新建或整理会话失败前，当前对话可能已经保存成功。
            self.operation_failed.emit()
            if refresh_on_failure or isinstance(error, SessionWriteConflictError):
                # 只更新列表，不切换会话或重置当前输入框。
                if not self.refresh(show_error=False):
                    error = RuntimeError(tr("{0}\n列表未能刷新，请检查项目数据后再操作。", error))
            else:
                self._render()
            self._failure(error)
            return
        if reset_filter:
            with QSignalBlocker(self.search):
                self.search.clear()
        self.refresh()
        self.changed.emit()

    def _create(self) -> None:
        name, ok = QInputDialog.getText(self, tr("新建项目"), tr("项目名称"))
        if ok and name.strip():
            self._change(partial(self._agent.create_project, name.strip()), reset_filter=True)

    def new_session(self) -> None:
        item = self.tree.currentItem()
        group = (item.parent() or item) if item else None
        self._new_in(group.data(0, _ID) if group else None)

    def _new_in(self, project_id: str | None) -> None:
        self._change(partial(self._agent.start_new_session, project_id), reset_filter=True)

    def _open(self, item: QTreeWidgetItem) -> None:
        if item.parent() is not None:
            self.open_session(item.data(0, _ID))

    def open_session(self, session_id: str, *, reset_filter: bool = False) -> None:
        if session_id != self._agent.session_id:
            self._change(partial(self._agent.load_session, session_id), reset_filter=reset_filter)

    def _rename(self, key: str, name: str, project: bool) -> None:
        kind = tr("项目") if project else tr("会话")
        value, ok = QInputDialog.getText(self, tr("重命名") + kind, kind + tr("名称"), text=name)
        if ok and value.strip() and value.strip() != name:
            rename = self._agent.rename_project if project else self._agent.rename_session
            self._change(partial(rename, key, value.strip()), conflict_title=tr("{0}未重命名", kind))

    def _delete_project(self, key: str) -> None:
        count = len(self._groups[key])
        if _confirm(
            self, tr("删除项目"), tr("删除项目「{0}」？\n其中的 {1} 个会话会移到“未分类”，不会被删除。", self._projects[key], count),
        ):
            self._change(partial(self._agent.delete_project, key), refresh_on_failure=True)

    def _delete_session(
        self, key: str, name: str, project_id: str | None,
        *, menu_target: tuple[Session, str] | None = None,
    ) -> None:
        active_id = self._agent.session_id
        selected = self._groups.get(project_id, {}).get(key)
        if not self.isEnabled():
            return
        if selected is None or (
            menu_target is not None and (menu_target[0] is not selected or menu_target[1] != active_id)
        ):
            self._failure(SessionListChangedError())
            return

        def delete() -> None:
            if self._groups.get(project_id, {}).get(key) is not selected:
                raise SessionListChangedError()
            if key == active_id:
                deleted = self._agent.delete_session(key, replacement_project_id=project_id)
            else:
                deleted = self._agent.delete_session(key, expected_session=selected)
            self.session_deleted.emit(deleted)

        if not _confirm(self, tr("删除会话"), tr("永久删除会话「{0}」及其草稿？\n此操作无法撤销。", name)):
            return
        # 对话框的嵌套事件循环中可能已经切换会话。
        if self._agent.session_id == active_id:
            self._change(delete, conflict_title=tr("会话未删除"))

    def _menu(self, item: QTreeWidgetItem | None) -> QMenu:
        menu = QMenu(self)
        parent = item.parent() if item else None
        group = parent or item
        project_id = group.data(0, _ID) if group else None
        menu.addAction(tr("新建对话"), partial(self._new_in, project_id))
        if not parent or not item:
            menu.addAction(tr("新建项目"), self._create)
            if project_id is not None:
                menu.addSeparator()
                rename = partial(self._rename, project_id, self._projects[project_id], True)
                menu.addAction(tr("重命名项目"), rename)
                menu.addAction(tr("删除项目"), partial(self._delete_project, project_id))
            return menu

        # 捕获菜单打开时的标识，刷新或焦点变动不会改为操作另一条会话。
        key, name = item.data(0, _ID), item.text(0)
        menu.addSeparator()
        menu.addAction(tr("打开会话"), partial(self.open_session, key))
        menu.addAction(tr("重命名会话"), partial(self._rename, key, name, False))
        move = menu.addMenu(tr("移动到项目"))
        for target in self._groups:
            label = self._projects[target] if target else tr("未分类")
            change = partial(self._agent.move_session, key, target)
            callback = partial(self._change, change, conflict_title=tr("会话未移动"))
            action = move.addAction(label.replace("&", "&&"), callback)
            action.setEnabled(target != project_id)
        menu.addSeparator()
        menu_target = self._groups[project_id][key], self._agent.session_id
        delete = partial(self._delete_session, key, name, project_id, menu_target=menu_target)
        menu.addAction(tr("删除会话"), delete)
        return menu

    def _context(self, point: QPoint) -> None:
        if not self.isEnabled():
            return
        menu = self._menu(self.tree.itemAt(point))
        try:
            menu.exec(self.tree.viewport().mapToGlobal(point))
        finally:
            menu.deleteLater()
