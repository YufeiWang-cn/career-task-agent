"""离线检查网页正文与联网搜索的提交边界、协作中断和后台清理。"""

import json
import threading
import unittest
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.models import ToolCallRequest
from deepseek_agent.tool_execution import ToolExecutionStatus, ToolExecutor
from deepseek_agent.tools import (
    ReadWebPageTool,
    TavilyExtractClient,
    TavilySearchClient,
    ToolExecutionContext,
    ToolExecutionError,
    ToolRegistry,
    WebSearchTool,
)


class BlockedRequest:
    """在传输层等待放行，退出场景前回收所有模拟线程。"""

    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.workers = []

    def __call__(self, body, headers, timeout_seconds):
        self.workers.append(threading.current_thread())
        self.started.set()
        if not self.release.wait(10):
            raise AssertionError("模拟请求未被放行")
        return b'{"results":[]}'

    @contextmanager
    def pending(self, execute, *args, **kwargs):
        try:
            with ThreadPoolExecutor(max_workers=1) as caller:
                result = caller.submit(execute, *args, **kwargs)
                try:
                    if not self.started.wait(5):
                        raise AssertionError("模拟请求没有进入传输层")
                    yield result
                finally:
                    self.release.set()
        finally:
            for worker in self.workers:
                worker.join(timeout=5)
                if worker.is_alive():
                    raise AssertionError("模拟网络线程未退出")


