"""使用 Qt 的本地富文本控件。模型文本只经受限 Markdown 解析，不加载任何嵌入资源。"""

import json
from html import escape
from typing import TYPE_CHECKING

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices, QTextCursor
from PySide6.QtWidgets import QApplication, QTextBrowser, QWidget

from ..presentation.markdown import normalize_web_url, parse_inline, parse_markdown
from .viewer import DetailDialog

if TYPE_CHECKING:
    from ..agent import Agent

_TOOL_STATES = {
    "succeeded": ("成功", "#106757", "#EAF4EF"),
    "failed": ("失败", "#9E3628", "#FBECE9"),
    "rejected": ("已拒绝", "#485D66", "#EDF1F3"),
    "skipped": ("已跳过", "#485D66", "#EDF1F3"),
    "result_unknown": ("待核对", "#854505", "#FFF0CB"),
}


def inline(text: str) -> str:
    pieces = []
    for span in parse_inline(text):
        value = escape(span.text)
        if span.style == "link" and span.target:
            value = f'<a href="{escape(span.target)}">{value}</a>'
        elif span.style in {"code", "bold", "italic"}:
            tag = {"bold": "b", "italic": "i", "code": "code"}[span.style]
            value = f"<{tag}>{value}</{tag}>"
        pieces.append(value)
    return "".join(pieces)


def pretty(content: str) -> str:
    try:
        data = json.loads(content)
        if isinstance(data, (dict, list)):
            return json.dumps(data, ensure_ascii=False, indent=2)
    except (ValueError, RecursionError):
        pass
    return content


