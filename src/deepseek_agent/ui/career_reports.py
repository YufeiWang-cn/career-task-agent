"""查看求职报告与证据。审阅和导出经本地确认后交给现有业务用例。"""

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from ..career.application import CareerApplication
from ..career.commands import DecideReview, ExportReview, GetReview, RecallMemory
from ..career.domain import CareerDataError, ExportUnconfirmedError, Json
from ..career.presentation import STATUS as _STATUS, evidence_text as _evidence_text
from ..career.presentation import review_status as _status
from ..career.rendering import render_review
from ..i18n import tr
from ..workspace import WorkspaceAccessError
from .localized_labels import notice_label
from .markdown_cards import RenderedMarkdownPreview
from .theme import APP_BACKGROUND, TEXT_PRIMARY


class CareerReportWindow(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Tk | tk.Toplevel,
        application: CareerApplication,
        workspace: Path,
        *,
        is_busy: Callable[[], bool],
        set_status: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self._app = application
        self._workspace = workspace
        self._is_busy = is_busy
        self._set_status = set_status
        self._review: Json | None = None
        self._facts: dict[str, Json] = {}
        self.title(tr("求职报告"))
        self.transient(parent)
        self.geometry("960x660")
        self.minsize(720, 480)
        self.configure(background=APP_BACKGROUND, padx=16, pady=14)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=3)
        self.rowconfigure(3, weight=1)

        ttk.Label(self, text=tr("求职报告"), style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self._summary = tk.StringVar(self)
        ttk.Label(self, textvariable=self._summary, style="Section.TLabel").grid(
            row=0, column=1, sticky="w", pady=8,
        )
        listing = ttk.Frame(self)
        listing.grid(row=1, column=0, rowspan=3, sticky="nsew", padx=(0, 14))
        self._reports = ttk.Treeview(listing, columns=("state",), selectmode="browse", height=5)
        self._reports.heading("#0", text=tr("标题"), anchor="w")
        self._reports.column("#0", width=158)
        self._reports.heading("state", text=tr("状态"))
        self._reports.column("state", width=100, anchor="center")
        scroll = ttk.Scrollbar(listing, command=self._reports.yview)
        scroll.pack(side="right", fill="y")
        self._reports.configure(yscrollcommand=scroll.set)
        self._reports.pack(fill="both", expand=True)
        self._reports.bind("<<TreeviewSelect>>", self._select)

        self._body = RenderedMarkdownPreview(self, "")
        ttk.Label(self, text=tr("确认事实与来源"), style="Section.TLabel").grid(
            row=2, column=1, sticky="w", pady=8,
        )
        self._evidence = ScrolledText(
            self, height=5, width=1, wrap="word", padx=12, pady=10,
            font=("Microsoft YaHei UI", 10), foreground=TEXT_PRIMARY, relief="flat",
        )
        self._evidence.grid(row=3, column=1, sticky="nsew")
        actions = ttk.Frame(self, style="App.TFrame")
        actions.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(actions, text=tr("刷新"), command=self.refresh).pack(side="left")
        self._notice = tk.StringVar(self)
        notice_label(actions, self._notice, "Body.TLabel").pack(
            side="left", fill="x", expand=True, padx=10,
        )
        self._export = ttk.Button(actions, text=tr("导出 Markdown"), command=self._save)
        self._reject = ttk.Button(actions, text=tr("拒绝"), command=lambda: self._decide("rejected"))
        self._accept = ttk.Button(
            actions, text=tr("接受"), command=lambda: self._decide("accepted"), style="Accent.TButton",
        )
        for button in (self._accept, self._reject, self._export):
            button.pack(side="right", padx=(8, 0))
        self.refresh()

    def refresh(self) -> None:
        selected = self._reports.selection()
        self._reports.delete(*self._reports.get_children())
        self._review = None
        self._facts.clear()
        if self._is_busy():
            self._display(None, tr("当前任务正在运行，请稍后刷新。"))
            return
        try:
            snapshot = self._app.execute(RecallMemory(limit=200))
        except CareerDataError as error:
            self._display(None, str(error))
            return
        self._facts = {fact["id"]: fact for fact in snapshot["facts"]}
        for review in snapshot["reviews"]:
            self._reports.insert(
                "", "end", iid=review["id"], text=review["title"], values=(_status(review),),
            )
        rows = self._reports.get_children()
        if not rows:
            self._display(None, tr("暂无报告。可在对话中请助手生成简历修改报告。"))
            return
        target = selected[0] if selected and selected[0] in rows else rows[0]
        self._reports.selection_set(target)
        self._reports.see(target)
        self._select()

    def _select(self, _event: tk.Event | None = None) -> None:
        selected = self._reports.selection()
        if not selected or (self._review and self._review["id"] == selected[0]):
            return
        try:
            review = self._app.execute(GetReview(selected[0]))
        except CareerDataError as error:
            self._display(None, str(error))
            return
        # 旧档案可能只保留自由正文，仍可查看，但须遵守过期限制。
        content = render_review(review, []) + review["markdown"]
        self._display(review, content)

    def _display(self, review: Json | None, content: str) -> None:
        self._review = review
        self._summary.set(
            f"{_status(review)}  ·  {review['created_at'][:10]}" if review else tr("报告正文")
        )
        self._body.destroy()
        self._body = RenderedMarkdownPreview(self, content)
        self._body.grid(row=1, column=1, sticky="nsew")
        self._evidence.configure(state="normal")
        self._evidence.delete("1.0", "end")
        if review:
            self._evidence.insert("end", _evidence_text(review, self._facts))
        self._evidence.configure(state="disabled")
        current = bool(review and not review["stale"])
        self._accept.state(["!disabled" if current else "disabled"])
        self._export.state(["!disabled" if current else "disabled"])
        self._reject.state(["!disabled" if review else "disabled"])

    def _decide(self, decision: str) -> None:
        review = self._review
        if not review or self._is_busy() or (review["stale"] and decision == "accepted"):
            return
        action = tr("接受") if decision == "accepted" else tr("拒绝")
        self._confirm(
            DecideReview(review["id"], decision),
            tr("确认{action}《{title}》？\n只更新审阅状态，原简历保持不变。", action=action, title=review['title']),
        )

    def _save(self) -> None:
        review = self._review
        if not review or review["stale"] or self._is_busy():
            return
        path = filedialog.asksaveasfilename(
            parent=self, title=tr("将求职报告导出到工作区"), initialdir=str(self._workspace),
            initialfile=f"review-{review['id'][:8]}.md", defaultextension=".md",
            filetypes=[("Markdown", "*.md")], confirmoverwrite=False,
        )
        if not path:
            return
        try:
            relative = Path(path).relative_to(self._workspace).as_posix()
        except ValueError:
            messagebox.showerror(tr("导出路径无效"), tr("请选择工作区内的文件。"), parent=self)
            return
        self._confirm(
            ExportReview(review["id"], relative),
            tr(
                "将《{title}》导出到 {relative}？\n文件可能包含个人经历与来源原话。已有文件只核对，不覆盖。",
                title=review['title'],
                relative=relative,
            ),
        )

    def _confirm(self, command: DecideReview | ExportReview, prompt: str) -> None:
        if not messagebox.askyesno(tr("确认操作"), prompt, parent=self, default="no"):
            return
        if self._is_busy() or self._reports.selection() != (command.review_id,):
            return
        try:
            result = self._app.execute(command, confirmed=True)
        except (CareerDataError, WorkspaceAccessError, OSError) as error:
            title = tr("导出结果待核对") if isinstance(error, ExportUnconfirmedError) else tr("操作失败")
            self._notice.set(title)
            messagebox.showerror(title, str(error), parent=self)
        else:
            if isinstance(command, ExportReview):
                action = tr("已核对并复用原导出") if result["reused"] else tr("已导出报告")
                status = f"{action} · {result['path']}"
            else:
                status = tr("求职报告{value}", value=tr(_STATUS[result["status"]]))
            self._notice.set(status)
            self._set_status(status)
        self.refresh()
