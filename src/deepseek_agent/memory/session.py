"""定义可序列化的会话实体及其消息快照操作。"""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

from ..i18n import tr
from ..conversation import Message
from ..planning import TaskPlan
from ..timekeeping import iso_now_china


FileVersion = tuple[int, int, int, int, int]


def _now() -> str:
    return iso_now_china()


def _check_message_depth(container: dict[str, Any] | list[Any], depth: int = 1) -> None:
    # JSON 解码能接受的嵌套深度可能超过后续 deepcopy 的递归上限。
    if depth > 128:
        raise ValueError(tr("会话消息嵌套过深"))
    values = container.values() if isinstance(container, dict) else container
    for value in values:
        if isinstance(value, (dict, list)):
            _check_message_depth(value, depth + 1)


def _validate_messages(messages: object) -> list[Message]:
    """在会话进入缓存或交给桌面渲染前，检查恢复和工具展示依赖的字段。"""
    if not isinstance(messages, list) or not messages:
        raise ValueError(tr("会话消息列表无效"))
    for message in messages:
        if not isinstance(message, dict) or not isinstance(message.get("role"), str):
            raise ValueError(tr("会话消息格式错误"))
        if message["role"] == "tool" and not isinstance(message.get("tool_call_id", ""), str):
            raise ValueError(tr("会话工具结果标识无效"))
        calls = message.get("tool_calls")
        if calls is None:
            continue
        if not isinstance(calls, list):
            raise ValueError(tr("会话工具调用列表无效"))
        for call in calls:
            if not isinstance(call, dict) or not isinstance(call.get("id"), str):
                raise ValueError(tr("会话工具调用标识无效"))
            function = call.get("function")
            if not isinstance(function, dict) or not isinstance(function.get("arguments", ""), str):
                raise ValueError(tr("会话工具调用参数格式错误"))
    if messages[0]["role"] != "system":
        raise ValueError(tr("会话记录缺少 system 消息"))
    _check_message_depth(messages)
    return messages


@dataclass(slots=True)
class Session:
    """保存会话标识、项目归属、时间信息和完整消息历史。"""

    id: str
    title: str
    created_at: str
    updated_at: str
    project_id: str | None = None
    messages: list[Message] = field(default_factory=list)
    plan: TaskPlan | None = None
    # 仅用于本机核对读到的文件，随 snapshot 保留，不进入 JSON 和会话内容比较。
    _file_version: FileVersion | None = field(default=None, repr=False, compare=False)
    # 无文件标识时，轻量列表只保留原文摘要，无需持有全部消息。
    _content_digest: bytes | None = field(default=None, repr=False, compare=False)

    @classmethod
    def create(
        cls,
        messages: list[Message],
        title: str | None = None,
        project_id: str | None = None,
    ) -> "Session":
        now = _now()
        return cls(
            id=uuid4().hex,
            title=tr("新会话") if title is None else title,
            created_at=now,
            updated_at=now,
            project_id=project_id,
            messages=deepcopy(messages),
        )

    def snapshot(self, *, include_messages: bool = True) -> "Session":
        """复制可变的消息树。字符串和不可变的任务计划可直接复用。"""
        return replace(self, messages=deepcopy(self.messages) if include_messages else [])

    def update_messages(self, messages: list[Message]) -> None:
        self.messages = deepcopy(messages)
        self.updated_at = _now()

    def update_plan(self, plan: TaskPlan | None) -> None:
        """替换当前会话保存的最新任务计划快照。"""
        self.plan = plan
        self.updated_at = _now()

    def rename(self, title: str) -> None:
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError(tr("会话名称不能为空"))
        if len(normalized_title) > 80:
            raise ValueError(tr("会话名称不能超过 80 个字符"))
        self.title = normalized_title
        self.updated_at = _now()

    def move_to_project(self, project_id: str | None) -> None:
        self.project_id = project_id
        self.updated_at = _now()

    def to_dict(self) -> dict[str, Any]:
        """返回可直接序列化的数据视图。

        调用方约定：返回值只用于 ``json.dumps`` 或传入
        ``from_dict``（后者会自行深拷贝），因此这里不做消息深拷贝；
        保存链路原本因此多出一次全量拷贝。
        """
        return {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "project_id": self.project_id,
            "messages": self.messages,
            "plan": self.plan.to_dict() if self.plan is not None else None,
        }

    @classmethod
    def from_dict(cls, data: object, *, copy_messages: bool = True) -> "Session":
        """默认隔离调用方的数据。仅当接管刚解码的独占 JSON 时才可省略复制。"""
        if not isinstance(data, dict):
            raise ValueError(tr("会话文件必须是 JSON 对象"))
        required = ("id", "title", "created_at", "updated_at", "messages")
        if any(key not in data for key in required):
            raise ValueError(tr("会话文件缺少必要字段"))
        if not all(isinstance(data[key], str) for key in required[:-1]):
            raise ValueError(tr("会话基本信息格式错误"))
        messages = _validate_messages(data["messages"])
        project_id = data.get("project_id")
        raw_plan = data.get("plan")
        if project_id is not None and not isinstance(project_id, str):
            raise ValueError(tr("会话所属项目格式错误"))
        if raw_plan is not None and not isinstance(raw_plan, dict):
            raise ValueError(tr("会话计划格式错误"))
        # 旧计划没有 ID。重复读取同一文件时不能每次生成一个不同的随机标识。
        if raw_plan is not None and raw_plan.get("id") is None:
            raw_plan = dict(raw_plan, id=f"legacy-{data['id']}")
        plan = TaskPlan.from_dict(raw_plan) if raw_plan is not None else None
        return cls(
            id=data["id"],
            title=data["title"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            project_id=project_id,
            messages=deepcopy(messages) if copy_messages else messages,
            plan=plan,
        )
