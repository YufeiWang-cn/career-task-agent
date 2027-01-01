"""Tk 简历选择器，共用桌面端的路径检查与副本准备。"""

import ctypes as ctypes
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from ..i18n import tr
from ..career.resume_selection import ResumeSelectionError, select_resume
from ..workspace import WorkspaceGuard as WorkspaceGuard


def prepare_resume(parent: tk.Tk, workspace: Path) -> str | None:
    def choose(root: Path) -> str:
        return filedialog.askopenfilename(
            parent=parent, title=tr("选择简历"), initialdir=str(root),
            filetypes=[(tr("简历文件"), "*.pdf *.docx *.txt *.md")],
        )

    def confirm(prompt: str) -> bool:
        return messagebox.askyesno(tr("复制简历到工作区？"), prompt, parent=parent, default="no")

    try:
        return select_resume(workspace, choose, confirm)
    except (ResumeSelectionError, tk.TclError) as exc:
        message = str(exc) if isinstance(exc, ResumeSelectionError) else tr("无法打开简历选择窗口。")
        messagebox.showerror(tr("无法准备简历"), message, parent=parent)
        return None
