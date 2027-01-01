"""导出应用调用方最常使用的 Agent、事件和执行结果接口。"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .agent import Agent
    from .config import Settings
    from .journal import RecoveryIssue, RunJournal, RunJournalError
    from .planning import PlanExecutionScope, PlanKind, PlanStep, PlanStepStatus, TaskPlan
    from .runtime import AgentCancelledError, AgentEvent, AgentEventType, RunStatus, TurnOutcome
    from .tool_execution import ToolExecutionRecord, ToolExecutionStart, ToolExecutionStatus, ToolExecutor
    from .tools import ToolEffect

# 这里集中声明包对外公开的主要接口。
# __all__ 只限制 import *；普通的显式导入仍可访问其他名称。
__all__ = [
    "Agent",
    "AgentCancelledError",
    "AgentEvent",
    "AgentEventType",
    "RecoveryIssue",
    "PlanExecutionScope",
    "PlanKind",
    "PlanStep",
    "PlanStepStatus",
    "RunStatus",
    "RunJournal",
    "RunJournalError",
    "Settings",
    "TaskPlan",
    "ToolEffect",
    "ToolExecutionRecord",
    "ToolExecutionStart",
    "ToolExecutionStatus",
    "ToolExecutor",
    "TurnOutcome",
]

# 首次设置、帮助和环境诊断都不需要加载模型 SDK。保持 Python API 的导入路径不变。
_MODULES = {
    name: module
    for module, names in (
        ("agent", ("Agent",)),
        ("config", ("Settings",)),
        ("journal", ("RecoveryIssue", "RunJournal", "RunJournalError")),
        ("planning", ("PlanExecutionScope", "PlanKind", "PlanStep", "PlanStepStatus", "TaskPlan")),
        ("runtime", ("AgentCancelledError", "AgentEvent", "AgentEventType", "RunStatus", "TurnOutcome")),
        ("tool_execution", ("ToolExecutionRecord", "ToolExecutionStart", "ToolExecutionStatus", "ToolExecutor")),
        ("tools", ("ToolEffect",)),
    )
    for name in names
}


def __getattr__(name: str) -> Any:
    if name not in _MODULES:
        raise AttributeError(name)
    value = getattr(import_module(f".{_MODULES[name]}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()).union(__all__))
