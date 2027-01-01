"""使用独立 JSON 文件持久化会话，并支持短 ID 查找。"""

import hashlib
import json
import logging
import os
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..i18n import tr
from ..timekeeping import timestamp_sort_key
from .session import FileVersion, Session


logger = logging.getLogger(__name__)


class SessionStoreError(RuntimeError):
    """表示会话文件的读取、写入或定位操作失败。"""

    pass


class _SessionFileMissing(SessionStoreError):
    """精确路径已消失，区别于无法读取或内容损坏。"""


class SessionWriteConflictError(SessionStoreError):
    """临时文件写入期间，原会话已变化或无法核对。"""

    def __init__(self, session_id: str, *, unavailable: bool = False) -> None:
        self.session_id = session_id
        self.unavailable = unavailable
        reason = tr("会话已删除或无法读取") if unavailable else tr("会话已变化")
        super().__init__(tr("{0}，未覆盖最新内容。请核对会话后再操作。", reason))


class SessionListChangedError(SessionStoreError):
    """列表中的删除目标已经过期，当前对话无需恢复。"""

    def __init__(self) -> None:
        super().__init__(tr("会话未删除。目标会话已变化或无法核对，请在列表中重新选择并查看最新内容。"))


class SessionConflictError(SessionStoreError):
    """本地与磁盘上的会话已分叉，或无法确认磁盘版本。"""

    def __init__(
        self, *, pending: bool, unavailable: bool = False, during_turn: bool = False,
    ) -> None:
        self.pending = pending
        self.unavailable = unavailable
        self.during_turn = during_turn
        reason = tr("会话文件已删除或无法读取。") if unavailable else tr("其他窗口已修改这条会话。")
        action = (
            tr("本地还有未保存的内容，请先另存副本，勿重复执行工具。")
            if pending else tr("请重新载入并核对内容，或新建会话。")
        )
        super().__init__(reason + action)


def _file_version(stat: os.stat_result) -> FileVersion | None:
    # 原子替换可能保留相同的长度和修改时间。缺少文件标识时只读，不缓存。
    if not stat.st_ino:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def _path_version(path: Path) -> FileVersion | None:
    try:
        return _file_version(path.stat())
    except OSError:
        return None


def _record_version(session: Session, version: FileVersion | None, content: str) -> None:
    session._file_version = version
    session._content_digest = (
        None if version is not None else hashlib.sha256(content.encode("utf-8")).digest()
    )


@dataclass(slots=True)
class _CacheEntry:
    version: FileVersion
    session: Session


