"""联网工具共用的请求调度，只有调用线程负责确认、记账和处理结果。"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, CancelledError, Future, ThreadPoolExecutor, wait
from threading import BoundedSemaphore, Event
from typing import Protocol

from ..i18n import tr
from .base import JsonObject, ToolExecutionContext, ToolExecutionError


_POLL_SECONDS = 0.1
# 同一进程最多容纳两批双路搜索，限制连续中断后积压的网络请求。
_SLOTS = BoundedSemaphore(4)


class _Request(Protocol):
    def __call__(self, *, timeout_seconds: float) -> JsonObject: ...


class WebRequestBatch:
    """一次调用最多提交两路请求。中断只结束等待，仍在传输的请求继续占用名额。"""

    def __init__(
        self,
        context: ToolExecutionContext,
        operation: str,
        timeout_seconds: float,
        *,
        size: int = 1,
    ) -> None:
        self._context = context
        self._operation = operation
        self._timeout = timeout_seconds
        self._size = size
        self._submitted = 0
        self._slots = _SLOTS
        self._pool = ThreadPoolExecutor(max_workers=size, thread_name_prefix="web-request")

    def __enter__(self) -> WebRequestBatch:
        self.check()
        # 先为整批预留名额，避免只发出一路才发现容量不足。
        for reserved in range(self._size):
            if not self._slots.acquire(blocking=False):
                if reserved:
                    self._slots.release(reserved)
                raise ToolExecutionError(tr("仍有联网请求正在处理，本次未提交，请稍后再试。"))
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self._pool.shutdown(wait=False, cancel_futures=True)
        finally:
            if self._submitted < self._size:
                self._slots.release(self._size - self._submitted)

    def _interrupted(self, message: str) -> ToolExecutionError:
        if self._submitted:
            message += tr("已提交的请求可能消耗服务额度，请先核对用量。")
        return ToolExecutionError(message, side_effect_possible=bool(self._submitted))

    def check(self) -> float | None:
        """检查取消和截止时间，返回当前剩余秒数。"""
        deadline = self._context.deadline
        remaining = None if deadline is None else deadline - self._context.clock()
        if remaining is not None and remaining <= 0:
            raise self._interrupted(tr("{0}超过执行期限。", self._operation))
        if self._context.cancellation_requested:
            raise self._interrupted(tr("{0}已取消。", self._operation))
        return remaining

    def submit(self, request: _Request) -> Future[JsonObject]:
        if self._submitted >= self._size:
            raise RuntimeError(tr("联网请求超过本批预留数量。"))
        remaining = self.check()
        timeout = self._timeout if remaining is None else min(self._timeout, remaining)
        # 线程池可能先入队再启动线程。提交失败时，其他线程即使取出该项也不能外发。
        ready = Event()
        accepted = False

        def send() -> JsonObject:
            ready.wait()
            if not accepted:
                raise CancelledError()
            return request(timeout_seconds=timeout)

        try:
            future = self._pool.submit(send)
            self._submitted += 1
            slots = self._slots
            future.add_done_callback(lambda _: slots.release())
            accepted = True
            return future
        except RuntimeError as error:
            raise self._interrupted(tr("{0}未能提交请求。", self._operation)) from error
        finally:
            ready.set()

    def completed(self, futures: Iterable[Future[JsonObject]]) -> Iterator[Future[JsonObject]]:
        pending = set(futures)
        while pending:
            remaining = self.check()
            timeout = None
            if remaining is not None:
                timeout = min(_POLL_SECONDS, remaining)
            elif self._context.should_cancel is not None:
                timeout = _POLL_SECONDS
            done, pending = wait(pending, timeout=timeout, return_when=FIRST_COMPLETED)
            for future in done:
                # 在调用方处理单路网络故障之前中断整批，避免把停止误报为部分失败。
                self.check()
                yield future

    def result(self, future: Future[JsonObject]) -> JsonObject:
        return next(self.completed([future])).result()
