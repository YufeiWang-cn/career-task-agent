"""本地用量汇总只访问临时目录，不发起模型请求。"""

import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from contextlib import closing
from datetime import date, datetime
from functools import partial
from pathlib import Path
from threading import Barrier, Event
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.models.base import UsageUpdate
from deepseek_agent.observability import usage as usage_module
from deepseek_agent.observability.usage import UsageRow, UsageStore


class UsageStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "个人 #1 100%"
        self.store = UsageStore(self.directory)
        self.day = date(2026, 12, 31)
        self.usage = UsageUpdate(11, 3, 14)

    def test_reads_do_not_create_database_or_directory(self):
        self.assertEqual(self.store.models(), [])
        self.assertEqual(self.store.query(date.min, date.max), [])
        self.assertEqual(self.store.query(self.day, self.day, weekly=True), [])
        self.assertFalse(self.directory.exists())
        self.directory.mkdir()
        self.assertEqual(self.store.models(), [])
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_default_date_follows_local_calendar(self):
        before = date.today()
        self.store.record("a", self.usage)
        after = date.today()
        rows = self.store.query(before, after)
        self.assertEqual(len(rows), 1)
        self.assertIn(rows[0].day, {before, after})
        self.assertEqual(rows[0], UsageRow(rows[0].day, "a", 1, 11, 3, 14))

    def test_aggregate_across_instances_preserving_reported_total_and_zero_usage(self):
        self.store.record("b", UsageUpdate(0, 0, 0), day=self.day)
        self.store.record("a", self.usage, day=self.day)
        other_workspace = UsageStore(self.directory)
        other_workspace.record("a", UsageUpdate(10, 5, 17), day=self.day)
        self.assertEqual(self.store.models(), ["a", "b"])
        self.assertEqual(
            self.store.query(self.day, self.day),
            [UsageRow(self.day, "a", 2, 21, 8, 31), UsageRow(self.day, "b", 1, 0, 0, 0)],
        )
        self.assertEqual(UsageStore(self.directory.parent / "other-user").models(), [])

    def test_week_starts_monday_clips_both_edges_and_crosses_year(self):
        first_monday = date(2026, 12, 28)
        sunday = date(2027, 1, 3)
        next_monday = date(2027, 1, 4)
        for day in (first_monday, self.day, sunday, next_monday, date(2027, 1, 5)):
            self.store.record("a", self.usage, day=day)
        self.store.record("b", self.usage, day=sunday)
        self.assertEqual(
            self.store.query(self.day, next_monday, weekly=True),
            [
                UsageRow(first_monday, "a", 2, 22, 6, 28),
                UsageRow(first_monday, "b", 1, 11, 3, 14),
                UsageRow(next_monday, "a", 1, 11, 3, 14),
            ],
        )
        self.assertEqual(
            self.store.query(self.day, next_monday, weekly=True, model="b"),
            [UsageRow(first_monday, "b", 1, 11, 3, 14)],
        )
        self.assertEqual(self.store.query(next_monday, sunday), [])
        self.assertEqual(self.store.query(sunday, sunday, model="missing"), [])

    def test_daily_results_are_ordered_and_model_is_a_bound_parameter(self):
        leap_day = date(2024, 2, 29)
        self.store.record("a", self.usage, day=self.day)
        self.store.record("a", self.usage, day=leap_day)
        self.assertEqual(
            self.store.query(leap_day, self.day, model="a"),
            [UsageRow(leap_day, "a", 1, 11, 3, 14), UsageRow(self.day, "a", 1, 11, 3, 14)],
        )
        self.assertEqual(self.store.query(leap_day, self.day, model="' OR 1=1 --"), [])

    def test_keeps_only_daily_aggregate_columns(self):
        for _ in range(3):
            self.store.record("a", self.usage, day=self.day)
        with closing(sqlite3.connect(self.store.path)) as db:
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            self.assertEqual(tables, [("daily_usage",)])
            result = db.execute("SELECT * FROM daily_usage")
            self.assertEqual(
                [column[0] for column in result.description],
                ["day", "model", "calls", "input_tokens", "output_tokens", "total_tokens"],
            )
            self.assertEqual(result.fetchall(), [(self.day.isoformat(), "a", 3, 33, 9, 42)])

    def test_concurrent_first_writes_are_atomic_and_visible_on_reopen(self):
        workers = 6
        start = Barrier(workers, timeout=10)

        def append(index):
            store = self.store if index % 2 else UsageStore(self.directory)
            start.wait()
            for _ in range(4):
                store.record("a", self.usage, day=self.day)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(append, range(workers)))
        calls = workers * 4
        self.assertEqual(
            UsageStore(self.directory).query(self.day, self.day),
            [UsageRow(self.day, "a", calls, 11 * calls, 3 * calls, 14 * calls)],
        )

    def test_slow_commits_keep_queued_writes_while_the_database_makes_progress(self):
        workers = 6
        start = Barrier(workers, timeout=10)

        class SlowCommit(sqlite3.Connection):
            def __exit__(self, *exc):
                if self.in_transaction:
                    # 前五次提交总耗时超过旧的 1.5 秒排队期限，每次写入均有进展。
                    time.sleep(0.36)
                return super().__exit__(*exc)

        def append():
            store = UsageStore(self.directory)
            start.wait()
            store.record("a", self.usage, day=self.day)

        connect = partial(sqlite3.connect, factory=SlowCommit)
        with patch.object(sqlite3, "connect", connect), ThreadPoolExecutor(workers) as pool:
            tasks = [pool.submit(append) for _ in range(workers)]
            for task in tasks:
                task.result(timeout=10)
        self.assertEqual(
            UsageStore(self.directory).query(self.day, self.day),
            [UsageRow(self.day, "a", workers, 66, 18, 84)],
        )

    def test_timed_out_writer_leaves_queue_without_blocking_or_replaying_usage(self):
        queue = usage_module._writer_for(self.store.path)
        with patch.object(usage_module, "_WRITE_STALL_TIMEOUT", 0.1):
            with queue.write(), self.assertRaisesRegex(sqlite3.OperationalError, "usage writer"):
                self.store.record("a", self.usage, day=self.day)
            self.assertFalse(self.store.path.exists())
            self.store.record("a", self.usage, day=self.day)
        self.assertEqual(
            self.store.query(self.day, self.day), [UsageRow(self.day, "a", 1, 11, 3, 14)],
        )

    def test_slow_first_commit_serializes_only_writers_to_the_same_database(self):
        started, queued, release = Event(), Event(), Event()

        class SlowFirstCommit(sqlite3.Connection):
            def __exit__(self, *exc):
                if self.in_transaction and not started.is_set():
                    started.set()
                    if not release.wait(10):
                        raise TimeoutError("First transaction was never released")
                return super().__exit__(*exc)

        def append():
            queued.set()
            UsageStore(self.directory).record("a", self.usage, day=self.day)

        connect = partial(sqlite3.connect, factory=SlowFirstCommit)
        with patch.object(sqlite3, "connect", connect), ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.store.record, "a", self.usage, day=self.day)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(self.store.models(), [])
                other = UsageStore(self.directory.parent / "other-user")
                other.record("b", self.usage, day=self.day)
                self.assertEqual(other.models(), ["b"])
                second = pool.submit(append)
                self.assertTrue(queued.wait(5))
                # 超过 SQLite 自身的忙等待时间，第二个实例应仍在排队。
                with self.assertRaises(FutureTimeout):
                    second.result(timeout=0.55)
            finally:
                release.set()
            first.result(timeout=5)
            second.result(timeout=5)
        self.assertEqual(
            self.store.query(self.day, self.day), [UsageRow(self.day, "a", 2, 22, 6, 28)],
        )

    def test_external_lock_failure_releases_writer_without_replaying_usage(self):
        self.store.record("a", self.usage, day=self.day)
        with closing(sqlite3.connect(self.store.path)) as external:
            external.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError):
                UsageStore(self.directory).record("a", self.usage, day=self.day)
            self.assertEqual(self.store.models(), ["a"])
        self.store.record("a", self.usage, day=self.day)
        self.assertEqual(
            self.store.query(self.day, self.day), [UsageRow(self.day, "a", 2, 22, 6, 28)],
        )

    def test_read_during_initial_setup_keeps_database_untouched(self):
        self.directory.mkdir()
        self.store.path.touch()
        self.assertEqual(self.store.query(self.day, self.day), [])
        self.assertEqual(self.store.path.stat().st_size, 0)
        self.store.record("a", self.usage)
        self.assertEqual(self.store.models(), ["a"])

    def test_invalid_input_rejected_before_storage(self):
        for values in ((True, 0, 1), (0, -1, 0), (0, 0, 1.5), (0, 0, 2**63)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.store.record("a", UsageUpdate(*values))
        for name in ("", "  ", "a\nb"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.store.record(name, self.usage)
        with self.assertRaises(ValueError):
            self.store.record("a", self.usage, day=datetime(2026, 1, 1))
        self.assertFalse(self.directory.exists())

    def test_overflow_rolls_back_entire_increment(self):
        limit = 2**63 - 1
        self.store.record("a", UsageUpdate(0, limit, limit), day=self.day)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.record("a", self.usage, day=self.day)
        self.assertEqual(
            self.store.query(self.day, self.day),
            [UsageRow(self.day, "a", 1, 0, limit, limit)],
        )

    def test_corrupt_database_errors_propagate_without_replacing_data(self):
        self.directory.mkdir()
        data = b"unreadable database" * 10
        self.store.path.write_bytes(data)
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.models()
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.record("a", self.usage)
        self.assertEqual(self.store.path.read_bytes(), data)
