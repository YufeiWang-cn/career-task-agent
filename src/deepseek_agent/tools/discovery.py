"""按需公开工具定义。检索仅影响模型可见性，不授予任何执行权限。"""

import json
import re
from collections.abc import Iterable

from ..i18n import tr
from .base import JsonObject, Tool, ToolExecutionError


def _keywords(query: str) -> set[str]:
    terms: set[str] = set()
    for word in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", query.casefold()):
        if len(word) > 2 and "\u4e00" <= word[0] <= "\u9fff":
            terms.update(word[i:i + 2] for i in range(len(word) - 1))
        else:
            terms.add(word)
    return terms


class ToolSearch(Tool):
    """以完整名称或中英文关键词检索。每轮从当前模式的基础工具重新开始。"""

    name = "tool_search"
    parameters: JsonObject = {
        "type": "object",
        "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 120}},
        "required": ["query"],
        "additionalProperties": False,
    }

    def __init__(self, tools: Iterable[Tool], always: set[str]) -> None:
        self._catalog = {tool.name: tool for tool in tools if tool.name not in always}
        self._loaded: set[str] = set()
        self.description = (
            tr("按工具全名或中英文关键词查找能力，最多加载 3 项。下一步按返回的工具定义调用。未命中可换用完整工具名。可检索：") + tr("、").join(sorted(self._catalog))
        )

    def begin_turn(self) -> None:
        self._loaded.clear()

    def visible(self, name: str) -> bool:
        return name not in self._catalog or name in self._loaded

    def execute(self, arguments: JsonObject) -> str:
        value = arguments.get("query")
        if (set(arguments) != {"query"} or not isinstance(value, str)
                or not value.strip() or len(value) > 120):
            raise ToolExecutionError(tr("请仅提供 1 到 120 个字符的 query。"))
        query = value.strip().casefold()
        matches = [name for name in self._catalog if name.casefold() == query]
        if not matches:
            keywords = _keywords(query)
            ranked = []
            for name, tool in self._catalog.items():
                parts = set(name.casefold().split("_"))
                description = tool.description.casefold()
                aliases = " ".join(tool.search_terms).casefold()
                score = sum(
                    4 if term in parts else 2 if term in aliases else int(term in description)
                    for term in keywords
                )
                if score:
                    ranked.append((-score, name))
            matches = [name for _, name in sorted(ranked)[:3]]
        self._loaded.update(matches)
        return json.dumps({"matches": matches}, ensure_ascii=False)
