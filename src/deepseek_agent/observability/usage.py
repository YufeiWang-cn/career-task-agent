"""按本机日期和模型汇总供应商用量，不保存单次请求或工作区信息。"""

from __future__ import annotations

import sqlite3
from collections import deque
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import Condition, Lock
from time import monotonic
from typing import TYPE_CHECKING, Any
from weakref import WeakValueDictionary

if TYPE_CHECKING:
    from ..models.base import UsageUpdate


@dataclass(frozen=True, slots=True)
class UsageRow:
    """日汇总或周汇总，周汇总的 day 为该周周一。"""

    day: date
    model: str
    calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int


# SQLite 对溢出的整数加法会返回 REAL。拒绝整个更新，避免悄悄损失精度。
_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_usage (
    day TEXT NOT NULL,
    model TEXT NOT NULL,
    calls INTEGER NOT NULL CHECK (typeof(calls) = 'integer'),
    input_tokens INTEGER NOT NULL CHECK (typeof(input_tokens) = 'integer'),
    output_tokens INTEGER NOT NULL CHECK (typeof(output_tokens) = 'integer'),
    total_tokens INTEGER NOT NULL CHECK (typeof(total_tokens) = 'integer'),
    PRIMARY KEY (day, model)
) WITHOUT ROWID
"""

_RECORD = """
INSERT INTO daily_usage (day, model, calls, input_tokens, output_tokens, total_tokens)
VALUES (?, ?, 1, ?, ?, ?)
ON CONFLICT(day, model) DO UPDATE SET
    calls = calls + 1,
    input_tokens = input_tokens + excluded.input_tokens,
    output_tokens = output_tokens + excluded.output_tokens,
    total_tokens = total_tokens + excluded.total_tokens
"""


_WRITE_STALL_TIMEOUT = 1.5


class _WriterQueue:
    """按入队顺序写同一个数据库，后来的写入不能插队或延长前面请求的等待。"""

    def __init__(self) -> None:
        self._changed = Condition()
        self._pending: deque[object] = deque()
        self._last_commit = monotonic()

    @contextmanager
    def write(self) -> Iterator[None]:
        ticket = object()
        committed = False
        try:
            with self._changed:
                arrived = monotonic()
                self._pending.append(ticket)
                while self._pending[0] is not ticket:
                    # 仅已完成的事务算进展。外部锁导致的连续失败不能重置超时。
                    deadline = max(arrived, self._last_commit) + _WRITE_STALL_TIMEOUT
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise sqlite3.OperationalError("Timed out waiting for a usage writer")
                    self._changed.wait(remaining)
            # 连接、提交和关闭期间允许其他写入者排队和超时退出。
            yield
            committed = True
        finally:
            with self._changed:
                if ticket in self._pending:
                    self._pending.remove(ticket)
                if committed:
                    self._last_commit = monotonic()
                self._changed.notify_all()


# 多个工作台可以各自创建 UsageStore。最后一个写入者退出后释放队列和路径。
_writers: WeakValueDictionary[Path, _WriterQueue] = WeakValueDictionary()
_writers_guard = Lock()


def _writer_for(path: Path) -> _WriterQueue:
    key = path.resolve()
    with _writers_guard:
        writer = _writers.get(key)
        if writer is None:
            writer = _writers[key] = _WriterQueue()
        return writer


def _iso_day(value: date) -> str:
    # datetime 是 date 的子类，但带时间的字符串会破坏按日聚合与闭区间比较。
    if type(value) is not date:
        raise ValueError("Expected a calendar date")
    return value.isoformat()


class UsageStore:
    """传入当前系统用户的应用数据目录。每次操作独立连接，可跨线程共享。"""

    def __init__(self, directory: Path) -> None:
        self.path = directory / "usage.sqlite3"

    def record(self, model: str, usage: UsageUpdate, *, day: date | None = None) -> None:
        """只接收供应商实际报告的用量，保留其独立返回的总数。"""
        key = _iso_day(date.today() if day is None else day)
        name = model.strip()
        if not name or not name.isprintable():
            raise ValueError("Expected a model name")
        counts = (usage.input_tokens, usage.output_tokens, usage.total_tokens)
        if any(type(n) is not int or not 0 <= n < 2**63 for n in counts):
            raise ValueError("Expected non-negative integer token counts")
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # 先排队再连接，提交或回滚并关闭连接后才轮到下一位。跨进程竞争仍由 SQLite 处理。
        with (
            _writer_for(self.path).write(),
            closing(sqlite3.connect(self.path, timeout=0.3)) as db,
            db,
        ):
            db.execute("BEGIN IMMEDIATE")
            db.execute(_SCHEMA)
            db.execute(_RECORD, (key, name, *counts))

    def _read(self, sql: str, params: tuple[str, ...] = ()) -> list[tuple[Any, ...]]:
        if not self.path.exists():
            return []
        uri = self.path.absolute().as_uri() + "?mode=ro"
        # 界面读取遇到独占锁立即返回错误，由调用方决定何时刷新。
        with closing(sqlite3.connect(uri, uri=True, timeout=0)) as db:
            # 首次写入的事务提交前，其他窗口可能已能看到数据库文件。
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='daily_usage'").fetchone():
                return []
            return db.execute(sql, params).fetchall()

    def query(
        self, start: date, end: date, *, weekly: bool = False, model: str | None = None,
    ) -> list[UsageRow]:
        """仅汇总闭区间内的记录。首尾不完整的周仍以所在周的周一标识。"""
        params = (_iso_day(start), _iso_day(end))
        # 从六天前向后寻找首个周一，周日和周一本身也归入正确的周。
        bucket = "date(day, '-6 days', 'weekday 1')" if weekly else "day"
        model_filter = "" if model is None else "AND model = ?"
        rows = self._read(
            f"""
            SELECT {bucket} AS period, model, SUM(calls), SUM(input_tokens),
                   SUM(output_tokens), SUM(total_tokens)
            FROM daily_usage WHERE day BETWEEN ? AND ? {model_filter}
            GROUP BY period, model ORDER BY period, model
            """,
            params if model is None else (*params, model.strip()),
        )
        return [UsageRow(date.fromisoformat(day), *values) for day, *values in rows]

    def models(self) -> list[str]:
        return [row[0] for row in self._read("SELECT DISTINCT model FROM daily_usage ORDER BY model")]
