"""组装求职工具和每轮刷新、独立于聊天历史的长期记忆。"""

from dataclasses import replace
from pathlib import Path

from ..runtime.contracts import RunContext
from ..tools import ToolRegistry
from ..workspace import WorkspaceGuard
from .documents import DocumentReader
from .context import CareerContextBuilder
from .application import CareerApplication
from .tool_adapters import build_career_registry
from ..infrastructure.local_reports import LocalReportExporter
from .use_cases import CareerUseCases


class CareerService:
    def __init__(self, store: CareerUseCases, workspace: Path, max_file_size: int) -> None:
        self.store = store
        self.reader = DocumentReader(workspace)
        self.guard = WorkspaceGuard(workspace, max_file_size)
        self.application = CareerApplication(store, self.reader, LocalReportExporter(self.guard))
        self._run_context = RunContext("", "", "", "", "")
        self.policy = (Path(__file__).parents[1] / "prompts" / "career.md").read_text(
            encoding="utf-8"
        )
        self._context_cache: tuple[tuple[int, str], str] | None = None

    def bind_turn(self, context: RunContext) -> None:
        self._run_context = context
        # 数据版本只跟踪当前存储实例的写入，新一轮需重新读取其他实例的修改。
        self._context_cache = None

    @property
    def run_context(self) -> RunContext:
        return self._run_context

    @property
    def current_user(self) -> str:
        """旧接口兼容：这里表示本轮原话，而非登录身份。"""
        return self._run_context.user_message

    @current_user.setter
    def current_user(self, value: str) -> None:
        self._run_context = replace(self._run_context, user_message=value)

    def runtime_context(self) -> str:
        cache_key = (self.store.generation, self.current_user)
        cached = self._context_cache
        if cached is not None and cached[0] == cache_key:
            return cached[1]
        # 构建成功后一起更新键和值，读取失败时下次调用仍会重试。
        context = self._build_runtime_context()
        self._context_cache = (cache_key, context)
        return context

    def registry(self, existing: ToolRegistry) -> ToolRegistry:
        return build_career_registry(self, existing)

    def _build_runtime_context(self) -> str:
        return CareerContextBuilder(self.store, self.policy).build(self.run_context.user_message)
