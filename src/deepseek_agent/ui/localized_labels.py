"""让长期存在的 Tk 控件在语言切换时原地更新。"""

import tkinter as tk
from tkinter import ttk

from ..i18n import tr


class LocalizedLabels:
    """只绑定固定的界面文案，草稿、会话名和原始工具结果由原控件管理。"""

    def __init__(self, master: tk.Misc) -> None:
        self._master = master
        self._labels: dict[str, tk.StringVar] = {}

    def bind(self, source: str) -> tk.StringVar:
        if source not in self._labels:
            self._labels[source] = tk.StringVar(self._master, value=tr(source))
        return self._labels[source]

    def refresh(self) -> None:
        for source, label in self._labels.items():
            label.set(tr(source))


def notice_label(parent: tk.Misc, value: tk.StringVar, style: str) -> ttk.Label:
    """根据剩余空间换行，避免长状态文字遮挡操作按钮。"""
    label = ttk.Label(parent, textvariable=value, style=style, width=1, wraplength=220)

    def fit(event: tk.Event) -> None:
        width = max(60, event.width - 6)
        if str(label.cget("wraplength")) != str(width):
            label.configure(wraplength=width)

    label.bind("<Configure>", fit)
    return label
