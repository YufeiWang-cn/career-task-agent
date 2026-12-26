"""浏览器的操作与事件契约。HTTP 层不直接操作会话或执行业务命令。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event, Lock
from typing import Any
from uuid import uuid4

from ..agent import Agent, AgentCancelledError
from ..career.commands import GetReview, RecallMemory
from ..career.rendering import render_review
from ..runtime import AgentEvent, AgentEventType
from ..tools import Tool

Payload = dict[str, Any]
Emit = Callable[[Payload], None]
PAGE_SIZE = 60


class BusyError(Exception):
    """单个工作台只有一个活动会话，运行中拒绝切换。"""


def _required(data: Payload, key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} 必须是非空文本。")
    return value


class ApprovalGate:
    """每个确认请求只接受一次决定。取消、超时或发送失败时拒绝。"""

    def __init__(self, timeout: float = 180) -> None:
        self.cancelled = Event()
        self._lock = Lock()
        self._answered = Event()
        self._pending: str | None = None
        self._allowed = False
        self._timeout = timeout
        self.emit: Emit | None = None

    def cancel(self) -> None:
        with self._lock:
            self.cancelled.set()
            self._answered.set()

    def answer(self, data: Payload) -> None:
        with self._lock:
            if (self._pending is None or self._pending != data.get("id")
                    or self._answered.is_set() or not isinstance(data.get("allow"), bool)):
                raise ValueError("确认请求无效或已过期。")
            self._allowed = data["allow"]
            self._answered.set()

    def confirm(self, tool: Tool, arguments: str) -> bool:
        with self._lock:
            if self.cancelled.is_set() or self.emit is None or self._pending is not None:
                return False
            send = self.emit
            self._answered.clear()
            self._allowed = False
            self._pending = uuid4().hex
            request = dict(type="confirm", id=self._pending, name=tool.name,
                           detail=f"{tool.confirmation_description or tool.description}\n\n{arguments}")
        try:
            send(request)
            answered = self._answered.wait(self._timeout)
            with self._lock:
                return answered and self._allowed and not self.cancelled.is_set()
        finally:
            with self._lock:
                self._pending = None


def _present_event(event: AgentEvent) -> Payload | None:
    if event.type is AgentEventType.TEXT_DELTA:
        return dict(type="text", content=event.content)
    if event.type is AgentEventType.PLAN_UPDATED:
        return dict(type="plan", plan=event.plan.to_dict() if event.plan else None)
    if event.tool_call is not None:
        call = event.tool_call
        if event.tool_record is not None:
            return dict(type="result", id=call.id, name=call.name,
                        content=event.tool_result, status=event.tool_record.status.value)
        return dict(type="tool", id=call.id, name=call.name)
    return None


class Workbench:
    def __init__(self, agent: Agent, gate: ApprovalGate) -> None:
        self._agent = agent
        self._gate = gate
        self._lock = Lock()

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise BusyError("当前任务正在运行，请先停止或等待完成。")
        try:
            yield
        finally:
            self._lock.release()

    def request(self, route: str, data: Payload) -> Payload:
        if route == "cancel":
            self._gate.cancel()
            return {"ok": True}
        if route == "confirm":
            self._gate.answer(data)
            return {"ok": True}
        with self._exclusive():
            if route == "state":
                return self._state(data)
            if route == "history":
                return self._history(data.get("before"))
            if route == "reports" and self._agent.career_enabled:
                return self._reports(data)
        raise ValueError("当前模式不支持此操作。")

    def _history(self, before: object = None) -> Payload:
        if before is not None and type(before) is not int:
            raise ValueError("历史位置无效。")
        start, history = self._agent.history_page(PAGE_SIZE, before)
        # 只投影可见字段，尤其不能发送 reasoning_content 和历史工具参数。
        messages = [
            dict(role=m["role"], content=m["content"], name=m.get("name"))
            for m in history
            if m.get("role") in ("user", "assistant", "tool") and m.get("content")
        ]
        return dict(before=start, messages=messages)

    def _state(self, data: Payload) -> Payload:
        agent = self._agent
        action = data.get("action")
        if action == "new":
            agent.start_new_session()
        elif action == "load":
            agent.load_session(_required(data, "value"))
        elif action == "model":
            agent.select_model(_required(data, "value"))
        elif action is not None:
            raise ValueError("未知的会话操作。")
        projects = {p.id: p.name for p in agent.list_projects()}
        sessions = [
            dict(id=s.id, title=s.title, project=projects.get(s.project_id or "", ""))
            for s in agent.list_sessions()
        ]
        return dict(
            session_id=agent.session_id, title=agent.session_title, sessions=sessions,
            model=agent.model_name, models=agent.available_models, career=agent.career_enabled,
            plan=agent.current_plan.to_dict() if agent.current_plan else None,
            warnings=[issue.message for issue in agent.recovery_issues], **self._history(),
        )

    def _reports(self, data: Payload) -> Payload:
        app = self._agent.career_application
        fields = ("id", "title", "stale", "status")
        if "id" not in data:
            reviews = app.execute(RecallMemory(limit=1))["reviews"]
            return {"reports": [{key: r[key] for key in fields} for r in reviews]}
        review = app.execute(GetReview(_required(data, "id")))
        content = render_review(review, []) + review["markdown"]
        return {**{key: review[key] for key in fields}, "content": content}

    def chat(self, data: Payload, start: Callable[[], None], emit: Emit) -> Payload:
        prompt = _required(data, "prompt")
        with self._exclusive():
            self._gate.cancelled.clear()
            start()

            def send(payload: Payload) -> None:
                try:
                    emit(payload)
                except OSError:
                    self._gate.cancel()
                    raise

            def forward(event: AgentEvent) -> None:
                payload = _present_event(event)
                if payload is not None:
                    send(payload)

            self._gate.emit = send
            try:
                outcome = self._agent.chat(
                    prompt, on_event=forward, should_cancel=self._gate.cancelled.is_set
                )
                return dict(type="done", status=outcome.status.value)
            except AgentCancelledError:
                return dict(type="done", status="cancelled")
            except Exception:
                # 不将供应商响应、凭据或本地路径透传给浏览器。
                return dict(type="error", message="本轮未完成，请核对历史记录和本地运行日志。")
            finally:
                self._gate.emit = None
