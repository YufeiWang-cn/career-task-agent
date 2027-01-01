"""验证运行日志记录、参数脱敏和崩溃恢复扫描。"""

import json
import logging
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.journal import RunJournal, RunJournalError
from deepseek_agent.planning import TaskPlan
from deepseek_agent.runtime import RunStatus, TurnOutcome, TurnRuntimeState
from deepseek_agent.runtime.recording import RunRecorder
from deepseek_agent.tool_execution import (
    ToolExecutionRecord,
    ToolExecutionStart,
    ToolExecutionStatus,
)
from deepseek_agent.tools import ToolEffect


class RunJournalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        self.journal = RunJournal(
            self.directory,
            run_id="run_test",
            durable=False,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_old_run_files_are_pruned_to_retention_limit(self) -> None:
        """目录只保留最新一批运行日志，启动扫描成本有界。"""
        import os

        from deepseek_agent import journal as journal_module

        for index in range(5):
            path = self.directory / f"run_old_{index}.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            # 依次变旧，run_old_0 最旧。
            os.utime(path, (1_000_000_000 + index, 1_000_000_000 + index))

        with patch.object(journal_module, "MAX_RETAINED_RUN_FILES", 3):
            journal_module.RunJournal(self.directory, durable=False)

        remaining = sorted(path.name for path in self.directory.glob("run_old_*.jsonl"))
        self.assertEqual(remaining, ["run_old_2.jsonl", "run_old_3.jsonl", "run_old_4.jsonl"])

    @staticmethod
    def start() -> ToolExecutionStart:
        return ToolExecutionStart(
            call_id="call_write",
            tool_name="write_text_file",
            raw_arguments=(
                '{"path":"secret.txt","content":"TOP-SECRET-CONTENT"}'
            ),
            arguments={
                "path": "secret.txt",
                "content": "TOP-SECRET-CONTENT",
            },
            effect=ToolEffect.IRREVERSIBLE_WRITE,
            retryable=False,
            idempotent=False,
            supports_rollback=False,
            timeout_seconds=None,
        )

    def test_tool_arguments_are_summarized_without_values(self) -> None:
        self.journal.record_tool_started("turn_test", self.start())

        content = self.journal.path.read_text(encoding="utf-8")
        event = json.loads(content)

        self.assertNotIn("TOP-SECRET-CONTENT", content)
        self.assertNotIn("secret.txt", content)
        self.assertEqual(event["arguments"]["keys"], ["content", "path"])
        self.assertEqual(len(event["arguments"]["sha256"]), 64)
        self.assertTrue(event["timestamp"].endswith("+08:00"))

    def test_unfinished_tool_is_reported_as_recovery_issue(self) -> None:
        self.journal.record_tool_started("turn_test", self.start())

        restarted = RunJournal(
            self.directory,
            run_id="run_restarted",
            durable=False,
        )
        issues = restarted.find_recovery_issues()

        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].run_id, "run_test")
        self.assertEqual(issues[0].turn_id, "turn_test")
        self.assertEqual(issues[0].call_id, "call_write")
        self.assertIn("不要直接自动重试", issues[0].message)

    @staticmethod
    def finished(start: ToolExecutionStart) -> ToolExecutionRecord:
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        return ToolExecutionRecord(
            call_id=start.call_id, tool_name=start.tool_name,
            raw_arguments=start.raw_arguments, arguments=start.arguments,
            status=ToolExecutionStatus.SUCCEEDED, effect=start.effect, model_result="写入成功",
            started_at=now, finished_at=now, confirmation_requested=True,
            confirmation_granted=True, retryable=False, idempotent=False,
            supports_rollback=False, timeout_seconds=None, execution_started=True,
        )

    def test_recorder_requires_durable_entries_for_writes_only(self) -> None:
        logger = logging.getLogger(__name__)
        recorder = RunRecorder(self.journal, logger)
        write = self.start()
        read = replace(write, effect=ToolEffect.READ_ONLY)
        with (
            patch.object(self.journal, "record_tool_started", side_effect=RunJournalError),
            patch.object(self.journal, "record_tool_finished", side_effect=RunJournalError),
        ):
            with self.assertRaises(RunJournalError):
                recorder.start_tool("turn", write)
            with self.assertRaises(RunJournalError):
                recorder.finish_tool("turn", self.finished(write))
            unknown = replace(self.finished(write), status=ToolExecutionStatus.RESULT_UNKNOWN)
            with self.assertRaises(RunJournalError):
                recorder.finish_tool("turn", unknown)
            with self.assertLogs(logger, level="WARNING") as warnings:
                recorder.start_tool("turn", read)
                recorder.finish_tool("turn", self.finished(read))
            self.assertEqual(len(warnings.output), 2)

    def test_recorder_closes_turn_once_after_persistence_and_successful_append(self) -> None:
        logger = logging.getLogger(__name__)
        recorder = RunRecorder(self.journal, logger)
        turn = TurnRuntimeState(id="turn")
        turn.add_tool_record(self.finished(self.start()))
        outcome = TurnOutcome(RunStatus.CANCELLED, None, 1, 1, True)
        recorder.finish_turn(turn, outcome)
        self.assertFalse(turn.finish_recorded)
        self.assertFalse(self.journal.path.exists())
        turn.side_effects_saved = True
        with patch.object(self.journal, "record_turn_finished", side_effect=RunJournalError):
            with self.assertLogs(logger, level="WARNING"):
                recorder.finish_turn(turn, outcome)
        self.assertFalse(turn.finish_recorded)
        recorder.finish_turn(turn, outcome)
        recorder.finish_turn(turn, outcome)
        self.assertTrue(turn.finish_recorded)
        entries = self.journal.path.read_text("utf-8").splitlines()
        self.assertEqual([json.loads(line)["event"] for line in entries], ["turn_finished"])

    def test_finished_tool_stays_pending_until_turn_is_saved(self) -> None:
        start = self.start()
        self.journal.record_tool_started("turn_test", start)
        self.journal.record_tool_finished("turn_test", self.finished(start))

        issues = self.journal.find_recovery_issues()
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].tool_status, "succeeded")

        self.journal.record_turn_finished(
            "turn_test",
            status="completed",
            steps_completed=2,
            tool_calls_completed=1,
            history_preserved=True,
            error_present=False,
        )

        self.assertEqual(self.journal.find_recovery_issues(), ())

    def test_truncated_last_line_does_not_break_recovery_scan(self) -> None:
        self.journal.path.write_text(
            '{"event":"tool_started","run_id":"broken"',
            encoding="utf-8",
        )

        self.assertEqual(self.journal.find_recovery_issues(), ())

    def test_plan_updates_log_identity_and_counts_without_step_text(self) -> None:
        plan = TaskPlan.create(
            [
                {"step": "读取机密项目说明", "status": "completed"},
                {"step": "等待用户提供密钥", "status": "waiting_user"},
            ]
        ).with_revision(3)

        self.journal.record_plan_updated("turn_test", plan)

        content = self.journal.path.read_text(encoding="utf-8")
        event = json.loads(content)
        self.assertNotIn("读取机密项目说明", content)
        self.assertNotIn("等待用户提供密钥", content)
        self.assertEqual(event["event"], "plan_updated")
        self.assertEqual(event["plan_id"], plan.id)
        self.assertEqual(event["scope"], "entire_plan")
        self.assertEqual(event["revision"], 3)
        self.assertEqual(event["completed"], 1)
        self.assertTrue(event["waiting_user"])
        self.assertEqual(event["status_counts"]["waiting_user"], 1)


if __name__ == "__main__":
    unittest.main()
