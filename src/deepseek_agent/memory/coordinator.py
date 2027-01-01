"""协调对话内存、会话持久化和项目归属变更。"""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace

from ..i18n import tr, variants
from ..conversation import Conversation, Message
from ..planning import TaskPlan
from .json_store import (
    JsonSessionStore,
    SessionConflictError,
    SessionListChangedError,
    SessionStoreError,
    SessionWriteConflictError,
)
from .project import Project
from .project_store import JsonProjectStore, ProjectStoreError
from .session import Session


class SessionCoordinator:
    """维护当前会话，并为跨存储操作提供一致性边界。"""

    def __init__(
        self,
        conversation: Conversation,
        session_store: JsonSessionStore,
        project_store: JsonProjectStore,
    ) -> None:
        self._conversation = conversation
        self._session_store = session_store
        self._project_store = project_store
        self._current: Session
        self._restore_latest_session()

    @property
    def current(self) -> Session:
        """返回当前会话的独立快照。只读单个字段时可直接使用对应属性。"""
        return self._current.snapshot()

    @property
    def current_id(self) -> str:
        return self._current.id

    @property
    def current_title(self) -> str:
        return self._current.title

    @property
    def current_plan(self) -> TaskPlan | None:
        return self._current.plan

    def list_sessions(self, *, include_messages: bool = True) -> list[Session]:
        return [
            session.snapshot(include_messages=include_messages)
            for session in self._session_store.list_sessions()
        ]

    def list_projects(self) -> list[Project]:
        return self._project_store.list_projects()

    def create_project(self, name: str) -> Project:
        return self._project_store.create(name)

    def rename_project(self, project_id: str, name: str) -> Project:
        return self._project_store.rename(project_id, name)

    def delete_project(
        self,
        project_id: str,
        plan: TaskPlan | None,
    ) -> Project:
        """只移动仍属于目标项目的会话，失败时只补偿本次成功的移动。"""
        project = self._project_store.get(project_id)
        self.save_current(plan)
        moved: dict[str, tuple[Session, Session]] = {}
        try:
            for entry in self._session_store.list_sessions():
                if entry.project_id != project.id:
                    continue
                before = self._session_store.read_same_session(entry)
                if before is None or before.project_id != project.id:
                    continue
                # 列表可能复用缓存。只改独立副本的归属和时间，不复制或改写消息树。
                after = replace(before)
                after.move_to_project(None)
                self._session_store.save(after, expected_session=before)
                moved[before.id] = before, after

            # 新增或移回的会话不在本次选择内，不能继续删除它们所在的项目。
            if self._project_store.get(project.id) != project or any(
                item.project_id == project.id for item in self._session_store.list_sessions()
            ):
                raise ProjectStoreError(tr("项目或其中的会话已变化，项目未删除，请重新核对。"))
            deleted = self._project_store.delete(project.id)
        except Exception:
            if moved:
                self._restore_project_membership(project, moved)
            raise

        # 只同步元数据，其他窗口的对话和计划仍须显式重载。
        if self._current.id in moved:
            _, moved_current = moved[self._current.id]
            self._current = replace(
                self._current, project_id=None,
                title=moved_current.title, updated_at=moved_current.updated_at,
            )
        return deleted

    def start_new_session(
        self,
        plan: TaskPlan | None,
        project_id: str | None = None,
    ) -> Session:
        """保存当前会话后创建新会话，并在成功后切换内存状态。"""
        resolved_project_id = self._resolve_project_id(project_id)
        self.save_current(plan)
        return self._start_new_session(resolved_project_id).snapshot()

    def clear_conversation(self, plan: TaskPlan | None = None) -> Session:
        """持久化一个空会话快照，并在成功后清空对话内存。"""
        self.check_current(plan)
        cleared_messages = self._initial_messages()
        candidate = self._current.snapshot(include_messages=False)
        candidate.update_messages(cleared_messages)
        candidate.update_plan(None)
        with self._guard_current_write(plan):
            self._session_store.save(candidate, expected_session=self._saved_session)
        self._restore_session(candidate)
        return candidate.snapshot()

    def load_session(
        self,
        session_id: str,
        current_plan: TaskPlan | None,
    ) -> Session:
        """先校验目标，避免重新加载当前会话时用内存内容覆盖异常文件。"""
        session = self._session_store.load(session_id)
        saved = self.save_current(current_plan)
        if saved and session.id == self._current.id:
            # 刚写入的本地修改比开头读出的快照更新。
            return self.current

        result = session.snapshot()
        self._restore_session(session)
        return result

    def delete_session(
        self,
        session_id: str,
        replacement_project_id: str | None = None,
        *,
        current_plan: TaskPlan | None = None,
        expected_session: Session | None = None,
    ) -> str:
        """删除会话，并为被删除的当前会话准备可用替代项。"""
        key = session_id.strip().lower()
        current_id = self.current_id
        if expected_session is not None:
            # 列表中的其他会话若已切换为当前会话，旧操作不能沿用新的删除语义。
            if expected_session.id == current_id:
                raise SessionListChangedError()
            return self._session_store.delete(session_id, expected_session=expected_session)

        if not key or not current_id.startswith(key):
            target = self._session_store.load(session_id)
            return self._session_store.delete(session_id, expected_session=target)

        # 先按完整 ID 核对已加载的版本。原文件消失时，短 ID 可能指向另一条会话。
        self.check_current(current_plan)
        if key != current_id and self._session_store.load(key).id != current_id:
            raise SessionStoreError(tr("会话 ID 有歧义，请核对后使用完整 ID。"))

        resolved_project_id = self._resolve_project_id(replacement_project_id)
        # 替代会话先落盘，确保旧会话删除后仍有可用的当前会话。
        replacement = self._create_new_session(resolved_project_id)
        try:
            # 创建替代项期间其他窗口仍能续写，不能沿用创建前的检查结果。
            self.check_current(current_plan)
            try:
                deleted_id = self._session_store.delete(session_id, expected_session=self._saved_session)
            except SessionListChangedError:
                # 删除前的最后一次核对失败。区分文件不可用和内容变化，但不自动重试。
                self.check_current(current_plan)
                raise SessionConflictError(pending=self.has_changes(current_plan)) from None
        except Exception:
            self._discard_unused_replacement(replacement)
            raise

        self._restore_session(replacement)
        return deleted_id

    def _discard_unused_replacement(self, replacement: Session) -> None:
        """只撤回本次创建且仍未使用的会话，保留其他窗口的新内容。"""
        try:
            latest = self._session_store.read_if_changed(replacement) or replacement
            if latest == replacement:
                self._session_store.delete(replacement.id, expected_session=latest)
        except Exception:
            # 清理失败不能盖过原本的冲突或删除错误。
            pass

    def rename_session(
        self,
        session_id: str,
        title: str,
        current_plan: TaskPlan | None,
    ) -> Session:
        self.save_current(current_plan)
        with self._guard_current_write(current_plan):
            session = self._session_store.rename(session_id, title)
        return self._apply_session_update(session)

    def move_session(
        self,
        session_id: str,
        project_id: str | None,
        current_plan: TaskPlan | None,
    ) -> Session:
        self.save_current(current_plan)
        resolved_project_id = self._resolve_project_id(project_id)
        with self._guard_current_write(current_plan):
            session = self._session_store.move_to_project(session_id, resolved_project_id)
        return self._apply_session_update(session)

    @contextmanager
    def _guard_current_write(self, plan: TaskPlan | None) -> Iterator[None]:
        """只为正在编辑的会话提供重载或另存。其他条目冲突只需刷新列表。"""
        try:
            yield
        except SessionWriteConflictError as error:
            if error.session_id != self.current_id:
                raise
            raise SessionConflictError(
                pending=self.has_changes(plan), unavailable=error.unavailable,
            ) from None

    def _apply_session_update(self, session: Session) -> Session:
        """只保留当前会话。其他会话的独占对象可以直接交给调用方。"""
        if session.id == self._current.id:
            self._current = session.snapshot()
        return session

    def _restore_session(self, session: Session) -> None:
        """接管独占的会话消息。恢复时使用本实例的系统提示词。"""
        self._conversation.restore(session.messages, copy=False)
        self._record_saved(session)

    def _record_saved(self, session: Session) -> None:
        self._current = session
        # 改名、移动项目可能读到其他实例的内容。只有实际恢复或保存了对话
        # 才能更新本地基准，不能直接用最新的 _current 判断本地是否编辑过。
        self._saved_length = len(self._conversation)
        self._saved_tail = self._conversation.messages[-1]
        self._saved_session = session

    def has_changes(self, plan: TaskPlan | None) -> bool:
        # Conversation 只追加完整消息或截尾回滚。比较末条对象可识别
        # 截尾后补到相同长度的新内容，也能跳过已完全回滚的失败轮次。
        return (
            len(self._conversation) != self._saved_length
            or self._conversation.messages[-1] is not self._saved_tail
            or plan != self._saved_session.plan
        )

    def check_current(self, plan: TaskPlan | None) -> None:
        """只接纳不改变对话和计划的外部更新，不合并不同版本的消息。"""
        saved = self._saved_session
        try:
            latest = self._session_store.read_if_changed(saved)
        except SessionStoreError:
            raise SessionConflictError(pending=self.has_changes(plan), unavailable=True) from None
        if latest is None:
            return
        if (
            latest.created_at != saved.created_at
            or latest.plan != saved.plan
            or latest.messages != saved.messages
        ):
            raise SessionConflictError(pending=self.has_changes(plan))
        # 标题和项目可以沿用磁盘版本。不能将尚未保存的本地消息标为已保存。
        self._current = self._saved_session = latest

    def save_copy(self, plan: TaskPlan | None) -> Session:
        """经调用方明确要求，把当前历史和计划另存到未分类的新会话。"""
        suffix = tr("{0}（副本）", "")
        title = self.current_title[:80 - len(suffix)] + suffix
        candidate = Session.create(self._conversation.messages, title=title)
        candidate.update_plan(plan)
        self._session_store.save(candidate)
        self._record_saved(candidate)
        return candidate.snapshot()

    def save_current(self, plan: TaskPlan | None) -> bool:
        """有本地修改才写入，返回是否实际保存。失败时保留原基准以便重试。"""
        if not self.has_changes(plan):
            return False

        self.check_current(plan)
        current = self._current
        candidate = Session(
            id=current.id,
            title=current.title,
            created_at=current.created_at,
            updated_at=current.updated_at,
            project_id=current.project_id,
            messages=deepcopy(self._conversation.messages),
            plan=current.plan,
        )
        if candidate.title in variants("新会话"):
            first_user_message = next(
                (
                    message.get("content", "")
                    for message in self._conversation.visible_history()
                    if message.get("role") == "user"
                ),
                "",
            )
            if first_user_message:
                compact_title = " ".join(str(first_user_message).split())
                candidate.title = compact_title[:30]
        candidate.update_plan(plan)
        with self._guard_current_write(plan):
            self._session_store.save(candidate, expected_session=self._saved_session)
        self._record_saved(candidate)
        return True

    def _restore_latest_session(self) -> None:
        latest = self._session_store.latest()
        if latest is not None:
            try:
                # latest 来自共享列表缓存，先取得独立快照再接管消息。
                self._restore_session(latest.snapshot())
                return
            except ValueError:
                pass
        self._start_new_session()

    def _start_new_session(self, project_id: str | None = None) -> Session:
        session = self._create_new_session(project_id)
        self._restore_session(session)
        return session

    def _create_new_session(self, project_id: str | None = None) -> Session:
        session = Session.create(self._initial_messages(), project_id=project_id)
        self._session_store.save(session)
        return session

    def _resolve_project_id(self, project_id: str | None) -> str | None:
        if project_id is None:
            return None
        return self._project_store.get(project_id).id

    def _initial_messages(self) -> list[Message]:
        return [{"role": "system", "content": self._conversation.system_prompt}]

    def _restore_project_membership(
        self,
        project: Project,
        moved: dict[str, tuple[Session, Session]],
    ) -> None:
        """仅还原归属。保留其他实例的编辑、删除和重新归类。"""
        try:
            current = self._project_store.get(project.id)
        except (ProjectStoreError, OSError):
            raise ProjectStoreError(tr("无法核对原项目，未恢复会话归属。请检查未分类会话。")) from None
        if current.id != project.id or current.created_at != project.created_at:
            raise ProjectStoreError(tr("原项目已变化，未恢复会话归属。请检查未分类会话。")) from None

        incomplete = False
        for before, after in moved.values():
            try:
                latest = self._session_store.read_same_session(after)
                if latest is None or latest.project_id is not None:
                    continue
                updated_at = before.updated_at if latest == after else latest.updated_at
                restored = replace(latest, project_id=project.id, updated_at=updated_at)
                self._session_store.save(restored, expected_session=latest)
            except Exception:
                # 单条记录失败不应阻止其余补偿，也不向用户展示底层文件路径或内容。
                incomplete = True
        if incomplete:
            raise ProjectStoreError(
                tr("删除项目失败，部分会话归属未能恢复。请检查原项目和未分类会话。")
            ) from None