class Transcript(QTextBrowser):
    """单文档按页显示，滚动与查找交给 Qt。流式阶段只追加新到达的文本。"""

    notice = Signal(str)
    page_size = 60

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setAcceptDrops(False)
        self.setObjectName("transcript")
        self.anchorClicked.connect(self.activate)
        self.document().setDocumentMargin(18)
        self.document().setDefaultStyleSheet("""
            p { margin: 8px 0; line-height: 145%; }
            a { color: #106757; text-decoration: none; font-size: 13px; font-weight: 600; }
            code { color: #895126; background: #f5f0e9; }
            small { color: #627976; }
            th, td { padding: 6px; }
        """)
        self.details: list[tuple[str, str, str]] = []
        self.turns: list[int] = []
        self.streaming = False
        self.limit = self.page_size
        self.start = 0

    def loadResource(self, kind: int, url: QUrl | str) -> None:
        return None

    def _action_links(self, title: str, content: str, language: str = "") -> str:
        index = len(self.details)
        self.details.append((title, content, language))
        return f'<a href="view:{index}">全屏查看</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="copy:{index}">复制</a>'

    def activate(self, url: QUrl) -> None:
        if url.scheme() in {"view", "copy"}:
            key = url.path()
            if not key.isdecimal() or len(key) > 9 or int(key) >= len(self.details):
                return
            title, value, language = self.details[int(key)]
            if url.scheme() == "copy":
                QApplication.clipboard().setText(value)
                self.notice.emit("已复制到剪贴板")
                return
            position = self.verticalScrollBar().value()
            dialog = DetailDialog(self, title, value, language=language)
            dialog.showFullScreen()
            dialog.exec()
            dialog.deleteLater()
            self.verticalScrollBar().setValue(position)
        elif normalize_web_url(url.toString()):
            QDesktopServices.openUrl(url)

    def card(self, title: str, value: str, language: str = "") -> str:
        preview = "\n".join(value.split("\n", 8)[:8])[:680]
        if len(preview) < len(value):
            preview += "\n…"
        preview = "<br>".join(
            escape(line[:128]) + ("…" if len(line) > 128 else "") for line in preview.splitlines()
        )
        return (
            f"<p><b>{escape(title)}</b>　　 {self._action_links(title, value, language)}</p>"
            '<table width="100%" cellpadding="10" bgcolor="#152F31"><tr><td>'
            f'<font face="Consolas" color="#DBF5EE">{preview.replace(" ", "&nbsp;")}</font>'
            "</td></tr></table>"
        )

    def markdown(self, text: str) -> str:
        parts = []
        for block in parse_markdown(text):
            value = block.text
            if block.kind == "code":
                parts.append(self.card(block.language, value, block.language))
            elif block.kind == "table":
                rows = []
                for i, row in enumerate((block.headers, *block.rows)):
                    tag = "td" if i else "th"
                    cells = "".join(f"<{tag}>{inline(cell)}</{tag}>" for cell in row)
                    rows.append(f"<tr>{cells}</tr>")
                parts.append(
                    '<table cellspacing="1" bgcolor="#EEF5F2">' + "".join(rows) + "</table>"
                )
            elif block.kind == "heading":
                parts.append(f'<p><b><font size="+1">{inline(value)}</font></b></p>')
            elif block.kind == "quote":
                parts.append(f"<blockquote>{inline(value)}</blockquote>")
            elif block.kind == "rule":
                parts.append("<hr>")
            elif block.kind != "blank":
                parts.append(f"<p>{escape(block.marker)} {inline(value)}</p>")
        return "".join(parts)

    def show_history(self, agent: "Agent", *, earlier: bool = False, reset: bool = False) -> None:
        if reset:
            self.limit = self.page_size
        bar = self.verticalScrollBar()
        remaining = bar.maximum() - bar.value()
        if earlier:
            self.limit += self.page_size
        self.start, messages = agent.history_page(self.limit)
        self.clear()
        self.streaming = False
        self.details.clear()
        self.turns.clear()
        calls: dict[str | None, str] = {}
        # 分页可能从并行工具组中间开始。只取紧邻该组的请求参数，不跨越用户轮次。
        if messages and messages[0].get("role") == "tool":
            before = self.start
            while before > 0:
                before, previous = agent.history_page(32, before)
                request = next((m for m in reversed(previous) if m.get("role") != "tool"), None)
                if request is not None:
                    if request.get("role") == "assistant":
                        for call in request.get("tool_calls") or ():
                            calls[call.get("id")] = call.get("function", {}).get("arguments", "")
                    break
        last = agent.last_turn_outcome
        statuses: dict[int, str] = {}
        if last and last.tool_records and last.session_id == agent.session_id:
            # 只将已核对的上轮状态附在本轮对应的位置，不按跨轮可重复的 ID 猜测。
            positions = [i for i, m in enumerate(messages) if m["role"] == "user"]
            end = positions[-1] if positions else 0
            tools = [i for i in range(end, len(messages)) if messages[i]["role"] == "tool"]
            # 最新一轮跨页时，可见工具是该轮记录的尾部。
            records = last.tool_records
            if not positions and tools:
                records = records[-len(tools):]
            if len(tools) == len(records):
                for i, record in zip(tools, records):
                    if (messages[i].get("name") == record.tool_name
                            and messages[i].get("tool_call_id") == record.call_id
                            and messages[i].get("content") == record.model_result):
                        statuses[i] = record.status.value
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        for i, message in enumerate(messages):
            role, text = message["role"], str(message.get("content") or "")
            if role == "user":
                calls.clear()
                self.turns.append(cursor.position())
                cursor.insertHtml('<p style="color:#106757"><b>你</b></p>'
                                  '<p>' + escape(text).replace("\n", "<br>") + '</p>')
            elif role == "assistant":
                if text:
                    links = self._action_links("助手回复", text, "markdown")
                    cursor.insertHtml(f"<p><b>职行助手</b>　　 {links}</p>" + self.markdown(text))
                for call in message.get("tool_calls") or ():
                    function = call.get("function", {})
                    calls[call.get("id")] = function.get("arguments", "")
                if not text:
                    continue
            elif role == "tool":
                args = calls.pop(message.get("tool_call_id"), "")
                name = str(message.get("name") or "工具")
                badge = ""
                if style := _TOOL_STATES.get(statuses.get(i, "")):
                    state, color, background = style
                    badge = (
                        f' <span style="background-color:{background};color:{color};'
                        f'font-weight:600">{state}</span>'
                    )
                links = self._action_links(f"{name} · 结果", pretty(text))
                if args:
                    links += " &nbsp;&nbsp; | &nbsp;&nbsp; 参数 " + self._action_links(f"{name} · 参数", pretty(args), "json")
                cursor.insertHtml(
                    f"<p><b>工具　{escape(name)}</b>{badge}<br>结果 {links}</p>"
                )
            cursor.insertBlock()
        cursor.endEditBlock()
        self.document().size()
        bar.setValue(
            bar.maximum() - remaining
            if earlier or (not reset and remaining > 48)
            else bar.maximum()
        )

    def append_live(self, value: str, *, start_turn: bool = False) -> None:
        bar = self.verticalScrollBar()
        follow = start_turn or bar.maximum() - bar.value() <= 48
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        if start_turn:
            cursor.insertHtml('<p style="color:#106757"><b>你</b></p>'
                              '<p>' + escape(value).replace("\n", "<br>") + '</p>')
            cursor.insertBlock()
            cursor.insertHtml("<p><b>职行助手</b></p>")
            cursor.insertBlock()
            self.streaming = True
        else:
            cursor.insertText(value)
        if follow:
            self.document().size()
            bar.setValue(bar.maximum())

    def go_turn(self, direction: int) -> None:
        position = self.textCursor().position()
        turns = self.turns if direction > 0 else reversed(self.turns)
        for target in turns:
            if (target - position) * direction > 0:
                cursor = self.textCursor()
                cursor.setPosition(target)
                self.setTextCursor(cursor)
                self.ensureCursorVisible()
                break
