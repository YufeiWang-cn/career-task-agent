"""开发者只读检查器。"""

import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from ..i18n import tr
from ..agent import Agent
from ..presentation.inspector import snapshot as _snapshot
from .theme import APP_BACKGROUND, TEXT_PRIMARY


class DeveloperInspector(tk.Toplevel):
    """打开时读取一次快照，不持有 Agent 或会话对象。"""

    def __init__(self, parent: tk.Tk | tk.Toplevel, agent: Agent) -> None:
        snapshot = _snapshot(agent)
        super().__init__(parent)
        self.title(tr("开发者检查器"))
        self.transient(parent)
        self.geometry("850x650")
        self.minsize(660, 480)
        self.configure(background=APP_BACKGROUND, padx=16, pady=14)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=2)
        ttk.Label(self, text=snapshot.summary, style="Section.TLabel", justify="left").grid(
            row=0, column=0, sticky="w",
        )
        if snapshot.steps:
            self.rowconfigure(2, weight=1)
            ttk.Label(
                self, text=tr("当前会话上一轮工具记录（{count}）", count=len(snapshot.steps)), style="Body.TLabel",
            ).grid(row=1, column=0, sticky="w", pady=(14, 5))
        trace = ttk.Frame(self)
        if snapshot.steps:
            trace.grid(row=2, column=0, sticky="nsew")
        table = ttk.Treeview(
            trace, columns=("index", "tool", "state"), show="headings", height=4,
        )
        for key, label, width in (
            ("index", tr("顺序"), 64), ("tool", tr("工具"), 280), ("state", tr("状态"), 230),
        ):
            table.heading(key, text=label, anchor="w")
            table.column(key, width=width, stretch=key != "index")
        for index, (name, state) in enumerate(snapshot.steps, 1):
            table.insert("", "end", values=(index, name, state))
        scrollbar = ttk.Scrollbar(trace, command=table.yview)
        scrollbar.pack(side="right", fill="y")
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(fill="both", expand=True)

        self._definitions = snapshot.definitions
        ttk.Label(
            self, text=tr("已注册工具（{count}）    选择工具查看参数结构", count=len(self._definitions)),
            style="Body.TLabel",
        ).grid(row=3, column=0, sticky="w", pady=(14, 5))
        detail = ttk.Frame(self)
        detail.grid(row=4, column=0, sticky="nsew")
        names = tk.Listbox(
            detail, width=26, height=6, exportselection=False, relief="flat",
            font=("Cascadia Mono", 10), foreground=TEXT_PRIMARY,
        )
        names.pack(side="left", fill="y")
        listing = ttk.Scrollbar(detail, command=names.yview)
        listing.pack(side="left", fill="y")
        names.configure(yscrollcommand=listing.set)
        self._schema = ScrolledText(
            detail, width=1, height=6, font=("Cascadia Mono", 10), wrap="word",
            padx=12, pady=8, relief="flat", foreground=TEXT_PRIMARY, state="disabled",
        )
        self._schema.pack(fill="both", expand=True, padx=(8, 0))

        def select_tool(_event: tk.Event) -> None:
            selection = names.curselection()
            if selection:
                self._show_schema(names.get(selection[0]))

        names.bind("<<ListboxSelect>>", select_tool)
        if self._definitions:
            names.insert("end", *self._definitions)
            names.selection_set(0)
            self._show_schema(names.get(0))
        else:
            self._show_schema("")

    def _show_schema(self, name: str) -> None:
        self._schema.configure(state="normal")
        try:
            self._schema.delete("1.0", "end")
            self._schema.insert("end", self._definitions.get(name, tr("当前没有注册工具。")))
        finally:
            self._schema.configure(state="disabled")
