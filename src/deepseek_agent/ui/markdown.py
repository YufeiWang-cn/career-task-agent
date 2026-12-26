"""兼容既有 Tk 渲染器。"""
from ..presentation.markdown import (
    InlineSpan, MarkdownBlock, normalize_web_url, parse_inline, parse_markdown,
)

__all__ = ["InlineSpan", "MarkdownBlock", "normalize_web_url", "parse_inline", "parse_markdown"]
