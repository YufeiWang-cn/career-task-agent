"""让用户按内容核对或删除求职档案里的确认事实。"""

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from ..career.application import CareerApplication
from ..career.commands import ForgetFact, RecallMemory
from ..career.domain import CareerDataError, Json
from ..career.presentation import CATEGORIES as _CATEGORIES
from ..i18n import tr
from .localized_labels import notice_label
from .theme import APP_BACKGROUND, TEXT_PRIMARY


class CareerMemoryWindow(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Tk | tk.Toplevel,
        application: CareerApplication,
        *,
        set_status: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self._app = application
        self._set_status = set_status
        self._facts: dict[str, Json] = {}
        self._sources: dict[str, str] = {}
        self.title(tr("求职记忆"))
        self.transient(parent)
        self.geometry("840x510")
        self.minsize(660, 380)
        self.configure(background=APP_BACKGROUND, padx=16, pady=14)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        self.bind("<Escape>", lambda _: self.destroy())

        self._heading = tk.StringVar(self)
        ttk.Label(self, textvariable=self._heading, style="Title.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 10),
        )
        ttk.Label(self, text=tr("事实与来源"), style="Section.TLabel").grid(
            row=0, column=1, sticky="w", pady=(0, 10),
        )
        listing = ttk.Frame(self)
        listing.grid(row=1, column=0, sticky="nsew", padx=(0, 14))
        self._list = ttk.Treeview(listing, columns=("key",), selectmode="browse", height=5)
        self._list.heading("#0", text=tr("类别"), anchor="w")
        self._list.column("#0", width=110, stretch=False)
        self._list.heading("key", text=tr("已确认的内容"), anchor="w")
        self._list.column("key", width=185)
        scrollbar = ttk.Scrollbar(listing, command=self._list.yview)
        scrollbar.pack(side="right", fill="y")
        self._list.configure(yscrollcommand=scrollbar.set)
        self._list.pack(fill="both", expand=True)
        self._list.bind("<<TreeviewSelect>>", self._select)
        self._detail = ScrolledText(
            self, height=5, width=1, wrap="word", padx=16, pady=14, spacing3=4,
            font=("Microsoft YaHei UI", 10), foreground=TEXT_PRIMARY, relief="flat",
        )
        self._detail.grid(row=1, column=1, sticky="nsew")
        self._detail.tag_configure("heading", font=("Microsoft YaHei UI", 11, "bold"))
        actions = ttk.Frame(self, style="App.TFrame")
        actions.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Button(actions, text=tr("刷新"), command=self.refresh).pack(side="left")
        self._notice = tk.StringVar(self)
        notice_label(actions, self._notice, "Body.TLabel").pack(
            side="left", fill="x", expand=True, padx=10,
        )
        ttk.Button(actions, text=tr("关闭"), command=self.destroy).pack(side="right")
        self._delete = ttk.Button(
            actions, text=tr("删除所选事实"), style="Danger.TButton", command=self._forget,
        )
        self._delete.pack(side="right", padx=8)
        self.refresh()
        self._list.focus_set()

    def refresh(self) -> None:
        selected = self._list.selection()
        self._list.delete(*self._list.get_children())
        self._facts.clear()
        self._sources.clear()
        try:
            snapshot = self._app.execute(RecallMemory(limit=200))
        except CareerDataError as error:
            self._heading.set(tr("求职记忆"))
            self._display(None, tr("暂时无法读取求职记忆。请稍后刷新。\n\n{error}", error=error))
            return
        self._sources = {doc["id"]: doc["title"] for doc in snapshot["documents"]}
        self._facts = {fact["id"]: fact for fact in snapshot["facts"]}
        self._heading.set(tr("求职记忆 · {count} 条", count=len(self._facts)))
        for fact_id, fact in self._facts.items():
            self._list.insert(
                "", "end", iid=fact_id, text=tr(_CATEGORIES.get(fact["category"], "其他")),
                values=(fact["fact_key"],),
            )
        if not self._facts:
            self._display(None, tr("还没有已确认的事实。\n\n在对话中提供简历或经历，确认保存后就能在这里查看。"))
            return
        target = selected[0] if selected and selected[0] in self._facts else next(iter(self._facts))
        self._list.selection_set(target)
        self._list.focus(target)
        self._list.see(target)
        self._select()

    def _select(self, _event: tk.Event | None = None) -> None:
        selected = self._list.selection()
        if self._facts:
            self._display(self._facts.get(selected[0]) if selected else None, tr("请选择一条事实。"))

    def _display(self, fact: Json | None, empty: str) -> None:
        self._delete.state(["!disabled" if fact else "disabled"])
        self._detail.configure(state="normal")
        self._detail.delete("1.0", "end")
        if fact:
            source = fact["source_id"]
            origin = tr("你在对话中提供的内容") if source == "current_user" else (
                tr("简历《{value}》", value=self._sources[source]) if source in self._sources else tr("未找到原始简历")
            )
            self._detail.insert("end", fact["fact_key"] + "\n", "heading")
            self._detail.insert("end", fact["statement"] + "\n\n")
            self._detail.insert("end", tr("来源与原文\n"), "heading")
            self._detail.insert("end", f"{origin}\n「{fact['source_quote']}」")
        else:
            self._detail.insert("end", empty)
        self._detail.configure(state="disabled")
        self._detail.yview_moveto(0)

    def _forget(self) -> None:
        selected = self._list.selection()
        if not selected or selected[0] not in self._facts:
            return
        fact = self._facts[selected[0]]
        if not messagebox.askyesno(
            tr("删除已确认的事实"),
            tr(
                "删除「{fact_key}」及其修订记录？\n\n原简历和聊天记录仍会保留。引用这条事实的报告将过期，需要重新生成。",
                fact_key=fact['fact_key'],
            ),
            parent=self, default="no",
        ) or self._list.selection() != selected:
            return
        try:
            # 另一窗口可能已修改同一事实，先重新核对用户看到的版本。
            current = self._app.execute(RecallMemory(limit=200))["facts"]
            if fact not in current:
                self._notice.set(tr("记录已变化，未删除。请重新核对。"))
            else:
                self._app.execute(ForgetFact(selected[0]), confirmed=True)
                self._notice.set(tr("已删除。引用这条事实的报告需要重新生成。"))
                self._set_status(self._notice.get())
        except CareerDataError as error:
            self._notice.set(tr("删除失败。"))
            messagebox.showerror(tr("删除失败"), str(error), parent=self)
        self.refresh()