class WebRequestTests(unittest.TestCase):
    def setUp(self):
        self.transport = BlockedRequest()
        self.page = ReadWebPageTool(
            "offline",
            client=TavilyExtractClient("offline", transport=self.transport),
            auto_pages_per_turn=2,
        )
        self.search = WebSearchTool(
            "offline", client=TavilySearchClient("offline", transport=self.transport)
        )
        self.pages = {
            "urls": ["https://one.example.org/", "https://two.example.org/"],
            "question": "核对",
        }
        self.other = {"urls": ["https://other.example.org/"], "question": "核对"}

    def test_deadline_before_dispatch_does_not_consume_pages_or_remember_urls(self):
        ticks = iter([0.0, 1.0])
        context = ToolExecutionContext(deadline=1, clock=lambda: next(ticks, 1.0))
        with self.assertRaisesRegex(ToolExecutionError, "超过执行期限") as caught:
            self.page.execute_with_context(self.pages, context)
        self.assertFalse(caught.exception.side_effect_possible)
        self.assertEqual(self.transport.workers, [])
        self.assertFalse(self.page.requires_confirmation_for(self.pages))
        self.assertFalse(self.page.requires_confirmation_for(self.other))

    def test_stop_keeps_batch_usage_but_ignores_late_page_results(self):
        executor = ToolExecutor(ToolRegistry([self.page]), Mock())
        request = ToolCallRequest("read", "read_web_page", json.dumps(self.pages))
        stop = threading.Event()
        with (
            patch.object(self.page, "_normalize_response") as normalize,
            self.transport.pending(executor.execute, request, should_cancel=stop.is_set) as result,
        ):
            stop.set()
            record = result.result(timeout=2)
            self.assertEqual(record.status, ToolExecutionStatus.RESULT_UNKNOWN)
            self.assertIn("已取消", record.model_result)
            self.assertIn("额度", record.model_result)
            self.assertTrue(self.page.requires_confirmation_for(self.pages))
            detail = json.loads(self.page.confirmation_arguments_for(self.pages, "{}"))
            self.assertIn("已提交读取", detail["confirmation_reason"])
            self.assertTrue(self.page.requires_confirmation_for(self.other))
            self.page.begin_turn()
        normalize.assert_not_called()
        self.assertEqual(len(self.transport.workers), 1)
        self.assertFalse(self.page.requires_confirmation_for(self.pages))

    def test_deadline_stops_waiting_for_a_submitted_page(self):
        expired = threading.Event()
        context = ToolExecutionContext(deadline=5, clock=lambda: 5 if expired.is_set() else 0)
        with self.transport.pending(self.page.execute_with_context, self.pages, context) as result:
            expired.set()
            with self.assertRaisesRegex(ToolExecutionError, "超过执行期限") as caught:
                result.result(timeout=2)
            self.assertTrue(caught.exception.side_effect_possible)
        self.assertTrue(self.page.requires_confirmation_for(self.pages))

    def test_capacity_is_held_until_transport_returns_and_reserved_for_a_whole_batch(self):
        stop = threading.Event()
        context = ToolExecutionContext(should_cancel=stop.is_set)
        two = {"query": "面试", "international_query": "interview", "scope": "balanced"}
        one = {"query": "实习", "scope": "domestic"}
        with (
            patch("deepseek_agent.tools.web_requests._SLOTS", threading.BoundedSemaphore(2)),
            patch.object(self.search, "_search_scope", return_value={"results": []}) as sent,
        ):
            with self.transport.pending(self.page.execute_with_context, self.pages, context) as result:
                stop.set()
                with self.assertRaisesRegex(ToolExecutionError, "已取消"):
                    result.result(timeout=2)
                self.page.begin_turn()
                with self.assertRaisesRegex(ToolExecutionError, "本次未提交") as caught:
                    self.search.execute(two)
                self.assertFalse(caught.exception.side_effect_possible)
                sent.assert_not_called()
                self.assertFalse(self.search.requires_confirmation_for(two))
                self.search.execute(one)
                sent.assert_called_once()
            self.search.begin_turn()
            self.search.execute(two)
            self.assertEqual(sent.call_count, 3)

    def test_worker_start_failure_returns_capacity_without_sending_or_charging(self):
        slots = threading.BoundedSemaphore(1)
        with (
            patch("deepseek_agent.tools.web_requests._SLOTS", slots),
            patch.object(ThreadPoolExecutor, "submit", side_effect=RuntimeError("worker unavailable")),
        ):
            with self.assertRaisesRegex(ToolExecutionError, "未能提交") as caught:
                self.page.execute(self.pages)
        self.assertFalse(caught.exception.side_effect_possible)
        self.assertEqual(self.transport.workers, [])
        self.assertFalse(self.page.requires_confirmation_for(self.pages))
        self.assertTrue(slots.acquire(blocking=False))
        slots.release()

    def test_second_submission_failure_cannot_send_a_leftover_queued_request(self):
        pending = []
        first = Future()
        first.set_result({"results": []})

        def submit(fn, *args, **kwargs):
            pending.append(lambda: fn(*args, **kwargs))
            if len(pending) == 1:
                return first
            raise RuntimeError("thread unavailable after enqueue")

        args = {"query": "岗位", "international_query": "jobs", "scope": "balanced"}
        with (
            patch.object(ThreadPoolExecutor, "submit", side_effect=submit),
            patch.object(self.search, "_search_scope", return_value={}) as send,
        ):
            with self.assertRaisesRegex(ToolExecutionError, "额度") as caught:
                self.search.execute(args)
            self.assertTrue(caught.exception.side_effect_possible)
            # 第二项可能已入队。模拟第一条线程随后取走它，不能再次发送。
            with self.assertRaises(CancelledError):
                pending[1]()
            send.assert_not_called()
        self.assertFalse(self.search.requires_confirmation_for({"query": "面试", "scope": "domestic"}))
        self.assertTrue(self.search.requires_confirmation_for(args))

    def test_stop_does_not_wait_for_a_single_blocked_search(self):
        args = {"query": "面试", "scope": "domestic"}
        stop = threading.Event()
        context = ToolExecutionContext(should_cancel=stop.is_set)
        with self.transport.pending(self.search.execute_with_context, args, context) as result:
            stop.set()
            with self.assertRaisesRegex(ToolExecutionError, "已取消") as caught:
                result.result(timeout=2)
            self.assertTrue(caught.exception.side_effect_possible)
        self.assertEqual(len(self.transport.workers), 1)
        self.assertTrue(self.search.requires_confirmation_for(args))
