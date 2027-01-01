"""注册工具，并负责工具名称查找和基础参数解析。"""

import json
from collections.abc import Iterable

from ..i18n import tr
from .base import JsonObject, Tool, ToolExecutionError, ToolNotFoundError
from .discovery import ToolSearch


class ToolRegistry:
    """集中管理工具实例、提供给模型的工具结构和调用分发。"""

    def __init__(self, tools: Iterable[Tool] | None = None) -> None:
        self._tools: dict[str, Tool] = {}
        self._search: ToolSearch | None = None
        for tool in tools or ():
            self.register(tool)

    def register(self, tool: Tool) -> None:
        if self._search is not None:
            raise ValueError(tr("请在启用工具检索前完成注册。"))
        if tool.name in self._tools:
            raise ValueError(tr("工具已注册：{0}", tool.name))
        self._tools[tool.name] = tool

    def enable_search(self, always: set[str]) -> None:
        """完成模式筛选后，基于最终白名单创建检索目录。"""
        search = ToolSearch(self._tools.values(), always)
        self.register(search)
        self._search = search

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError as error:
            raise ToolNotFoundError(tr("不存在的工具：{0}", name)) from error

    @property
    def schemas(self) -> list[JsonObject]:
        return [
            tool.schema for tool in self._tools.values()
            if self._search is None or self._search.visible(tool.name)
        ]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)

    def begin_turn(self) -> None:
        """通知全部工具开始新的用户轮次。"""
        for tool in self._tools.values():
            tool.begin_turn()

    def prepare(self, name: str, raw_arguments: str) -> tuple[Tool, JsonObject]:
        """解析一次工具调用，并返回目标工具及经过基础校验的参数。"""
        tool = self.get(name)
        if self._search is not None and not self._search.visible(name):
            raise ToolExecutionError(tr("尚未加载 {0}，请先通过 tool_search 检索完整工具名。", name))

        try:
            arguments = json.loads(raw_arguments or "{}")
        except json.JSONDecodeError as error:
            raise ToolExecutionError(
                tr("工具 {0} 的参数不是有效 JSON：{1}", name, error.msg)
            ) from error

        if not isinstance(arguments, dict):
            raise ToolExecutionError(tr("工具 {0} 的参数必须是 JSON 对象。", name))

        return tool, arguments
