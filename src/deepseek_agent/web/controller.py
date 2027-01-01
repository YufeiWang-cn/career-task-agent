"""浏览器的操作与事件契约。HTTP 层不直接操作会话或执行业务命令。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Event, Lock
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from ..career.commands import GetReview, RecallMemory
from ..career.rendering import render_review
from ..i18n import get_language, set_language, tr, variants
from ..memory import ProjectStoreError, SessionConflictError, SessionStoreError
from ..presentation.recovery import TurnRecovery, decide_recovery
from ..runtime import AgentCancelledError, AgentEvent, AgentEventType
from ..tools import Tool

if TYPE_CHECKING:
    from ..agent import Agent

Payload = dict[str, Any]
Emit = Callable[[Payload], None]
PAGE_SIZE = 60


class BusyError(Exception):
    """单个工作台只有一个活动会话，运行中拒绝切换。"""


class LanguageSaveError(Exception):
    """语言偏好未能落盘，继续使用原语言。"""


class PendingCopyError(BusyError):
    """切换会话前需要用户决定如何保留本地修改。"""

    def __init__(self, session_id: str, copy_id: str) -> None:
        super().__init__(tr("会话已变化，未切换。请先保留本地修改。"))
        self.session_id = session_id
        self.copy_id = copy_id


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
                raise BusyError(tr("停止请求与当前任务不匹配。"))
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
            description = tr(tool.confirmation_description or tool.description)
            request = dict(type="confirm", id=self._pending, name=tool.name,
                           detail=f"{description}\n\n{arguments}")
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
    def __init__(self, agent: "Agent", gate: ApprovalGate) -> None:
        self._agent = agent
        self._gate = gate
        self._lock = Lock()
        self._pending_copy: tuple[str, str] | None = None
        self._pending_save: tuple[str, str] | None = None

    def _offer_copy(self) -> tuple[str, str]:
        """同一份未保存内容共用一次机会，多个标签页只能成功另存一次。"""
        session_id = self._agent.session_id
        self._pending_save = None
        if self._pending_copy is None or self._pending_copy[0] != session_id:
            self._pending_copy = session_id, uuid4().hex
        return self._pending_copy

    def close(self) -> None:
        self._gate.cancel()

    def _check_session(self, data: Payload) -> None:
        if ("expected_session_id" in data
                and data["expected_session_id"] != self._agent.session_id):
            raise BusyError(tr("活动会话已切换，本次操作未执行。"))

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise BusyError(tr("当前任务正在运行，请先停止或等待完成。"))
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
            if route == "language":
                # 与会话操作共用互斥锁。只改偏好，不重新载入会话或消费待保存标识。
                try:
                    set_language(_required(data, "language"))
                except OSError:
                    raise LanguageSaveError from None
                return self._language_state()
            if route == "state":
                try:
                    return self._state(data)
                except SessionConflictError as error:
                    if error.pending:
                        raise PendingCopyError(*self._offer_copy()) from None
                    raise
            if route == "history":
                return self._history(data.get("before"))
            if route == "reports" and self._agent.career_enabled:
                return self._reports(data)
        raise ValueError("当前模式不支持此操作。")

    def _language_state(self) -> Payload:
        return dict(language=get_language(), warnings=[i.message for i in self._agent.recovery_issues])

    def _default_title(self) -> bool:
        # 与 Qt 一致。即便用户的第一条消息恰为“新会话”，也保留原始标题。
        return self._agent.session_title in variants("新会话") and not self._agent.history_page(1)[1]

    def _history(self, before: object = None) -> Payload:
        if before is not None and type(before) is not int:
            raise ValueError("历史位置无效。")
        start, history, statuses = self._agent.history_page_with_statuses(PAGE_SIZE, before)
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
                row["status"] = statuses.get(position)
            messages.append(row)
        return dict(before=start, messages=messages)

    def _save_state(self) -> Payload:
        """只在工作台持锁且 Agent 已空闲时读取。多个标签页共用同一轮的保存标识。"""
        if not self._agent.has_unsaved_changes:
            self._pending_save = None
            return {"unsaved": False}
        source = self._agent.session_id
        if self._pending_copy and self._pending_copy[0] == source:
            return dict(unsaved=True, copy_id=self._pending_copy[1])
        if not self._pending_save or self._pending_save[0] != source:
            self._pending_save = source, uuid4().hex
        return dict(unsaved=True, save_id=self._pending_save[1])

    def _terminal(self, *, recovery: TurnRecovery | None = None, **event: Any) -> Payload:
        # 正常落盘的轮次沿用原有终态。即使随后列表刷新失败，也要告知未保存状态。
        if recovery is not None:
            event["history_preserved"] = recovery.history_preserved
            # 兼容原有协议，仅在没有保留记录但也未确认安全回滚时禁止回填。
            if not recovery.history_preserved and not recovery.restore_prompt:
                event["restore_prompt"] = False
        status = self._save_state()
        if status["unsaved"]:
            event.update(status)
        return event

    def _sessions(self) -> list[Payload]:
        projects = {p.id: p.name for p in self._agent.list_projects()}
        return [
            dict(id=s.id, title=s.title, project=projects.get(s.project_id or "", ""))
            for s in self._agent.list_sessions(include_messages=False)
        ]

    def _save(self, data: Payload) -> Payload:
        source = _required(data, "expected_session_id")
        save_id = _required(data, "save_id")
        if self._pending_save != (source, save_id):
            raise BusyError(tr("待保存的内容已变化，请重新核对当前会话。"))
        try:
            saved = self._agent.save_session()
        except OSError:
            # 本地文件超时也要返回错误，不能被 HTTP 层误判为浏览器断开连接。
            raise SessionStoreError("会话写入失败。") from None
        self._pending_save = None
        result: Payload = dict(session_id=source, title=self._agent.session_title,
                               default_title=self._default_title(), language=get_language(),
                               saved=saved, unsaved=False)
        try:
            result["sessions"] = self._sessions()
        except (OSError, SessionStoreError, ProjectStoreError):
            # 保存已经完成，列表独立刷新失败不应让用户再次写入。
            pass
        return result

    def _state(self, data: Payload) -> Payload:
        agent = self._agent
        action = data.get("action")
        if action == "save":
            return self._save(data)
        if action == "new":
            agent.start_new_session()
        elif action == "load":
            agent.load_session(_required(data, "value"))
        elif action == "save-copy":
            source = _required(data, "expected_session_id")
            copy_id = _required(data, "copy_id")
            if self._pending_copy != (source, copy_id):
                raise BusyError(tr("另存请求已过期，请核对会话列表。"))
            agent.save_session_copy()
        elif action == "model":
            agent.select_model(_required(data, "value"))
        elif action is not None:
            raise ValueError("未知的会话操作。")
        if action in ("new", "load", "save-copy"):
            # 切换已提交。即使后续列表读取失败或响应丢失，旧操作也不能再用。
            self._pending_copy = None
            self._pending_save = None
        save_state = self._save_state()
        try:
            sessions = self._sessions()
        except (OSError, SessionStoreError, ProjectStoreError):
            # 只读同步时，侧栏暂不可用也不能挡住当前对话和保存入口。
            if action is not None or not save_state["unsaved"]:
                raise
            sessions = []
            save_state["sessions_unavailable"] = True
        return dict(
            session_id=agent.session_id, title=agent.session_title, sessions=sessions,
            model=agent.model_name, models=agent.available_models, career=agent.career_enabled,
            plan=agent.current_plan.to_dict() if agent.current_plan else None,
            default_title=self._default_title(), **self._language_state(), **self._history(), **save_state,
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
                if event.type is AgentEventType.TURN_STARTED:
                    self._pending_copy = None
                    self._pending_save = None
                payload = _present_event(event)
                if payload is not None:
                    send(payload)

            session_id = self._agent.session_id
            previous = self._agent.last_turn_outcome
            self._gate.emit = send
            try:
                start()
                outcome = self._agent.chat(
                    prompt, on_event=forward, should_cancel=self._gate.cancelled.is_set
                )
                return self._terminal(type="done", status=outcome.status.value)
            except Exception as error:
                # 不将供应商响应、凭据或本地路径透传给浏览器。
                recovery = decide_recovery(
                    session_id, previous, self._agent.last_turn_outcome, error,
                    preserved=self._agent.last_turn_history_preserved,
                ).for_session(self._agent.session_id)
                if isinstance(error, AgentCancelledError):
                    return self._terminal(type="done", status="cancelled", recovery=recovery)
                if not isinstance(error, SessionConflictError):
                    return self._terminal(type="error", recovery=recovery,
                                          message=tr("本轮未完成，请核对历史记录和本地运行日志。"))
                if error.pending:
                    message = tr("本地对话尚未保存，问题未发送")
                    if recovery.history_preserved:
                        message = tr("本轮尚未保存，请先核对工具结果")
                    elif error.during_turn:
                        message = tr("会话在执行期间发生变化，本轮未保存")
                    self._offer_copy()
                    return self._terminal(type="error", recovery=recovery, message=message)
                reason = (
                    tr("会话在执行期间变化或无法读取。请核对记录后重新选择会话。") if error.during_turn
                    else tr("会话有变化或无法读取，问题未发送。请核对记录后重新选择会话。")
                )
                return self._terminal(type="error", recovery=recovery, message=reason)
            finally:
                self._gate.finish()
