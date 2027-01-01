"""Qt 求职窗口。只向本地应用服务发出业务命令，不调用模型。"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QSplitter, QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..i18n import tr
from ..career.application import CareerApplication
from ..career.commands import DecideReview, ExportReview, ForgetFact, GetReview, RecallMemory
from ..career.domain import CareerDataError, ExportUnconfirmedError, Json
from ..career.presentation import CATEGORIES, STATUS, evidence_text, review_status
from ..career.rendering import render_review
from ..career.resume_selection import ResumeSelectionError, select_resume
from ..workspace import WorkspaceAccessError


def _confirm(parent: QWidget, title: str, prompt: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(prompt)
    accept = box.addButton(tr("确认"), QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton(tr("取消"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    return box.clickedButton() is accept


def _error(parent: QWidget, title: str, message: str) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(message)
    box.addButton(tr("知道了"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def choose_resume(parent: QWidget, workspace: Path) -> str | None:
    """只准备工作区相对路径，由主窗口交给用户核对并发送。"""
    def choose(root: Path) -> str:
        return QFileDialog.getOpenFileName(
            parent, tr("选择简历"), str(root), tr("简历文件 (*.pdf *.docx *.txt *.md)"),
        )[0]

    try:
        return select_resume(workspace, choose, lambda text: _confirm(parent, tr("复制简历到工作区？"), text))
    except ResumeSelectionError as exc:
        _error(parent, tr("无法准备简历"), str(exc))
        return None


class _Reader(QTextEdit):
    """可选择、滚动的本地预览，禁止加载材料中的外部图片或文件。"""

    def __init__(self, label: str) -> None:
        super().__init__()
        self.setAccessibleName(label)
        self.setReadOnly(True)
        self.setAcceptDrops(False)
        self.document().setDocumentMargin(16)
        self.setStyleSheet(
            "QTextEdit {background:white; border:1px solid #DDE7E3; border-radius:10px;}"
        )

    def loadResource(self, type: int, name: QUrl | str) -> None:
        return None

    def markdown(self, text: str) -> None:
        flags = QTextDocument.MarkdownFeature
        self.document().setMarkdown(text, flags.MarkdownDialectGitHub | flags.MarkdownNoHTML)
        self.verticalScrollBar().setValue(0)


def _button(text: str, handler: Callable[[], object]) -> QPushButton:
    button = QPushButton(text)
    button.setAutoDefault(False)
    button.clicked.connect(handler)
    return button


class _ArchiveDialog(QDialog):
    def __init__(
        self, parent: QWidget, application: CareerApplication, title: str, headers: list[str]
    ) -> None:
        super().__init__(parent)
        self._app = application
        self._facts: dict[str, Json] = {}
        self.setWindowTitle(title)
        self.resize(1020, 670)
        self.setMinimumSize(640, 390)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        top = QHBoxLayout()
        self._title = QLabel(title)
        self._title.setStyleSheet("font-size:21px; font-weight:700;")
        top.addWidget(self._title)
        top.addStretch()
        top.addWidget(_button(tr("刷新"), self.refresh))
        self._screen = _button(tr("全屏  F11"), self._toggle_screen)
        top.addWidget(self._screen)
        layout.addLayout(top)
        shortcut = QShortcut(QKeySequence("F11"), self)
        shortcut.activated.connect(self._toggle_screen)
        self._maximized = False

        columns = QSplitter(Qt.Orientation.Horizontal)
        columns.setChildrenCollapsible(False)
        self._list = QTreeWidget()
        self._list.setAccessibleName(title + tr("列表"))
        self._list.setHeaderLabels(headers)
        self._list.setRootIsDecorated(False)
        self._list.setMinimumWidth(185)
        self._list.setStyleSheet(
            "QTreeWidget {background:white; border:1px solid #DDE7E3; border-radius:10px;}"
            "QHeaderView::section {background:#EAF2EE; border:none; padding:9px; color:#31584F;}"
            "QTreeWidget::item {padding:10px 6px; border-bottom:1px solid #EDF3F0;}"
            "QTreeWidget::item:selected {background:#DCEFE7; color:#106757;}"
        )
        self._list.header().setStretchLastSection(False)
        self._list.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._list.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._list.currentItemChanged.connect(self._select)
        columns.addWidget(self._list)
        panel = QWidget()
        self._detail = QVBoxLayout(panel)
        self._detail.setContentsMargins(10, 0, 0, 0)
        self._heading = QLabel()
        self._heading.setStyleSheet("font-weight:600; color:#106757;")
        self._detail.addWidget(self._heading)
        columns.addWidget(panel)
        columns.setSizes([305, 660])
        columns.setStretchFactor(1, 1)
        layout.addWidget(columns, 1)

        self._actions = QHBoxLayout()
        self._notice = QLabel()
        self._notice.setTextFormat(Qt.TextFormat.PlainText)
        self._notice.setWordWrap(True)
        self._actions.addWidget(self._notice, 1)
        self._actions.addWidget(_button(tr("关闭"), self.close))
        layout.addLayout(self._actions)

    def _toggle_screen(self) -> None:
        if self.isFullScreen():
            self.showMaximized() if self._maximized else self.showNormal()
            self._screen.setText(tr("全屏  F11"))
        else:
            self._maximized = self.isMaximized()
            self.showFullScreen()
            self._screen.setText(tr("退出全屏  Esc"))

    def reject(self) -> None:
        if self.isFullScreen():
            self._toggle_screen()
        else:
            super().reject()

    def _selected(self) -> str:
        item = self._list.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else ""

    def refresh(self) -> None:
        selected = self._selected()
        self._facts = {}
        with QSignalBlocker(self._list):
            self._list.clear()
            try:
                snapshot = self._app.execute(RecallMemory(limit=200))
            except CareerDataError as error:
                self._title.setText(self.windowTitle())
                self._empty(tr("暂时无法读取档案，请稍后刷新。\n\n{0}", error))
                return
            self._facts = {item["id"]: item for item in snapshot["facts"]}
            rows = self._rows(snapshot)
            self._title.setText(f"{self.windowTitle()}  ·  {len(rows)}")
            for key, values in rows.items():
                item = QTreeWidgetItem(values)
                item.setData(0, Qt.ItemDataRole.UserRole, key)
                self._list.addTopLevelItem(item)
                if key == selected:
                    self._list.setCurrentItem(item)
        if not rows:
            self._empty()
        elif self._list.currentItem():
            self._select()
        else:
            first = self._list.topLevelItem(0)
            if first is not None:
                self._list.setCurrentItem(first)

    def _rows(self, snapshot: Json) -> dict[str, list[str]]:
        raise NotImplementedError

    def _select(self) -> None:
        raise NotImplementedError

    def _empty(self, message: str = "") -> None:
        raise NotImplementedError


class CareerMemoryDialog(_ArchiveDialog):
    def __init__(self, parent: QWidget, application: CareerApplication) -> None:
        super().__init__(parent, application, tr("求职记忆"), [tr("已确认的内容"), tr("类别")])
        self._sources: dict[str, str] = {}
        self._body = _Reader(tr("事实与来源"))
        self._detail.addWidget(self._body)
        self._delete = _button(tr("删除所选事实"), self._forget)
        self._delete.setStyleSheet("QPushButton:enabled {color:#A03828;}")
        self._actions.addWidget(self._delete)
        self.refresh()

    def _rows(self, snapshot: Json) -> dict[str, list[str]]:
        self._sources = {doc["id"]: doc["title"] for doc in snapshot["documents"]}
        return {key: [fact["fact_key"], tr(CATEGORIES.get(fact["category"], "其他"))]
                for key, fact in self._facts.items()}

    def _empty(self, message: str = "") -> None:
        self._delete.setEnabled(False)
        self._heading.setText(tr("事实与来源"))
        self._body.setPlainText(message or tr("还没有已确认的事实。\n\n在对话中提供简历或经历，确认保存后即可查看。"))

    def _select(self) -> None:
        fact = self._facts.get(self._selected())
        if not fact:
            self._empty()
            return
        source = fact["source_id"]
        origin = tr("你在对话中提供的内容") if source == "current_user" else (
            tr("简历《{0}》", self._sources[source]) if source in self._sources else tr("未找到原始简历")
        )
        self._heading.setText(tr("事实与来源"))
        self._body.setPlainText(
            tr("{0}\n\n{1}\n\n来源与原文\n\n{2}\n「{3}」", fact['fact_key'], fact['statement'], origin, fact['source_quote'])
        )
        self._delete.setEnabled(True)

    def _forget(self) -> None:
        selected = self._selected()
        fact = self._facts.get(selected)
        if not fact or not _confirm(
            self, tr("删除已确认的事实"),
            tr("删除「{0}」及其修订记录？\n\n原简历和聊天记录仍会保留。引用这条事实的报告将过期，需要重新生成。", fact['fact_key']),
        ) or selected != self._selected():
            return
        try:
            if fact not in self._app.execute(RecallMemory(limit=200))["facts"]:
                self._notice.setText(tr("记录已变化，未删除。请重新核对。"))
            else:
                self._app.execute(ForgetFact(selected), confirmed=True)
                self._notice.setText(tr("已删除。引用这条事实的报告需要重新生成。"))
        except CareerDataError as error:
            self._notice.setText(tr("删除失败。"))
            _error(self, tr("删除失败"), str(error))
        self.refresh()


class CareerReportDialog(_ArchiveDialog):
    def __init__(self, parent: QWidget, application: CareerApplication, workspace: Path) -> None:
        super().__init__(parent, application, tr("求职报告"), [tr("标题"), tr("状态")])
        self._workspace = workspace
        self._review: Json | None = None
        self._body = _Reader(tr("报告正文"))
        self._evidence = _Reader(tr("确认事实与来源"))
        sections = QSplitter(Qt.Orientation.Vertical)
        sections.setChildrenCollapsible(False)
        sections.addWidget(self._body)
        panel = QWidget()
        evidence = QVBoxLayout(panel)
        evidence.setContentsMargins(0, 8, 0, 0)
        label = QLabel(tr("确认事实与来源"))
        label.setStyleSheet("font-weight:600; color:#106757;")
        evidence.addWidget(label)
        evidence.addWidget(self._evidence)
        sections.addWidget(panel)
        sections.setSizes([355, 170])
        self._detail.addWidget(sections)
        self._export = _button(tr("导出 Markdown"), self._save)
        self._reject = _button(tr("拒绝"), lambda: self._decide("rejected"))
        self._accept = _button(tr("接受"), lambda: self._decide("accepted"))
        self._accept.setProperty("primary", True)
        for button in (self._export, self._reject, self._accept):
            self._actions.addWidget(button)
        self.refresh()

    def _rows(self, snapshot: Json) -> dict[str, list[str]]:
        return {row["id"]: [row["title"], review_status(row)] for row in snapshot["reviews"]}

    def _empty(self, message: str = "") -> None:
        self._review = None
        self._notice.clear()
        self._heading.setText(tr("报告正文"))
        self._body.setPlainText(message or tr("暂无报告。可在对话中请助手生成简历修改报告。"))
        self._evidence.clear()
        for button in (self._export, self._reject, self._accept):
            button.setEnabled(False)

    def _select(self) -> None:
        if not self._selected():
            self._empty()
            return
        try:
            review = self._app.execute(GetReview(self._selected()))
        except CareerDataError as error:
            self._empty(str(error))
            return
        # 切换报告或刷新出新的审阅状态、证据版本时，旧提示已不适用于当前内容。
        if review != self._review:
            self._notice.clear()
        self._review = review
        self._heading.setText(f"{review_status(review)}  ·  {review['created_at'][:10]}")
        self._body.markdown(render_review(review, []) + review["markdown"])
        self._evidence.setPlainText(evidence_text(review, self._facts))
        self._accept.setEnabled(not review["stale"])
        self._export.setEnabled(not review["stale"])
        self._reject.setEnabled(True)

    def _decide(self, decision: str) -> None:
        review = self._review
        if not review or (review["stale"] and decision == "accepted"):
            return
        action = tr("接受") if decision == "accepted" else tr("拒绝")
        self._execute(
            DecideReview(review["id"], decision),
            tr("确认{0}《{1}》？\n只更新审阅状态，原简历保持不变。", action, review['title']),
        )

    def _save(self) -> None:
        review = self._review
        if not review or review["stale"]:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, tr("将求职报告导出到工作区"), str(self._workspace / f"review-{review['id'][:8]}.md"),
            "Markdown (*.md)", options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not path or review is not self._review:
            return
        try:
            target = Path(path)
            if not target.suffix:
                target = target.with_suffix(".md")
            relative = target.relative_to(self._workspace).as_posix()
        except ValueError:
            _error(self, tr("导出路径无效"), tr("请选择工作区内的文件。"))
            return
        self._execute(
            ExportReview(review["id"], relative),
            tr("将《{0}》导出到 {1}？\n文件可能包含个人经历与来源原话。已有文件只核对，不覆盖。", review['title'], relative),
        )

    def _execute(self, command: DecideReview | ExportReview, prompt: str) -> None:
        review = self._review
        if not _confirm(self, tr("确认操作"), prompt) or review is not self._review:
            return
        if self._selected() != command.review_id:
            return
        try:
            if self._app.execute(GetReview(command.review_id)) != review:
                raise CareerDataError(tr("报告或证据已变化，本次操作已取消。请重新核对。"))
            result = self._app.execute(command, confirmed=True)
        except (CareerDataError, WorkspaceAccessError, OSError) as error:
            title = tr("导出结果待核对") if isinstance(error, ExportUnconfirmedError) else tr("操作失败")
            self._notice.setText(title)
            _error(self, title, str(error))
        else:
            if isinstance(command, ExportReview):
                action = tr("已核对并复用原导出") if result["reused"] else tr("已导出报告")
                self._notice.setText(f"{action} · {result['path']}")
            else:
                # 接受或拒绝会更新报告本身，自动刷新时应与操作返回的报告核对。
                self._review = result
                self._notice.setText(tr("求职报告{0}", tr(STATUS[result['status']])))
        self.refresh()
