"""浏览器的操作与事件契约。HTTP 层不直接操作会话或执行业务命令。"""

from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event, Lock
from typing import Any
from uuid import uuid4

from ..agent import Agent, AgentCancelledError
from ..career.commands import GetReview, RecallMemory
from ..career.rendering import render_review
from ..conversation import Message
from ..runtime import AgentEvent, AgentEventType, TurnOutcome
from ..tools import Tool

Payload = dict[str, Any]
Emit = Callable[[Payload], None]
PAGE_SIZE = 60
STATUS_LIMIT = 1024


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
        self._active: str | None = None
        self.emit: Emit | None = None

    def begin(self, request_id: str) -> None:
        with self._lock:
            self._active = request_id
            self.cancelled.clear()

    def finish(self) -> None:
        with self._lock:
            self._active = None
            self.emit = None

    def cancel(self, request_id: str | None = None) -> None:
        with self._lock:
            if request_id is not None and request_id != self._active:
                raise BusyError("停止请求与当前任务不匹配。")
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
        # 只保存状态，使用消息位置区分模型在多轮中重复使用的工具 ID。
        self._statuses: OrderedDict[tuple[str, int, str], str] = OrderedDict()

    def close(self) -> None:
        self._gate.cancel()

    def _check_session(self, data: Payload) -> None:
        if ("expected_session_id" in data
                and data["expected_session_id"] != self._agent.session_id):
            raise BusyError("活动会话已切换，本次操作未执行。")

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
            self._gate.cancel(_required(data, "request_id") if "request_id" in data else "")
            return {"ok": True}
        if route == "confirm":
            self._gate.answer(data)
            return {"ok": True}
        with self._exclusive():
            self._check_session(data)
            if route == "state":
                return self._state(data)
            if route == "history":
                return self._history(data.get("before"))
            if route == "reports" and self._agent.career_enabled:
                return self._reports(data)
        raise ValueError("当前模式不支持此操作。")

    def _latest_tools(self) -> Iterator[tuple[int, Message]]:
        """从会话末端按页倒查，遇到本轮用户消息即停止。"""
        before = None
        while True:
            try:
                start, page = self._agent.history_page(PAGE_SIZE, before)
            except ValueError:
                # 分页位置失效时放弃本轮标签，仍向客户端返回原始终态。
                return
            for index in reversed(range(len(page))):
                message = page[index]
                if message["role"] == "user":
                    return
                if message["role"] == "tool":
                    yield start + index, message
            if not start:
                return
            before = start

    def _remember_statuses(self, outcome: TurnOutcome) -> None:
        # 中断时补齐的工具没有实时事件。只使用保留在当前会话的结构化结果。
        if not outcome.history_preserved or outcome.session_id != self._agent.session_id:
            return
        records = outcome.tool_records[-STATUS_LIMIT:]
        verified = []
        for record, (position, message) in zip(reversed(records), self._latest_tools()):
            if (
                message.get("tool_call_id") != record.call_id
                or message.get("name") != record.tool_name
                or message.get("content") != record.model_result
            ):
                return
            key = (outcome.session_id, position, record.call_id)
            verified.append((key, record.status.value))
        if len(verified) != len(records):
            return
        for key, status in reversed(verified):
            self._statuses[key] = status
            self._statuses.move_to_end(key)
            if len(self._statuses) > STATUS_LIMIT:
                self._statuses.popitem(last=False)

    def _history(self, before: object = None) -> Payload:
        if before is not None and type(before) is not int:
            raise ValueError("历史位置无效。")
        start, history = self._agent.history_page(PAGE_SIZE, before)
        # 只投影可见字段，尤其不能发送 reasoning_content 和历史工具参数。
        messages = []
        for position, m in enumerate(history, start=start):
            if m.get("role") not in ("user", "assistant", "tool"):
                continue
            # 空文件等工具结果可以合法地返回空字符串，仍需保留卡片和执行状态。
            content = m.get("content")
            if not isinstance(content, str) or (not content and m["role"] != "tool"):
                continue
            row = dict(position=position, role=m["role"], content=content, name=m.get("name"))
            if m["role"] == "tool":
                key = (self._agent.session_id, position, m.get("tool_call_id", ""))
                row["status"] = self._statuses.get(key)
            messages.append(row)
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
        request_id = _required(data, "request_id") if "request_id" in data else ""
        if len(request_id) > 128:
            raise ValueError("请求标识过长。")
        with self._exclusive():
            self._check_session(data)
            self._gate.begin(request_id)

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

            previous = self._agent.last_turn_outcome
            self._gate.emit = send
            try:
                start()
                outcome = self._agent.chat(
                    prompt, on_event=forward, should_cancel=self._gate.cancelled.is_set
                )
                return dict(type="done", status=outcome.status.value)
            except AgentCancelledError as exc:
                return dict(type="done", status="cancelled",
                            history_preserved=exc.tool_records_preserved)
            except Exception:
                # 不将供应商响应、凭据或本地路径透传给浏览器。
                latest = self._agent.last_turn_outcome
                if latest is None:
                    # 补齐中断记录本身也可能失败。运行时已确认的工具结果仍须提醒核对。
                    preserved = self._agent.last_turn_history_preserved
                else:
                    preserved = (
                        latest is not previous
                        and latest.session_id == self._agent.session_id
                        and latest.history_preserved
                    )
                return dict(type="error", history_preserved=preserved,
                            message="本轮未完成，请核对历史记录和本地运行日志。")
            finally:
                self._gate.finish()
                latest = self._agent.last_turn_outcome
                if latest is not None and latest is not previous and latest.tool_records:
                    self._remember_statuses(latest)