class JsonSessionStore:
    """以原子替换方式保存会话，并隔离损坏的单个会话文件。

    列表缓存按已打开文件的标识和元数据核对版本，命中时无需读取正文。
    ``load`` 始终重新读盘，返回调用方可安全修改的独占对象。
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._directory.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, _CacheEntry] = {}
        self._cache_lock = threading.Lock()

    @property
    def directory(self) -> Path:
        """返回当前会话文件所在的目录。"""
        return self._directory

    def save(self, session: Session, *, expected_session: Session | None = None) -> None:
        path = self._path_for(session.id)
        # 唯一临时文件名避免并发保存同一会话时互相覆盖。
        temporary_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        content = json.dumps(session.to_dict(), ensure_ascii=False, indent=2)
        try:
            temporary_path.write_text(content, encoding="utf-8")
            # 只记自己写入的文件。发布后路径可能已经指向另一个实例的版本。
            version = _file_version(temporary_path.stat())
            if expected_session is not None:
                self._check_write_version(session.id, expected_session)
            # 同一文件系统内的替换避免目标文件只写入一部分内容。
            temporary_path.replace(path)
            _record_version(session, version, content)
            self._invalidate(session.id)
        except OSError:
            raise SessionStoreError(tr("无法保存会话，请检查目录权限和可用空间。")) from None
        finally:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

    def load(self, session_id: str) -> Session:
        """精确加载一个会话，始终返回独占的新对象。

        调用方（如 ``move_to_project``/``rename``）会原地修改返回值并保存，
        因此这里不能复用列表缓存中的共享对象，否则会把缓存里同一对象
        的其他引用一并污染。
        """
        resolved_id = self._resolve_id(session_id)
        session, _ = self._read_session(self._path_for(resolved_id))
        return session

    def read_if_changed(self, saved: Session) -> Session | None:
        """精确检查已打开的 ID。文件标识不可用时重新读取，不能退回前缀匹配。"""
        path = self._path_for(saved.id)
        if saved._file_version is not None and saved._file_version == _path_version(path):
            return None
        session, _ = self._read_session(path)
        return session

    def read_same_session(self, saved: Session) -> Session | None:
        """按完整 ID 和创建时间取只读版本。原记录已删或被替换则返回空。"""
        try:
            latest = self.read_if_changed(saved) or saved
        except _SessionFileMissing:
            return None
        return latest if latest.created_at == saved.created_at else None

    @staticmethod
    def _read_session(path: Path) -> tuple[Session, FileVersion | None]:
        """从同一文件句柄获取版本和正文。关闭后再解析，缩短文件占用时间。"""
        try:
            with path.open("r", encoding="utf-8") as source:
                try:
                    version = _file_version(os.fstat(source.fileno()))
                except OSError:
                    version = None
                content = source.read()
            data = json.loads(content)
            session = Session.from_dict(data, copy_messages=False)
        except FileNotFoundError:
            raise _SessionFileMissing(tr("无法读取会话文件，请检查文件是否存在及读取权限。")) from None
        except OSError:
            raise SessionStoreError(tr("无法读取会话文件，请检查文件是否存在及读取权限。")) from None
        except (ValueError, RecursionError):
            raise SessionStoreError(tr("会话文件内容无效，请检查格式或从备份恢复。")) from None
        if session.id != path.stem:
            raise SessionStoreError(tr("会话文件名与内部 ID 不一致。"))
        _record_version(session, version, content)
        return session, version

    def list_sessions(self) -> list[Session]:
        """列出全部会话；文件未变化时复用缓存解析结果。

        返回的 Session 对象可能来自缓存并被多个调用方共享，
        消费方只读元数据，不得原地修改。
        """
        sessions: list[Session] = []
        for path in self._directory.glob("*.json"):
            try:
                sessions.append(self._listed_session(path))
            except SessionStoreError as error:
                logger.warning(tr("已跳过一个会话文件。%s"), error)
        return sorted(
            sessions,
            key=lambda session: timestamp_sort_key(session.updated_at),
            reverse=True,
        )

    def latest(self) -> Session | None:
        sessions = self.list_sessions()
        return sessions[0] if sessions else None

    def _matches_version(self, resolved_id: str, expected: Session) -> bool:
        """只核对原条目，无文件标识时仅重读目标文件。"""
        if resolved_id != expected.id:
            return False
        path = self._path_for(resolved_id)
        if expected._file_version is not None:
            return _path_version(path) == expected._file_version
        if expected._content_digest is None:
            return False
        latest, _ = self._read_session(path)
        return latest._content_digest == expected._content_digest

    def _check_write_version(self, session_id: str, expected: Session) -> None:
        """发布前核对版本。只有读到有效的新版本时，才建议用户重新载入。"""
        try:
            if self._matches_version(session_id, expected):
                return
            # 摘要比较已读取正文。文件标识变化时还需区分可读取、已删除和已损坏。
            if expected._file_version is not None:
                self._read_session(self._path_for(session_id))
        except SessionStoreError:
            raise SessionWriteConflictError(session_id, unavailable=True) from None
        raise SessionWriteConflictError(session_id)

    def delete(self, session_id: str, *, expected_session: Session | None = None) -> str:
        if expected_session is None:
            resolved_id = self._resolve_id(session_id)
        else:
            try:
                resolved_id = self._resolve_id(session_id)
                matches = self._matches_version(resolved_id, expected_session)
            except SessionStoreError:
                # 缺失、损坏或短 ID 有歧义时都保留文件，不泄露会话详情。
                raise SessionListChangedError() from None
            if not matches:
                raise SessionListChangedError()
        try:
            self._path_for(resolved_id).unlink()
        except OSError:
            raise SessionStoreError(tr("无法删除会话，请检查文件是否存在及目录权限。")) from None
        self._invalidate(resolved_id)
        return resolved_id

    def rename(self, session_id: str, title: str) -> Session:
        session = self.load(session_id)
        expected = session.snapshot(include_messages=False)
        try:
            session.rename(title)
        except ValueError as error:
            raise SessionStoreError(str(error)) from error
        self.save(session, expected_session=expected)
        return session

    def move_to_project(
        self,
        session_id: str,
        project_id: str | None,
    ) -> Session:
        session = self.load(session_id)
        expected = session.snapshot(include_messages=False)
        session.move_to_project(project_id)
        self.save(session, expected_session=expected)
        return session

    def _invalidate(self, session_id: str) -> None:
        with self._cache_lock:
            self._cache.pop(session_id, None)

    def _listed_session(self, path: Path) -> Session:
        """读盘和解析都在锁外进行。遇到替换最多重读一次，避免持续写入拖住侧栏。"""
        session_id = path.stem
        with self._cache_lock:
            previous = self._cache.get(session_id)
        if previous is not None and previous.version == _path_version(path):
            return previous.session

        for _ in range(2):
            session, version = self._read_session(path)
            if version is None:
                return session
            if version == _path_version(path):
                with self._cache_lock:
                    # 另一次刷新可能已发布新结果，不能用迟到的读取覆盖它。
                    if self._cache.get(session_id) is previous:
                        self._cache[session_id] = _CacheEntry(version, session)
                break
        return session

    def _resolve_id(self, session_id: str) -> str:
        value = session_id.strip().lower()
        if not value or any(character not in "0123456789abcdef" for character in value):
            raise SessionStoreError(tr("会话 ID 格式错误"))
        exact_path = self._path_for(value)
        if exact_path.exists():
            return value
        matches = [path.stem for path in self._directory.glob(f"{value}*.json")]
        if not matches:
            raise SessionStoreError(tr("未找到会话：{0}", session_id))
        if len(matches) > 1:
            raise SessionStoreError(tr("会话 ID 前缀不唯一：{0}", session_id))
        return matches[0]

    def _path_for(self, session_id: str) -> Path:
        return self._directory / f"{session_id}.json"
