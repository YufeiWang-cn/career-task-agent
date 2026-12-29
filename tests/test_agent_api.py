"""验证 Agent 公共接口、轮次状态和事务式会话操作。"""

import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path
from _session_test_support import during_session_write

add_src_to_path()

from deepseek_agent import (
    Agent,
    AgentCancelledError,
    AgentEventType,
    RunStatus,
    ToolEffect,
    ToolExecutionStatus,
)
from deepseek_agent.config import Settings
from deepseek_agent.conversation import Message
from deepseek_agent.journal import RunJournal
from deepseek_agent.memory import (
    JsonProjectStore,
    JsonSessionStore,
    SessionConflictError,
    SessionListChangedError,
    SessionStoreError,
)
from deepseek_agent.models import StreamEvent, TextDelta, ToolCallRequest, UsageUpdate
from deepseek_agent.planning import TaskPlan
from deepseek_agent.reliability import (
    ModelBudget, ModelBudgetExceeded, RetryableModelError, RetryPolicy,
)
from deepseek_agent.runtime.tool_history import ToolHistory
from deepseek_agent.tools import ToolRegistry, WriteTextFileTool
from deepseek_agent.workspace import WorkspaceGuard


class CallbackModel:
    model_name = "callback-model"
    available_models = ("callback-model", "alternate-model")

    def __init__(self, events: list[list[StreamEvent]]) -> None:
        self._events = events
        self.calls: list[list[Message]] = []

    def stream(self, messages, tools):
        self.calls.append(list(messages))
        return iter(self._events.pop(0))

    def select_model(self, model_name: str) -> None:
        if model_name not in self.available_models:
            raise ValueError("unsupported model")
        self.model_name = model_name


class AllowAllConfirmer:
    @staticmethod
    def confirm(_tool, _arguments: str) -> bool:
        return True


class RecordingRegistry(ToolRegistry):
    def __init__(self) -> None:
        super().__init__()
        self.begin_turn_calls = 0

    def begin_turn(self) -> None:
        self.begin_turn_calls += 1
        super().begin_turn()


class FailingAfterToolModel:
    model_name = "callback-model"
    available_models = ("callback-model",)

    def __init__(self, request: ToolCallRequest) -> None:
        self._request = request
        self._calls = 0

    def stream(self, messages, tools):
        self._calls += 1
        if self._calls == 1:
            return iter([self._request])
        raise RuntimeError("provider down")

    def select_model(self, model_name: str) -> None:
        return None


class AgentApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.store = JsonSessionStore(root / "data" / "sessions")
        self.project_store = JsonProjectStore(root / "data" / "projects.json")
        self.settings = Settings(
            api_key="test",
            base_url="https://example.invalid",
            model="callback-model",
            system_prompt="system",
            storage_root=root,
            workspace_root=root,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_chat_reports_streaming_text_through_callback(self) -> None:
        model = CallbackModel([[TextDelta("你"), TextDelta("好")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        parts: list[str] = []

        outcome = agent.chat("测试", on_text=parts.append)

        self.assertEqual(parts, ["你", "好"])
        self.assertEqual(agent.history()[-1]["content"], "你好")
        self.assertEqual(outcome.status, RunStatus.COMPLETED)
        self.assertTrue(outcome.succeeded)
        self.assertEqual(outcome.final_text, "你好")
        self.assertEqual(outcome.steps_completed, 1)
        self.assertEqual(outcome.tool_calls_completed, 0)
        self.assertTrue(outcome.history_preserved)
        self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(agent.run_status, RunStatus.COMPLETED)

    def test_each_chat_notifies_tools_of_a_new_turn(self) -> None:
        model = CallbackModel([[TextDelta("第一轮")], [TextDelta("第二轮")]])
        registry = RecordingRegistry()
        agent = Agent(
            self.settings,
            model=model,
            tools=registry,
            session_store=self.store,
        )

        agent.chat("第一条消息")
        agent.chat("第二条消息")

        self.assertEqual(registry.begin_turn_calls, 2)

    def test_chat_replaces_empty_model_response_with_visible_message(self) -> None:
        model = CallbackModel([[]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        parts: list[str] = []

        outcome = agent.chat("测试空响应", on_text=parts.append)

        self.assertEqual(parts, ["（模型未返回内容）"])
        self.assertEqual(outcome.final_text, "（模型未返回内容）")
        self.assertEqual(agent.history()[-1]["content"], "（模型未返回内容）")

    def test_chat_emits_structured_runtime_events(self) -> None:
        request = ToolCallRequest(
            id="call_event",
            name="calculator",
            arguments='{"expression":"2 + 3"}',
        )
        model = CallbackModel([[request], [TextDelta("结果是 5")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        events = []

        outcome = agent.chat("计算", on_event=events.append)

        self.assertEqual(
            [event.type for event in events],
            [
                AgentEventType.TURN_STARTED,
                AgentEventType.TOOL_CALL,
                AgentEventType.TOOL_RESULT,
                AgentEventType.TEXT_DELTA,
            ],
        )
        self.assertIs(events[1].tool_call, request)
        self.assertEqual(events[2].tool_result, "5")
        self.assertEqual(
            events[2].tool_record.status,
            ToolExecutionStatus.SUCCEEDED,
        )
        self.assertEqual(events[2].tool_record.effect, ToolEffect.READ_ONLY)
        self.assertEqual(events[3].content, "结果是 5")
        self.assertEqual(outcome.status, RunStatus.COMPLETED)
        self.assertEqual(outcome.steps_completed, 2)
        self.assertEqual(outcome.tool_calls_completed, 1)
        self.assertEqual(outcome.tool_records, (events[2].tool_record,))

    def test_model_can_be_switched_for_future_requests(self) -> None:
        model = CallbackModel([])
        agent = Agent(self.settings, model=model, session_store=self.store)

        self.assertEqual(agent.available_models, model.available_models)
        agent.select_model("alternate-model")

        self.assertEqual(agent.model_name, "alternate-model")

    def test_chat_reports_tool_call_and_result(self) -> None:
        request = ToolCallRequest(
            id="call_1",
            name="calculator",
            arguments='{"expression":"2 + 3"}',
        )
        model = CallbackModel([[request], [TextDelta("结果是 5")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        calls: list[str] = []
        results: list[str] = []

        agent.chat(
            "计算",
            on_tool_call=lambda value: calls.append(value.name),
            on_tool_result=lambda value, result, status: results.append(
                f"{value.name}:{result}:{status.value}"
            ),
        )

        self.assertEqual(calls, ["calculator"])
        self.assertEqual(results, ["calculator:5:succeeded"])

    def test_step_limit_is_not_reported_as_success(self) -> None:
        requests = [
            [
                ToolCallRequest(
                    id=f"call_{index}",
                    name="calculator",
                    arguments='{"expression":"2 + 3"}',
                )
            ]
            for index in range(5)
        ]
        model = CallbackModel(requests)
        agent = Agent(
            replace(
                self.settings,
                max_agent_steps=5,
                max_finalization_steps=0,
            ),
            model=model,
            session_store=self.store,
        )

        outcome = agent.chat("持续调用工具")

        self.assertEqual(outcome.status, RunStatus.STEP_LIMIT_REACHED)
        self.assertFalse(outcome.succeeded)
        self.assertEqual(outcome.steps_completed, 5)
        self.assertEqual(outcome.tool_calls_completed, 5)
        self.assertIn("最大执行步数", outcome.final_text)
        self.assertIs(agent.last_turn_outcome, outcome)

    def test_step_limit_event_error_does_not_rewrite_saved_tool_turn(self) -> None:
        journal = RunJournal(self.store.directory.parent / "runs")
        model = CallbackModel([
            [ToolCallRequest("calc", "calculator", '{"expression":"5+2"}')],
            [TextDelta("下一轮正常")],
        ])
        agent = Agent(
            replace(self.settings, max_agent_steps=1, max_finalization_steps=0),
            model=model, session_store=self.store, run_journal=journal,
        )
        observed = []

        def disconnected(event):
            if event.type is AgentEventType.TEXT_DELTA:
                observed.append((event.content, agent.run_status, agent.last_turn_outcome))
                raise BrokenPipeError("接收端已关闭")

        with self.assertRaisesRegex(BrokenPipeError, "接收端已关闭"):
            agent.chat("计算", on_event=disconnected)
        outcome = agent.last_turn_outcome
        self.assertEqual(outcome.status, RunStatus.STEP_LIMIT_REACHED)
        self.assertEqual(observed, [(outcome.final_text, outcome.status, outcome)])
        self.assertEqual(outcome.tool_records[0].model_result, "7")
        self.assertEqual(outcome.tool_calls_completed, 1)
        history = self.store.load(agent.session_id).messages[1:]
        self.assertEqual(history, agent.history())
        self.assertEqual([m["role"] for m in history], ["user", "assistant", "tool", "assistant"])
        self.assertEqual(history[-1]["content"], outcome.final_text)
        entries = [json.loads(line) for line in journal.path.read_text("utf-8").splitlines()]
        finished = [item["status"] for item in entries if item["event"] == "turn_finished"]
        self.assertEqual(finished, ["step_limit_reached"])
        self.assertEqual(agent.chat("继续").final_text, "下一轮正常")
        self.assertEqual(len(model.calls), 2)

    def test_finalization_does_not_execute_regular_tools(self) -> None:
        requests = [
            [
                ToolCallRequest(
                    id="regular_1",
                    name="calculator",
                    arguments='{"expression":"2 + 3"}',
                )
            ],
            [
                ToolCallRequest(
                    id="forbidden_finalization",
                    name="calculator",
                    arguments='{"expression":"4 + 5"}',
                )
            ],
        ]
        model = CallbackModel(requests)
        agent = Agent(
            replace(
                self.settings,
                max_agent_steps=1,
                max_finalization_steps=1,
            ),
            model=model,
            session_store=self.store,
        )

        outcome = agent.chat("持续调用普通工具")

        self.assertEqual(outcome.status, RunStatus.STEP_LIMIT_REACHED)
        self.assertEqual(outcome.steps_completed, 2)
        self.assertEqual(outcome.tool_calls_completed, 1)
        self.assertEqual(
            [record.call_id for record in outcome.tool_records],
            ["regular_1"],
        )

    def test_tool_result_is_recorded_before_callback_failure(self) -> None:
        request = ToolCallRequest(
            id="call_callback",
            name="calculator",
            arguments='{"expression":"2 + 3"}',
        )
        model = CallbackModel([[request]])
        agent = Agent(self.settings, model=model, session_store=self.store)

        def fail_after_tool(_request, _result: str, _status: object) -> None:
            raise RuntimeError("UI callback failed")

        with self.assertRaisesRegex(RuntimeError, "UI callback failed"):
            agent.chat("计算", on_tool_result=fail_after_tool)

        self.assertTrue(agent.last_turn_history_preserved)
        self.assertEqual(
            [message["role"] for message in agent.history()],
            ["user", "assistant", "tool", "assistant"],
        )
        self.assertEqual(agent.history()[2]["content"], "5")

    def test_cancelled_chat_rolls_back_incomplete_turn(self) -> None:
        model = CallbackModel([[TextDelta("部分"), TextDelta("回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        cancelled = False

        def collect(_content: str) -> None:
            nonlocal cancelled
            cancelled = True

        with self.assertRaises(AgentCancelledError):
            agent.chat(
                "会被停止",
                on_text=collect,
                should_cancel=lambda: cancelled,
            )

        self.assertEqual(agent.history(), [])
        self.assertEqual(agent.last_turn_outcome.status, RunStatus.CANCELLED)
        self.assertFalse(agent.last_turn_outcome.history_preserved)
        self.assertEqual(agent.last_turn_outcome.tool_calls_completed, 0)

    def test_stop_in_last_text_or_empty_reply_callback_rolls_back(self) -> None:
        for reply in ([TextDelta("只有一段")], []):
            with self.subTest(reply=reply):
                stop = threading.Event()
                model = CallbackModel([reply, [TextDelta("下一轮")]])
                agent = Agent(self.settings, model=model, session_store=self.store)
                previous = agent.history()
                with self.assertRaises(AgentCancelledError) as caught:
                    agent.chat("停止", on_text=lambda _: stop.set(), should_cancel=stop.is_set)
                self.assertEqual(caught.exception.outcome.status, RunStatus.CANCELLED)
                self.assertFalse(caught.exception.outcome.history_preserved)
                self.assertEqual(agent.history(), previous)
                self.assertEqual(agent.model_budget_snapshot["turn"]["used"], 1)
                self.assertEqual(agent.chat("重新开始").final_text, "下一轮")
                self.assertEqual(len(model.calls), 2)

    def test_stop_during_final_answer_keeps_only_completed_tool_and_summary(self) -> None:
        stop = threading.Event()
        model = CallbackModel([
            [ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')],
            [TextDelta("不应保存的结论")],
        ])
        agent = Agent(
            replace(self.settings, max_agent_steps=1, max_finalization_steps=1),
            model=model,
            session_store=self.store,
        )
        with self.assertRaises(AgentCancelledError) as caught:
            agent.chat("计算", on_text=lambda _: stop.set(), should_cancel=stop.is_set)
        outcome = caught.exception.outcome
        self.assertEqual(outcome.status, RunStatus.CANCELLED)
        self.assertEqual(outcome.steps_completed, 1)
        self.assertTrue(outcome.history_preserved)
        self.assertEqual(outcome.tool_calls_completed, 1)
        self.assertEqual(outcome.tool_records[0].model_result, "42")
        self.assertEqual(len(model.calls), 2)
        history = self.store.load(agent.session_id).messages[1:]
        self.assertEqual([m["role"] for m in history], ["user", "assistant", "tool", "assistant"])
        self.assertEqual(history[-1]["content"], outcome.final_text)
        self.assertNotIn("不应保存的结论", str(history))

    def test_stop_on_last_tool_result_wins_over_step_limit(self) -> None:
        stop = threading.Event()
        model = CallbackModel([[ToolCallRequest("calc", "calculator", '{"expression":"5+2"}')]])
        agent = Agent(
            replace(self.settings, max_agent_steps=1, max_finalization_steps=0),
            model=model,
            session_store=self.store,
        )
        with self.assertRaises(AgentCancelledError) as caught:
            agent.chat("计算", on_tool_result=lambda *_: stop.set(), should_cancel=stop.is_set)
        self.assertTrue(caught.exception.tool_records_preserved)
        self.assertEqual(caught.exception.outcome.status, RunStatus.CANCELLED)
        self.assertEqual(caught.exception.outcome.tool_calls_completed, 1)
        self.assertNotIn("最大执行步数", str(agent.history()))

    def test_cancelled_before_first_model_call_reports_zero_steps(self) -> None:
        model = CallbackModel([])
        agent = Agent(self.settings, model=model, session_store=self.store)

        with self.assertRaises(AgentCancelledError) as caught:
            agent.chat("立即停止", should_cancel=lambda: True)

        self.assertEqual(caught.exception.outcome.status, RunStatus.CANCELLED)
        self.assertEqual(caught.exception.outcome.steps_completed, 0)
        self.assertEqual(agent.history(), [])
        self.assertEqual(agent.run_status, RunStatus.CANCELLED)

    def test_cancel_after_file_write_preserves_tool_records(self) -> None:
        workspace = Path(self.temporary_directory.name) / "workspace"
        workspace.mkdir()
        first_path = workspace / "first.txt"
        second_path = workspace / "second.txt"
        requests = [
            ToolCallRequest(
                id="call_1",
                name="write_text_file",
                arguments='{"path":"first.txt","content":"已写入"}',
            ),
            ToolCallRequest(
                id="call_2",
                name="write_text_file",
                arguments='{"path":"second.txt","content":"不应写入"}',
            ),
        ]
        model = CallbackModel([requests])
        guard = WorkspaceGuard(workspace, max_file_size=1_000)
        agent = Agent(
            self.settings,
            model=model,
            tools=ToolRegistry([WriteTextFileTool(guard)]),
            session_store=self.store,
            confirmer=AllowAllConfirmer(),
        )

        with self.assertRaises(AgentCancelledError) as caught:
            agent.chat(
                "写入两个文件",
                should_cancel=first_path.exists,
            )

        self.assertTrue(caught.exception.tool_records_preserved)
        self.assertIs(caught.exception.outcome, agent.last_turn_outcome)
        self.assertEqual(
            caught.exception.outcome.status,
            RunStatus.CANCELLED,
        )
        self.assertEqual(caught.exception.outcome.tool_calls_completed, 1)
        self.assertEqual(first_path.read_text(encoding="utf-8"), "已写入")
        self.assertFalse(second_path.exists())
        history = agent.history()
        self.assertEqual(
            [message["role"] for message in history],
            ["user", "assistant", "tool", "tool", "assistant"],
        )
        results = {
            message["tool_call_id"]: message["content"]
            for message in history
            if message["role"] == "tool"
        }
        self.assertIn('"path": "first.txt"', results["call_1"])
        self.assertIn("未执行", results["call_2"])
        self.assertIn("记录已保留", history[-1]["content"])
        restored = self.store.latest()
        self.assertIsNotNone(restored)
        self.assertEqual(restored.messages[1:], history)

    def test_model_error_after_file_write_preserves_tool_records(self) -> None:
        workspace = Path(self.temporary_directory.name) / "error-workspace"
        workspace.mkdir()
        target = workspace / "changed.txt"
        request = ToolCallRequest(
            id="call_error",
            name="write_text_file",
            arguments='{"path":"changed.txt","content":"changed"}',
        )
        agent = Agent(
            self.settings,
            model=FailingAfterToolModel(request),
            tools=ToolRegistry(
                [WriteTextFileTool(WorkspaceGuard(workspace, 1_000))]
            ),
            session_store=self.store,
            confirmer=AllowAllConfirmer(),
        )

        with self.assertRaises(Exception):
            agent.chat("修改后让模型失败")

        self.assertTrue(agent.last_turn_history_preserved)
        self.assertEqual(agent.last_turn_outcome.status, RunStatus.FAILED)
        self.assertEqual(agent.last_turn_outcome.tool_calls_completed, 1)
        self.assertEqual(
            agent.last_turn_outcome.error_message,
            "模型调用发生未预期错误。",
        )
        self.assertEqual(target.read_text(encoding="utf-8"), "changed")
        self.assertEqual(
            [message["role"] for message in agent.history()],
            ["user", "assistant", "tool", "assistant"],
        )
        self.assertIn("调用失败", agent.history()[-1]["content"])

    def test_unsaved_text_survives_next_turn_rollback_and_can_be_saved_without_replay(self) -> None:
        model = CallbackModel([[TextDelta("保留的回复")], [TextDelta("取消的回复")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        self.assertFalse(agent.has_unsaved_changes)
        original = self.store.load(agent.session_id)
        with (
            patch.object(self.store, "save", side_effect=OSError("私有路径/会话.json")),
            self.assertLogs(level="WARNING") as logs,
        ):
            outcome = agent.chat("待保存的问题")
        self.assertEqual(outcome.status, RunStatus.COMPLETED)
        self.assertEqual(outcome.final_text, "保留的回复")
        self.assertIn("会话保存失败，本地修改尚未写入。", "\n".join(logs.output))
        self.assertNotIn("私有路径", "\n".join(logs.output))
        with (
            patch.object(self.store, "load", side_effect=AssertionError("不应载入会话")),
            patch.object(self.store, "read_if_changed", side_effect=AssertionError("不应检查磁盘")),
        ):
            self.assertTrue(agent.has_unsaved_changes)

        pending = agent.history()
        stop = threading.Event()
        with self.assertRaises(AgentCancelledError):
            agent.chat("停止", on_text=lambda _: stop.set(), should_cancel=stop.is_set)
        self.assertEqual(agent.history(), pending)
        self.assertTrue(agent.has_unsaved_changes)
        self.assertEqual(self.store.load(agent.session_id), original)
        self.assertTrue(agent.save_session())
        self.assertFalse(agent.has_unsaved_changes)
        self.assertEqual(self.store.load(agent.session_id).messages[1:], pending)
        self.assertEqual(len(model.calls), 2)

    def test_tool_turn_raises_when_its_records_cannot_be_saved(self) -> None:
        request = ToolCallRequest(
            id="call_save",
            name="calculator",
            arguments='{"expression":"2 + 3"}',
        )
        model = CallbackModel([[request], [TextDelta("结果是 5")]])
        agent = Agent(self.settings, model=model, session_store=self.store)

        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                agent.chat("计算")

        self.assertTrue(agent.last_turn_history_preserved)
        self.assertIn("调用失败", agent.history()[-1]["content"])
        self.assertEqual(agent.last_turn_outcome.status, RunStatus.FAILED)
        self.assertEqual(agent.last_turn_outcome.error_message, "disk full")
        self.assertEqual(agent.run_status, RunStatus.FAILED)
        self.assertTrue(agent.has_unsaved_changes)

    def test_redacting_history_does_not_change_session_or_next_model_input(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")], [TextDelta("已核对")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("计算")
        saved = self.store.load(agent.session_id)
        original = saved.messages[1:]
        expected = (0, original, {2: "succeeded"})

        for name, messages in (
            ("history", agent.history()),
            ("history_page", agent.history_page(4)[1]),
            ("history_page_with_statuses", agent.history_page_with_statuses(4)[1]),
        ):
            with self.subTest(reader=name):
                messages[0]["content"] = "已脱敏"
                messages[1]["tool_calls"][0]["function"]["arguments"] = "{}"
                messages[2]["content"] = "已隐藏"
                self.assertEqual(agent.history_page_with_statuses(4), expected)

        agent.start_new_session()
        agent.load_session(saved.id)
        self.assertEqual(agent.history_page_with_statuses(4), expected)
        agent.chat("再核对一次")
        self.assertEqual(model.calls[-1][-5:-1], original)

    def test_history_copy_is_limited_to_the_requested_page(self) -> None:
        class OutsidePage(dict):
            def __deepcopy__(self, memo):
                raise AssertionError("不应复制当前页之外的消息")

        agent = Agent(self.settings, model=CallbackModel([]), session_store=self.store)
        body = "长文本" * 10000
        agent._conversation.messages.extend([
            OutsidePage(role="user", content="更早"),
            {"role": "assistant", "content": body},
            OutsidePage(role="user", content="更新"),
        ])
        start, page, statuses = agent.history_page_with_statuses(1, before=2)
        self.assertEqual((start, len(page), statuses), (1, 1, {}))
        self.assertIs(page[0]["content"], body)
        page[0].clear()
        self.assertEqual(
            agent.history_page(1, before=2), (1, [{"role": "assistant", "content": body}])
        )

    def test_history_statuses_require_the_same_complete_retained_batch(self) -> None:
        model = CallbackModel([
            [ToolCallRequest("a", "calculator", '{"expression":"2+2"}'),
             ToolCallRequest("b", "calculator", '{"expression":"2+3"}')],
            [TextDelta("完成")],
        ])
        agent = Agent(self.settings, model=model, session_store=self.store)
        outcome = agent.chat("分别计算")
        first, last = outcome.tool_records
        messages = agent._conversation.messages
        cache = ToolHistory()
        for invalid in (
            replace(outcome, session_id="other"),
            replace(outcome, history_preserved=False),
            replace(outcome, tool_records=(last,)),
            replace(outcome, tool_records=(first, first, last)),
            replace(outcome, tool_records=(replace(first, call_id="wrong"), last)),
            replace(outcome, tool_records=(replace(first, tool_name="wrong"), last)),
            replace(outcome, tool_records=(replace(first, model_result="wrong"), last)),
        ):
            cache.remember(agent.session_id, messages, 1, invalid)
            self.assertEqual(cache.page(agent.session_id, 0, agent.history()), {})
        cache.remember(agent.session_id, messages + [{"role": "user", "content": "下一轮"}], 1, outcome)
        self.assertEqual(cache.page(agent.session_id, 0, agent.history()), {})
        self.assertEqual(agent.history_page_with_statuses(2)[2], {3: "succeeded"})
        self.assertEqual(agent.history_page_with_statuses(3, before=3)[2], {2: "succeeded"})
        self.assertEqual(agent.history_page_with_statuses(3, before=0), (0, [], {}))
        self.assertEqual(agent.history_page(4), agent.history_page_with_statuses(4)[:2])
        self.assertNotIn("succeeded", str(self.store.load(agent.session_id).messages))

    def test_status_page_keeps_session_until_messages_and_labels_are_read(self) -> None:
        calc = ToolCallRequest("id", "calculator", '{"expression":"1+1"}')
        model = CallbackModel([[calc], [TextDelta("2")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        other = agent.session_id
        current = agent.start_new_session().id
        agent.chat("计算")
        read_page = agent.history_page

        with ThreadPoolExecutor(max_workers=1) as pool:
            def read_while_switching(limit, before):
                page = read_page(limit, before)
                switch = pool.submit(agent.load_session, other)
                with self.assertRaisesRegex(RuntimeError, "正在处理对话"):
                    switch.result(timeout=5)
                return page

            with patch.object(agent, "history_page", side_effect=read_while_switching):
                start, messages, statuses = agent.history_page_with_statuses(2)
        self.assertEqual(agent.session_id, current)
        self.assertEqual(messages[0]["content"], "2")
        self.assertEqual(statuses, {start: "succeeded"})
        agent.load_session(other)
        self.assertEqual(agent.history_page_with_statuses(2), (0, [], {}))

    def test_clear_and_delete_invalidate_older_statuses_only_after_success(self) -> None:
        calc = ToolCallRequest("same", "calculator", '{"expression":"2+2"}')
        model = CallbackModel([[calc], [TextDelta("4")]] * 2 + [[TextDelta("收到")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("第一份计算")
        original = self.store.load(agent.session_id)
        second = agent.start_new_session().id
        agent.chat("第二份计算")
        expected = {2: "succeeded"}
        self.assertEqual(agent.history_page_with_statuses(5)[2], expected)
        with patch.object(self.store, "delete", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                agent.delete_session(original.id)
        agent.load_session(original.id)
        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                agent.clear_conversation()
        self.assertEqual(agent.history_page_with_statuses(5)[2], expected)
        agent.clear_conversation()
        agent.load_session(second)
        self.assertEqual(agent.history_page_with_statuses(5)[2], expected)
        # 重新导入完全相同的消息，也不能让已清空或删除的标签复活。
        self.store.save(original)
        agent.load_session(original.id)
        self.assertEqual(agent.history_page_with_statuses(5)[2], {})
        saved = self.store.load(second)
        agent.chat("保留当前会话")
        agent.delete_session(second)
        self.store.save(saved)
        agent.load_session(second)
        self.assertEqual(agent.history_page_with_statuses(5)[2], {})

    def test_reload_drops_stale_or_truncated_results_without_affecting_other_rows(self) -> None:
        call = ToolCallRequest("id", "calculator", '{"expression":"1+1"}')
        model = CallbackModel([[call], [TextDelta("2")]] * 3)
        agent = Agent(self.settings, model=model, session_store=self.store)
        for _ in range(3):
            agent.chat("计算")
        saved = self.store.load(agent.session_id)
        other = agent.start_new_session().id
        changed = self.store.load(saved.id)
        changed.messages[3]["content"] = "外部修改"
        del changed.messages[9:]
        self.store.save(changed)
        agent.load_session(saved.id)
        self.assertEqual(agent.history_page_with_statuses(20)[2], {6: "succeeded"})
        agent.load_session(other)
        self.store.save(saved)
        agent.load_session(saved.id)
        self.assertEqual(agent.history_page_with_statuses(20)[2], {6: "succeeded"})
        # 新实例即使读到相同的会话 ID、位置和正文，也没有本次运行的标签。
        fresh = Agent(self.settings, model=CallbackModel([]), session_store=self.store)
        fresh.load_session(saved.id)
        self.assertEqual(fresh.history_page_with_statuses(20)[2], {})

    def test_same_history_in_another_workspace_or_career_profile_has_no_badges(self) -> None:
        call = ToolCallRequest("id", "calculator", '{"expression":"1+1"}')
        model = CallbackModel([[call], [TextDelta("2")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("计算")
        saved = self.store.load(agent.session_id)
        for mode in ("general", "career"):
            root = Path(self.temporary_directory.name) / mode
            root.mkdir()
            settings = replace(
                self.settings, workspace_root=root, storage_root=root, agent_mode=mode,
                career_profile_id="other",
            )
            store = JsonSessionStore(root / "sessions")
            store.save(saved)
            other = Agent(settings, model=CallbackModel([]), session_store=store)
            self.assertEqual(other.session_id, agent.session_id)
            self.assertEqual(other.history_page_with_statuses(5)[2], {})
        self.assertEqual(agent.history_page_with_statuses(5)[2], {2: "succeeded"})

    def test_failed_clear_keeps_memory_and_disk_unchanged(self) -> None:
        model = CallbackModel([[TextDelta("回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        outcome = agent.chat("应保留的问题")
        history_before = agent.history()

        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                agent.clear_conversation()

        self.assertEqual(agent.history(), history_before)
        self.assertEqual(self.store.latest().messages[1:], history_before)
        self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(agent.run_status, RunStatus.COMPLETED)

    def test_clear_discards_interrupted_turn_without_refunding_shared_calls(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("新问题的答案")]])
        batch = ModelBudget(3)
        agent = Agent(self.settings, model=model, session_store=self.store, model_budget=batch)

        def stop(*_):
            raise KeyboardInterrupt()

        with self.assertRaises(AgentCancelledError):
            agent.chat("旧问题", on_tool_result=stop)
        self.assertTrue(agent.last_turn_history_preserved)
        original = agent.session_id
        agent.clear_conversation()
        self.assertEqual(agent.session_id, original)
        self.assertEqual(agent.history(), [])
        self.assertIsNone(agent.last_turn_outcome)
        self.assertFalse(agent.last_turn_history_preserved)
        self.assertEqual(agent.run_status, RunStatus.IDLE)
        self.assertEqual(agent.runtime_metrics.model_requests, 1)
        self.assertEqual(batch.snapshot()["used"], 1)
        self.assertEqual(agent.chat("重新开始").final_text, "新问题的答案")
        self.assertNotIn("旧问题", repr(model.calls[-1]))
        self.assertEqual(batch.snapshot()["used"], 2)

    def test_delete_discards_only_the_owned_turn_after_storage_success(self) -> None:
        agent = Agent(self.settings, model=CallbackModel([[TextDelta("回答")]]), session_store=self.store)
        first = agent.session_id
        outcome = agent.chat("原始问题")
        other = agent.start_new_session().id
        agent.clear_conversation()
        agent.delete_session(other)
        self.assertIs(agent.last_turn_outcome, outcome)
        with patch.object(self.store, "delete", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                agent.delete_session(first)
        self.assertIs(agent.last_turn_outcome, outcome)
        agent.delete_session(first)
        self.assertIsNone(agent.last_turn_outcome)
        self.assertEqual(agent.run_status, RunStatus.IDLE)

    def test_list_delete_guards_other_session_without_changing_active_turn(self) -> None:
        agent = Agent(self.settings, model=CallbackModel([[TextDelta("回答")]]), session_store=self.store)
        first = agent.session_id
        current = agent.start_new_session().id
        outcome = agent.chat("当前会话")
        before = agent.history()
        listed = {s.id: s for s in agent.list_sessions(include_messages=False)}
        self.assertEqual(listed[first].messages, [])
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(first)
        changed.messages.append({"role": "user", "content": "另一窗口的新问题"})
        peer.save(changed)
        for key, row in (
            (first, listed[first]), (first[:8], listed[first]),
            (current, listed[first]), (current, listed[current]),
        ):
            with self.assertRaises(SessionListChangedError) as raised:
                agent.delete_session(key, expected_session=row)
            self.assertNotIn("另一窗口的新问题", str(raised.exception))
            self.assertEqual(agent.session_id, current)
            self.assertEqual(agent.history(), before)
            self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(peer.load(first), changed)
        fresh = next(s for s in agent.list_sessions(include_messages=False) if s.id == first)
        self.assertEqual(agent.delete_session(first[:8], expected_session=fresh), first)
        self.assertEqual([s.id for s in peer.list_sessions()], [current])
        self.assertIs(agent.last_turn_outcome, outcome)

    def test_stale_delete_requires_reload_and_another_explicit_delete(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        outcome = agent.chat("计算")
        original = agent.session_id
        previous = agent.history_page_with_statuses(8)
        peer = Agent(
            self.settings, model=CallbackModel([[TextDelta("另一窗口的回复")]]),
            session_store=JsonSessionStore(self.store.directory),
        )
        peer.chat("补充")
        path = self.store.directory / f"{original}.json"
        saved = path.read_bytes()

        with patch.object(self.store, "save", wraps=self.store.save) as save:
            for key in (original[:8], original):
                with self.assertRaises(SessionConflictError) as raised:
                    agent.delete_session(key)
                self.assertFalse(raised.exception.pending)
                self.assertFalse(raised.exception.during_turn)
                self.assertEqual(agent.session_id, original)
                self.assertIs(agent.last_turn_outcome, outcome)
                self.assertEqual(agent.history_page_with_statuses(8), previous)
                self.assertEqual(path.read_bytes(), saved)
                self.assertEqual(list(self.store.directory.glob("*.json")), [path])
            save.assert_not_called()

        agent.load_session(original)
        self.assertEqual(agent.history(), peer.history())
        self.assertEqual(path.read_bytes(), saved)
        self.assertEqual(agent.delete_session(original[:8]), original)
        self.assertNotEqual(agent.session_id, original)
        self.assertEqual([s.id for s in self.store.list_sessions()], [agent.session_id])
        self.assertIsNone(agent.last_turn_outcome)
        self.assertEqual(agent.history(), [])

    def test_stale_delete_preserves_pending_tool_result_for_save_copy(self) -> None:
        write = ToolCallRequest("w", "write_text_file", '{"path":"done.txt","content":"ok"}')
        agent = self._conflict_during_retry(write)
        saved = self.store.load(agent.session_id)
        previous = agent.history_page_with_statuses(8)
        outcome = agent.last_turn_outcome

        with self.assertRaises(SessionConflictError) as raised:
            agent.delete_session(saved.id)
        self.assertTrue(raised.exception.pending)
        self.assertEqual(agent.session_id, saved.id)
        self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(agent.history_page_with_statuses(8), previous)
        self.assertEqual(self.store.list_sessions(), [saved])
        self.assertTrue(agent.has_unsaved_changes)
        copy = agent.save_session_copy()
        self.assertFalse(agent.has_unsaved_changes)
        self.assertEqual(copy.messages[1:], previous[1])
        self.assertEqual(self.store.load(saved.id), saved)

    def test_active_turn_cannot_switch_or_discard_its_own_session(self) -> None:
        agent = Agent(
            self.settings, model=CallbackModel([[TextDelta("回答")]]),
            session_store=self.store, project_store=self.project_store,
        )
        previous = agent.session_id
        current = agent.start_new_session().id
        project = agent.create_project("保留项目")

        def attempt_changes(_text):
            for operation, args in (
                (agent.clear_conversation, ()), (agent.load_session, (previous,)),
                (agent.start_new_session, ()), (agent.delete_session, (current,)),
                (agent.save_session, ()), (agent.save_session_copy, ()),
                (agent.rename_session, (current, "重命名")),
                (agent.move_session, (current, project.id)), (agent.delete_project, (project.id,)),
                (agent.history_page_with_statuses, (5,)),
                (lambda: agent.has_unsaved_changes, ()),
                (agent.chat, ("不能插入新问题",)),
            ):
                with self.subTest(operation=operation.__name__), self.assertRaisesRegex(
                    RuntimeError, "正在处理对话"
                ):
                    operation(*args)
            self.assertEqual(agent.run_status, RunStatus.RUNNING)

        outcome = agent.chat("保留本轮", on_text=attempt_changes)
        self.assertEqual(outcome.session_id, current)
        self.assertEqual(agent.session_id, current)
        self.assertEqual(len(agent.list_sessions()), 2)
        self.assertEqual(agent.load_session(previous).id, previous)

    def test_failed_tool_setup_has_its_own_empty_outcome_and_journal(self) -> None:
        model = CallbackModel([
            [ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')],
            [TextDelta("计算完毕")], [TextDelta("下一轮正常")],
        ])
        journal = RunJournal(self.store.directory.parent / "runs")
        agent = Agent(
            self.settings, model=model, session_store=self.store,
            run_journal=journal, model_budget=ModelBudget(3),
        )
        previous = agent.chat("先计算")
        history = agent.history_page_with_statuses(8)
        with patch.object(agent._tools, "begin_turn", side_effect=RuntimeError("工具未就绪")):
            with self.assertRaisesRegex(RuntimeError, "工具未就绪"):
                agent.chat("未发送的问题")

        outcome = agent.last_turn_outcome
        self.assertEqual(agent.run_status, RunStatus.FAILED)
        self.assertEqual(outcome.status, RunStatus.FAILED)
        self.assertEqual((outcome.steps_completed, outcome.tool_calls_completed), (0, 0))
        self.assertFalse(outcome.history_preserved)
        self.assertEqual(outcome.tool_records, ())
        self.assertEqual(previous.tool_records[0].model_result, "42")
        self.assertEqual(agent.history_page_with_statuses(8), history)
        self.assertEqual(agent.model_budget_snapshot["turn"]["used"], 0)
        self.assertEqual(agent.model_budget_snapshot["batch"]["used"], 2)
        entries = [json.loads(line) for line in journal.path.read_text("utf-8").splitlines()]
        self.assertEqual([row["event"] for row in entries[-2:]], ["turn_started", "turn_finished"])
        self.assertEqual(entries[-1]["status"], "failed")
        self.assertEqual(entries[-1]["turn_id"], entries[-2]["turn_id"])
        self.assertNotEqual(entries[-1]["turn_id"], entries[0]["turn_id"])
        self.assertEqual(agent.chat("继续").final_text, "下一轮正常")
        self.assertEqual(len(model.calls), 3)

    def test_failed_career_binding_rolls_back_prompt_and_allows_next_chat(self) -> None:
        model = CallbackModel([[TextDelta("可以开始")]])
        agent = Agent(replace(self.settings, agent_mode="career"), model=model)
        with patch.object(agent._career, "bind_turn", side_effect=RuntimeError("档案暂不可用")):
            with self.assertRaisesRegex(RuntimeError, "档案暂不可用"):
                agent.chat("本轮原话")
        self.assertEqual(agent.run_status, RunStatus.FAILED)
        self.assertFalse(agent.has_unsaved_changes)
        self.assertEqual(agent.history(), [])
        self.assertEqual(model.calls, [])
        self.assertEqual(agent.chat("重新开始").status, RunStatus.COMPLETED)
        self.assertEqual(agent._career.current_user, "重新开始")
        self.assertNotIn("本轮原话", str(model.calls))

    def test_interrupt_during_model_setup_releases_the_turn(self) -> None:
        model = CallbackModel([[TextDelta("正常回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        with patch.object(agent._model, "begin_turn", side_effect=KeyboardInterrupt):
            with self.assertRaises(AgentCancelledError) as caught:
                agent.chat("中断")
        self.assertEqual(agent.run_status, RunStatus.CANCELLED)
        self.assertIs(caught.exception.outcome, agent.last_turn_outcome)
        self.assertFalse(caught.exception.tool_records_preserved)
        self.assertEqual(agent.history(), [])
        self.assertTrue(agent.chat("继续").succeeded)
        self.assertEqual(len(model.calls), 1)

    def test_setup_budget_exception_does_not_add_an_orphan_assistant_message(self) -> None:
        tools = RecordingRegistry()
        agent = Agent(self.settings, model=CallbackModel([]), tools=tools, session_store=self.store)
        with patch.object(tools, "begin_turn", side_effect=ModelBudgetExceeded("turn", 1, 1)):
            with self.assertRaises(ModelBudgetExceeded):
                agent.chat("未开始")
        self.assertEqual(agent.run_status, RunStatus.FAILED)
        self.assertEqual(agent.history(), [])
        self.assertFalse(agent.has_unsaved_changes)

    def test_tool_initialization_does_not_block_status_observers(self) -> None:
        tools = RecordingRegistry()
        agent = Agent(
            self.settings, model=CallbackModel([[TextDelta("回答")]]),
            session_store=self.store, tools=tools,
        )
        states = []
        with ThreadPoolExecutor(max_workers=1) as pool:
            def observe():
                states.append(pool.submit(lambda: agent.run_status).result(timeout=5))

            with patch.object(tools, "begin_turn", observe):
                agent.chat("开始")
        self.assertEqual(states, [RunStatus.IDLE])
        self.assertEqual(agent.run_status, RunStatus.COMPLETED)

    def test_session_remains_exclusive_until_interrupted_records_are_saved(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        agent = Agent(self.settings, model=CallbackModel([[calc]]), session_store=self.store)
        saving, release = threading.Event(), threading.Event()
        save = self.store.save

        def delayed_save(session, **kwargs):
            saving.set()
            if not release.wait(5):
                raise TimeoutError("等待中断记录写入超时")
            save(session, **kwargs)

        def stop(*_):
            raise KeyboardInterrupt()

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(self.store, "save", delayed_save):
            worker = pool.submit(agent.chat, "中断前计算", on_tool_result=stop)
            try:
                self.assertTrue(saving.wait(5))
                self.assertEqual(agent.run_status, RunStatus.CANCELLED)
                with self.assertRaisesRegex(RuntimeError, "正在处理对话"):
                    agent.start_new_session()
            finally:
                release.set()
            with self.assertRaises(AgentCancelledError):
                worker.result(timeout=5)

        self.assertEqual(self.store.load(agent.session_id).messages[1:], agent.history())
        self.assertEqual(agent.last_turn_outcome.tool_records[0].model_result, "42")
        agent.start_new_session()
        self.assertEqual(agent.history(), [])

    def test_failed_new_session_does_not_switch_current_session(self) -> None:
        model = CallbackModel([[TextDelta("回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("原会话")
        session_id = agent.session_id
        history_before = agent.history()

        with patch.object(self.store, "save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                agent.start_new_session()

        self.assertEqual(agent.session_id, session_id)
        self.assertEqual(agent.history(), history_before)

    def test_public_session_methods_create_clear_and_load(self) -> None:
        model = CallbackModel([[TextDelta("回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        first_session_id = agent.session_id
        agent.chat("问题", on_text=lambda _content: None)

        second_session = agent.start_new_session()
        self.assertNotEqual(second_session.id, first_session_id)
        self.assertEqual(agent.history(), [])

        loaded = agent.load_session(first_session_id)
        self.assertEqual(loaded.id, first_session_id)
        self.assertEqual(agent.history()[0]["content"], "问题")

        agent.clear_conversation()
        self.assertEqual(agent.history(), [])

    def test_new_session_preserves_title_renamed_by_another_window(self) -> None:
        model = CallbackModel([[TextDelta("回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("原始问题")
        peer = JsonSessionStore(self.store.directory)
        renamed = peer.rename(agent.session_id, "另一窗口的新标题")
        self.assertEqual(agent.list_sessions(), [renamed])

        agent.start_new_session()
        self.assertEqual(self.store.load(renamed.id), renamed)

    def test_switch_does_not_restore_session_deleted_by_another_window(self) -> None:
        model = CallbackModel([[TextDelta("回答")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        other = agent.session_id
        agent.start_new_session()
        agent.chat("稍后删除")
        peer = JsonSessionStore(self.store.directory)
        peer.delete(agent.session_id)

        agent.load_session(other)
        self.assertEqual(agent.session_id, other)
        self.assertEqual([session.id for session in peer.list_sessions()], [other])

    def test_idle_save_preserves_peer_tool_turn_and_keeps_badges_local(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("第一轮计算")
        peer = Agent(
            self.settings, model=CallbackModel([[calc], [TextDelta("仍是 42")]]),
            session_store=JsonSessionStore(self.store.directory),
        )
        peer.chat("再次计算")
        self.assertEqual(peer.history_page_with_statuses(8)[2], {6: "succeeded"})

        agent.save_session()
        fresh = Agent(
            self.settings, model=CallbackModel([]),
            session_store=JsonSessionStore(self.store.directory),
        )
        self.assertEqual(fresh.history_page_with_statuses(8), (0, peer.history(), {}))
        agent.load_session(agent.session_id)
        self.assertEqual(agent.history_page_with_statuses(8), (0, peer.history(), {2: "succeeded"}))

    def test_stale_chat_preserves_tool_turn_until_short_id_reload_and_explicit_retry(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")], [TextDelta("已核对")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        outcome = agent.chat("计算")
        previous = agent.history_page_with_statuses(8)
        peer = Agent(
            self.settings, model=CallbackModel([[TextDelta("补充说明")]]),
            session_store=JsonSessionStore(self.store.directory),
        )
        peer.chat("补充")
        path = self.store.directory / f"{agent.session_id}.json"
        saved = path.read_bytes()
        events = []

        with self.assertRaises(SessionConflictError) as raised:
            agent.chat("核对", on_event=events.append)
        self.assertFalse(raised.exception.during_turn)
        self.assertEqual(events, [])
        self.assertEqual(len(model.calls), 2)
        self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(agent.run_status, RunStatus.COMPLETED)
        self.assertEqual(agent.history_page_with_statuses(8), previous)
        self.assertEqual(path.read_bytes(), saved)

        agent.load_session(agent.session_id[:8])
        self.assertEqual(agent.history_page_with_statuses(8), (0, peer.history(), {2: "succeeded"}))
        agent.chat("核对")
        self.assertEqual(len(model.calls), 3)
        self.assertEqual(model.calls[-1][1:-1], peer.history())
        self.assertEqual(self.store.load(agent.session_id).messages[1:], agent.history())

    def test_chat_accepts_peer_metadata_changes_and_keeps_them_on_save(self) -> None:
        model = CallbackModel([[TextDelta("初稿")], [TextDelta("定稿")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("整理")
        peer = JsonSessionStore(self.store.directory)
        project = self.project_store.create("材料")
        peer.rename(agent.session_id, "进度")
        peer.move_to_project(agent.session_id, project.id)

        agent.chat("继续")
        saved = peer.load(agent.session_id)
        self.assertEqual(agent.session_title, "进度")
        self.assertEqual((saved.title, saved.project_id), ("进度", project.id))
        self.assertEqual(saved.messages[-1]["content"], "定稿")

    def test_external_change_during_text_rolls_back_only_the_uncommitted_turn(self) -> None:
        model = CallbackModel([[TextDelta("初稿")], [TextDelta("修改")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("整理")
        previous = agent.history()
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(agent.session_id)
        changed.messages[-1]["content"] = "外部编辑"
        with self.assertRaises(SessionConflictError) as raised:
            agent.chat("再修改", on_text=lambda _: peer.save(changed))
        self.assertFalse(raised.exception.pending)
        self.assertFalse(agent.last_turn_history_preserved)
        self.assertEqual(agent.history(), previous)
        self.assertEqual(peer.load(changed.id), changed)

    def _conflict_during_retry(self, write: ToolCallRequest | None = None) -> Agent:
        def fail_after_usage():
            yield UsageUpdate(11, 3, 14)
            raise RetryableModelError("临时错误")

        model = CallbackModel([])
        batch = ModelBudget(3)
        agent = Agent(
            self.settings, model=model, session_store=self.store, model_budget=batch,
            retry_policy=RetryPolicy(max_retries=1), confirmer=AllowAllConfirmer(),
        )
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(agent.session_id)
        changed.messages.extend([
            {"role": "user", "content": "另一窗口的问题"},
            {"role": "assistant", "content": "另一窗口的回复"},
        ])
        responses = [fail_after_usage(), [TextDelta("过期回复")]]
        if write is not None:
            responses.insert(0, [UsageUpdate(5, 2, 7), write])
        parts: list[str] = []
        with (
            patch.object(model, "stream", side_effect=responses) as stream,
            patch.object(agent._model, "_sleeper", side_effect=lambda _: peer.save(changed)) as wait,
            self.assertRaises(SessionConflictError) as raised,
        ):
            agent.chat("继续处理", on_text=parts.append)

        wait.assert_called_once()
        self.assertTrue(raised.exception.during_turn)
        self.assertEqual(raised.exception.pending, write is not None)
        self.assertEqual(parts, [])
        self.assertEqual(peer.load(changed.id), changed)
        attempts = 1 if write is None else 2
        self.assertEqual(stream.call_count, attempts)
        self.assertEqual(agent.model_budget_snapshot["turn"]["used"], attempts)
        self.assertEqual(batch.snapshot()["used"], attempts)
        metrics = agent.runtime_metrics
        self.assertEqual((metrics.api_attempts, metrics.retries), (attempts, 0))
        self.assertEqual(metrics.successful_requests, attempts - 1)
        self.assertEqual(metrics.usage_api_reports, attempts)
        self.assertEqual(metrics.token_source, "api")
        self.assertEqual(metrics.total_tokens, 14 if write is None else 21)
        return agent

    def test_peer_rename_during_backoff_allows_retry_and_preserves_title(self) -> None:
        model = CallbackModel([])
        agent = Agent(
            self.settings, model=model, session_store=self.store,
            retry_policy=RetryPolicy(max_retries=1),
        )
        peer = JsonSessionStore(self.store.directory)
        responses = [RetryableModelError("临时错误"), [TextDelta("已重试")]]
        with (
            patch.object(model, "stream", side_effect=responses) as stream,
            patch.object(
                agent._model, "_sleeper", side_effect=lambda _: peer.rename(agent.session_id, "仅改标题"),
            ),
        ):
            outcome = agent.chat("继续处理")
        self.assertTrue(outcome.succeeded)
        self.assertEqual(stream.call_count, 2)
        self.assertEqual(agent.runtime_metrics.retries, 1)
        saved = peer.load(agent.session_id)
        self.assertEqual(saved.title, "仅改标题")
        self.assertEqual(saved.messages[-1]["content"], "已重试")

    def test_peer_edit_during_backoff_blocks_retry_and_keeps_reported_usage(self) -> None:
        agent = self._conflict_during_retry()
        self.assertFalse(agent.last_turn_history_preserved)
        self.assertEqual(agent.history(), [])

    def test_peer_edit_during_backoff_preserves_completed_write_in_copy(self) -> None:
        write = ToolCallRequest("w", "write_text_file", '{"path":"done.txt","content":"ok"}')
        agent = self._conflict_during_retry(write)
        original = self.store.load(agent.session_id)
        self.assertTrue(agent.last_turn_history_preserved)
        record, = agent.last_turn_outcome.tool_records
        self.assertTrue(record.may_have_side_effect)
        self.assertEqual(record.status, ToolExecutionStatus.SUCCEEDED)
        self.assertEqual(agent.history_page_with_statuses(8)[2], {2: "succeeded"})
        path = self.settings.workspace_root / "done.txt"
        self.assertEqual(path.read_text(encoding="utf-8"), "ok")
        path.write_text("用户修改", encoding="utf-8")
        copy = agent.save_session_copy()
        self.assertNotEqual(copy.id, original.id)
        self.assertEqual(self.store.load(original.id), original)
        self.assertEqual([m["content"] for m in copy.messages if m["role"] == "tool"],
                         [record.model_result])
        self.assertEqual(path.read_text(encoding="utf-8"), "用户修改")
        self.assertEqual(agent.runtime_metrics.api_attempts, 2)

    def test_turn_start_callback_can_invalidate_the_first_model_request(self) -> None:
        model = CallbackModel([[TextDelta("不应调用")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(agent.session_id)
        changed.messages.append({"role": "user", "content": "外部更新"})

        def update(event):
            if event.type is AgentEventType.TURN_STARTED:
                peer.save(changed)

        with self.assertRaises(SessionConflictError) as raised:
            agent.chat("本轮问题", on_event=update)
        self.assertTrue(raised.exception.during_turn)
        self.assertFalse(raised.exception.pending)
        self.assertEqual(model.calls, [])
        self.assertEqual(agent.history(), [])
        self.assertEqual(peer.load(changed.id), changed)

    def test_conflict_after_approval_blocks_first_write_before_journal_start(self) -> None:
        write = ToolCallRequest("w", "write_text_file", '{"path":"pending.txt","content":"x"}')
        model = CallbackModel([[write], [TextDelta("不应调用")]])
        journal = RunJournal(self.store.directory.parent / "runs")
        confirmer = AllowAllConfirmer()
        agent = Agent(self.settings, model=model, session_store=self.store,
                      confirmer=confirmer, run_journal=journal)
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(agent.session_id)
        changed.messages.append({"role": "user", "content": "外部更新"})

        def approve(*_args):
            self.assertEqual(agent.run_status, RunStatus.WAITING_APPROVAL)
            peer.save(changed)
            return True

        with patch.object(confirmer, "confirm", side_effect=approve):
            with self.assertRaises(SessionConflictError) as raised:
                agent.chat("写入")
        self.assertTrue(raised.exception.during_turn)
        self.assertFalse(raised.exception.pending)
        self.assertFalse((self.settings.workspace_root / "pending.txt").exists())
        self.assertEqual(len(model.calls), 1)
        outcome = agent.last_turn_outcome
        self.assertEqual(outcome.error_message, str(raised.exception))
        self.assertEqual(outcome.status, RunStatus.FAILED)
        self.assertFalse(outcome.history_preserved)
        self.assertEqual(outcome.tool_records, ())
        self.assertEqual(outcome.tool_calls_completed, 0)
        self.assertEqual(agent.history(), [])
        self.assertEqual(peer.load(changed.id), changed)
        events = [json.loads(line)["event"] for line in journal.path.read_text("utf-8").splitlines()]
        self.assertEqual(events, ["turn_started", "confirmation_requested", "turn_finished"])
        self.assertEqual(journal.find_recovery_issues(), ())

    def test_conflict_during_second_approval_keeps_first_write_and_skips_rest(self) -> None:
        requests = [
            ToolCallRequest(name, "write_text_file", json.dumps({"path": name, "content": name}))
            for name in ("first.txt", "second.txt", "third.txt")
        ]
        model = CallbackModel([requests, [TextDelta("不应调用")]])
        journal = RunJournal(self.store.directory.parent / "runs")
        confirmer = AllowAllConfirmer()
        agent = Agent(self.settings, model=model, session_store=self.store,
                      confirmer=confirmer, run_journal=journal)
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(agent.session_id)
        changed.messages.append({"role": "user", "content": "外部更新"})

        def approve(_tool, arguments):
            if json.loads(arguments)["path"] == "second.txt":
                peer.save(changed)
            return True

        with patch.object(confirmer, "confirm", side_effect=approve) as confirm:
            with self.assertRaises(SessionConflictError) as raised:
                agent.chat("依次写入")
        self.assertEqual(confirm.call_count, 2)
        self.assertTrue(raised.exception.pending)
        self.assertEqual(len(model.calls), 1)
        self.assertEqual((self.settings.workspace_root / "first.txt").read_text(), "first.txt")
        for request in requests[1:]:
            self.assertFalse((self.settings.workspace_root / request.id).exists())
        outcome = agent.last_turn_outcome
        self.assertTrue(outcome.history_preserved)
        self.assertEqual(outcome.tool_calls_completed, 1)
        first, blocked, last = outcome.tool_records
        self.assertTrue(first.may_have_side_effect)
        self.assertTrue(blocked.confirmation_granted)
        self.assertFalse(last.confirmation_requested)
        for record in (blocked, last):
            self.assertEqual(record.status, ToolExecutionStatus.SKIPPED)
            self.assertFalse(record.execution_started)
        self.assertEqual(agent.history_page_with_statuses(8)[2],
                         {2: "succeeded", 3: "skipped", 4: "skipped"})
        self.assertIn("会话", agent.history()[-1]["content"])
        self.assertIn("已跳过 2 项", agent.history()[-1]["content"])
        self.assertEqual([(i.call_id, i.tool_status) for i in journal.find_recovery_issues()],
                         [("first.txt", "succeeded")])
        copy = agent.save_session_copy()
        self.assertEqual(copy.messages[1:], agent.history())
        self.assertEqual(peer.load(changed.id), changed)

    def test_missing_session_after_approval_blocks_the_write_without_recreating_it(self) -> None:
        write = ToolCallRequest("w", "write_text_file", '{"path":"pending.txt","content":"x"}')
        model = CallbackModel([[write], [TextDelta("不应调用")]])
        confirmer = AllowAllConfirmer()
        agent = Agent(self.settings, model=model, session_store=self.store, confirmer=confirmer)
        peer = JsonSessionStore(self.store.directory)

        def approve(*_args):
            peer.delete(agent.session_id)
            return True

        with patch.object(confirmer, "confirm", side_effect=approve):
            with self.assertRaises(SessionConflictError) as raised:
                agent.chat("写入")
        self.assertTrue(raised.exception.unavailable)
        self.assertFalse(raised.exception.pending)
        self.assertFalse(agent.save_session())
        self.assertEqual(peer.list_sessions(), [])
        self.assertEqual(len(model.calls), 1)
        self.assertFalse((self.settings.workspace_root / "pending.txt").exists())

    def test_approval_preserves_peer_rename_and_allows_the_write(self) -> None:
        write = ToolCallRequest("w", "write_text_file", '{"path":"approved.txt","content":"ok"}')
        model = CallbackModel([[write], [TextDelta("完成")]])
        confirmer = AllowAllConfirmer()
        agent = Agent(self.settings, model=model, session_store=self.store, confirmer=confirmer)
        peer = JsonSessionStore(self.store.directory)

        def approve(*_args):
            peer.rename(agent.session_id, "仅改标题")
            return True

        with patch.object(confirmer, "confirm", side_effect=approve):
            self.assertTrue(agent.chat("写入").succeeded)
        self.assertEqual(peer.load(agent.session_id).title, "仅改标题")
        self.assertEqual((self.settings.workspace_root / "approved.txt").read_text(), "ok")

    @contextmanager
    def _peer_reply_after_temporary_write(self, session_id: str):
        peer = JsonSessionStore(self.store.directory)
        changed = peer.load(session_id)
        changed.messages.extend([
            {"role": "user", "content": "另一窗口的问题"},
            {"role": "assistant", "content": "另一窗口的新回复"},
        ])
        with during_session_write(peer.directory, session_id, lambda: peer.save(changed)):
            yield
        self.assertEqual(peer.load(session_id), changed)
        self.assertEqual(list(peer.directory.glob("*.tmp")), [])

    def test_text_conflict_after_temporary_write_is_not_reported_as_success(self) -> None:
        model = CallbackModel([[TextDelta("初稿")], [TextDelta("修改")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("整理")
        previous = agent.history()
        with self._peer_reply_after_temporary_write(agent.session_id):
            with self.assertRaises(SessionConflictError) as raised:
                agent.chat("再修改")
        self.assertTrue(raised.exception.during_turn)
        self.assertFalse(raised.exception.pending)
        self.assertFalse(agent.last_turn_history_preserved)
        self.assertEqual(agent.history(), previous)
        self.assertEqual(len(model.calls), 2)

    def test_tool_save_conflict_after_temporary_write_preserves_results_for_copy(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        original = agent.session_id
        with self._peer_reply_after_temporary_write(original):
            with self.assertRaises(SessionConflictError) as raised:
                agent.chat("计算")
            self.assertTrue(raised.exception.during_turn)
            self.assertTrue(raised.exception.pending)
            self.assertTrue(agent.last_turn_history_preserved)
            self.assertEqual(agent.last_turn_outcome.tool_records[0].model_result, "42")
            self.assertEqual(agent.history_page_with_statuses(8)[2], {2: "succeeded"})
            history = agent.history()
            copy = agent.save_session_copy()
            self.assertNotEqual(copy.id, original)
            self.assertEqual(self.store.load(copy.id).messages[1:], history)
            self.assertEqual(len(model.calls), 2)

    def test_clear_conflict_after_temporary_write_keeps_previous_turn(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        outcome = agent.chat("计算")
        previous = agent.history_page_with_statuses(8)
        with self._peer_reply_after_temporary_write(agent.session_id):
            with self.assertRaises(SessionConflictError) as raised:
                agent.clear_conversation()
            self.assertFalse(raised.exception.during_turn)
            self.assertFalse(raised.exception.pending)
            self.assertIs(agent.last_turn_outcome, outcome)
            self.assertEqual(agent.history_page_with_statuses(8), previous)

    def test_external_change_during_tool_turn_never_replays_or_overwrites_on_retry(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        peer = JsonSessionStore(self.store.directory)
        new = peer.load(agent.session_id)
        new.messages.append({"role": "user", "content": "另一窗口的问题"})

        with self.assertRaises(SessionConflictError) as raised:
            agent.chat("计算", on_tool_result=lambda *_: peer.save(new))
        self.assertEqual(len(model.calls), 1)
        self.assertTrue(raised.exception.pending)
        self.assertTrue(agent.last_turn_history_preserved)
        self.assertEqual(agent.history_page_with_statuses(8)[2], {2: "succeeded"})
        with self.assertRaises(SessionStoreError):
            agent.chat("继续")
        self.assertEqual(len(model.calls), 1)
        copy = agent.save_session_copy()
        self.assertEqual(copy.messages[1:], agent.history())
        self.assertEqual(peer.load(copy.id), copy)
        self.assertEqual(peer.load(new.id), new)
        self.assertEqual(agent.history_page_with_statuses(8)[2], {})

    def test_chat_checks_replaced_corrupt_and_deleted_history_before_tool_setup(self) -> None:
        model = CallbackModel([[TextDelta("回答")]] * 4)
        tools = RecordingRegistry()
        agent = Agent(self.settings, model=model, tools=tools, session_store=self.store)
        agent.chat("问题")
        path = self.store.directory / f"{agent.session_id}.json"
        peer = JsonSessionStore(self.store.directory)
        for action in ("replace", "corrupt", "delete"):
            with self.subTest(action=action):
                if action == "replace":
                    changed = peer.load(agent.session_id)
                    changed.messages[1]["content"] = "改写"
                    peer.save(changed)
                elif action == "corrupt":
                    path.write_bytes(b"null")
                else:
                    peer.delete(agent.session_id)
                content = path.read_bytes() if path.exists() else None
                with self.assertRaises(SessionStoreError):
                    agent.chat("继续")
                self.assertEqual(tools.begin_turn_calls, 1)
                self.assertEqual(len(model.calls), 1)
                self.assertEqual(path.read_bytes() if path.exists() else None, content)

    def test_failed_switch_to_corrupt_session_keeps_tool_results_and_runtime_state(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")], [TextDelta("已核对")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        other = agent.session_id
        active = agent.start_new_session()
        outcome = agent.chat("计算")
        previous = agent.history_page_with_statuses(4)
        self.assertEqual(previous[2], {2: "succeeded"})
        path = self.store.directory / f"{other}.json"
        intact = path.read_bytes()
        path.write_bytes(b"null")

        with self.assertRaises(SessionStoreError):
            agent.load_session(other)
        self.assertEqual(agent.session_id, active.id)
        self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(agent.history_page_with_statuses(4), previous)
        self.assertEqual(path.read_bytes(), b"null")
        agent.chat("再核对一次")
        self.assertEqual(model.calls[-1][-5:-1], previous[1])

        path.write_bytes(intact)
        self.assertEqual(agent.load_session(other).id, other)
        self.assertEqual(agent.history(), [])

    def test_loaded_session_edits_do_not_reach_history_storage_or_next_model_call(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")], [TextDelta("已核对")]])
        agent = Agent(self.settings, model=model, session_store=self.store)
        agent.chat("计算")
        original_id = agent.session_id
        other = agent.start_new_session()
        saved = self.store.load(original_id)
        expected = (0, saved.messages[1:], {2: "succeeded"})
        loaded = agent.load_session(saved.id)
        self.assertEqual(loaded, saved)

        loaded.id = other.id
        loaded.title = "展示标题"
        loaded.messages[2]["tool_calls"][0]["function"]["arguments"] = "{}"
        loaded.messages[3]["content"] = "已隐藏"
        self.assertEqual((agent.session_id, agent.session_title), (saved.id, saved.title))
        self.assertEqual(agent.history_page_with_statuses(4), expected)

        agent.save_session()
        agent.load_session(other.id)
        self.assertEqual(agent.history(), [])
        restored = agent.load_session(saved.id)
        self.assertEqual((restored.title, restored.messages), (saved.title, saved.messages))
        self.assertEqual(agent.history_page_with_statuses(4), expected)
        agent.chat("再核对一次")
        self.assertEqual(model.calls[-1][-5:-1], saved.messages[1:])

    def test_session_management_results_cannot_change_active_title_or_project(self) -> None:
        agent = Agent(
            self.settings, model=CallbackModel([]),
            session_store=self.store, project_store=self.project_store,
        )
        project = agent.create_project("示例项目")
        for action in ("start", "rename", "move"):
            with self.subTest(action=action):
                result = agent.start_new_session(None if action == "move" else project.id)
                if action == "rename":
                    result = agent.rename_session(result.id, "正式标题")
                elif action == "move":
                    result = agent.move_session(result.id, project.id)
                title = result.title
                result.rename("展示标题")
                result.move_to_project(None)
                self.assertEqual(agent.session_title, title)
                agent.save_session()
                saved = self.store.load(agent.session_id)
                self.assertEqual((saved.title, saved.project_id), (title, project.id))

    def test_session_list_edits_stay_out_of_cache_and_navigation_skips_message_copies(self) -> None:
        agent = Agent(
            self.settings, model=CallbackModel([[TextDelta("回答")]]), session_store=self.store,
        )
        agent.chat("问题")
        saved = self.store.load(agent.session_id)
        listed, = agent.list_sessions()
        self.assertEqual(listed, saved)
        listed.title = "展示标题"
        listed.messages[1]["content"] = "已隐藏"
        self.assertEqual(agent.list_sessions(), [saved])

        with patch("deepseek_agent.memory.session.deepcopy", side_effect=AssertionError):
            item, = agent.list_sessions(include_messages=False)
            self.assertEqual(item, replace(saved, messages=[]))
            self.assertEqual((agent.session_id, agent.session_title), (saved.id, saved.title))
        item.title = "其他标题"
        item.messages.append({"role": "user", "content": "临时备注"})
        self.assertEqual(agent.list_sessions(), [saved])

    def test_project_and_session_management_methods(self) -> None:
        model = CallbackModel([])
        agent = Agent(
            self.settings,
            model=model,
            session_store=self.store,
            project_store=self.project_store,
        )
        original_session_id = agent.session_id

        project = agent.create_project("Agent 项目")
        renamed = agent.rename_session(original_session_id, "界面开发")
        moved = agent.move_session(original_session_id, project.id)

        self.assertEqual(agent.list_projects(), [project])
        self.assertEqual(renamed.title, "界面开发")
        self.assertEqual(moved.project_id, project.id)

        deleted_id = agent.delete_session(original_session_id)

        self.assertEqual(deleted_id, original_session_id)
        self.assertNotEqual(agent.session_id, original_session_id)

    def test_deleting_project_moves_its_sessions_to_unassigned(self) -> None:
        model = CallbackModel([])
        agent = Agent(
            self.settings,
            model=model,
            session_store=self.store,
            project_store=self.project_store,
        )
        project = agent.create_project("待删除项目")
        agent.move_session(agent.session_id, project.id)

        renamed = agent.rename_project(project.id, "重命名项目")
        deleted = agent.delete_project(project.id)

        self.assertEqual(renamed.id, project.id)
        self.assertEqual(deleted.name, "重命名项目")
        self.assertEqual(agent.list_projects(), [])
        current = next(
            session
            for session in agent.list_sessions()
            if session.id == agent.session_id
        )
        self.assertIsNone(current.project_id)

    def test_project_rollback_keeps_peer_edits_and_requires_explicit_reload(self) -> None:
        calc = ToolCallRequest("calc", "calculator", '{"expression":"6*7"}')
        model = CallbackModel([[calc], [TextDelta("42")]])
        agent = Agent(
            self.settings, model=model, session_store=self.store, project_store=self.project_store,
        )
        project = agent.create_project("面试准备")
        sid = agent.session_id
        agent.move_session(sid, project.id)
        outcome = agent.chat("计算")
        previous = agent.history_page_with_statuses(8)
        peer = JsonSessionStore(self.store.directory)
        plan = TaskPlan.create([
            {"step": "准备", "status": "in_progress"},
            {"step": "核对", "status": "pending"},
        ])

        def edit_then_fail(_project_id):
            changed = peer.load(sid)
            self.assertIsNone(changed.project_id)
            changed.rename("面试复盘")
            changed.messages.extend([
                {"role": "user", "content": "补充"},
                {"role": "assistant", "content": "另一窗口的新回复"},
            ])
            changed.update_plan(plan)
            peer.save(changed)
            raise OSError("project store unavailable")

        with patch.object(self.project_store, "delete", side_effect=edit_then_fail):
            with self.assertRaises(OSError):
                agent.delete_project(project.id)

        saved = peer.load(sid)
        self.assertEqual((saved.project_id, saved.title, saved.plan), (project.id, "面试复盘", plan))
        self.assertEqual(saved.messages[-1]["content"], "另一窗口的新回复")
        self.assertEqual(agent.session_id, sid)
        self.assertIsNone(agent.current_plan)
        self.assertEqual(agent.history_page_with_statuses(8), previous)
        with self.assertRaises(SessionConflictError):
            agent.chat("继续")
        self.assertEqual(len(model.calls), 2)
        self.assertIs(agent.last_turn_outcome, outcome)
        self.assertEqual(peer.load(sid), saved)
        agent.load_session(sid)
        self.assertEqual(agent.history(), saved.messages[1:])
        self.assertEqual(agent.current_plan, plan)

    def test_failed_project_delete_restores_session_membership(self) -> None:
        model = CallbackModel([])
        agent = Agent(
            self.settings,
            model=model,
            session_store=self.store,
            project_store=self.project_store,
        )
        project = agent.create_project("不可删除项目")
        agent.move_session(agent.session_id, project.id)

        with patch.object(
            self.project_store,
            "delete",
            side_effect=OSError("project store unavailable"),
        ):
            with self.assertRaises(OSError):
                agent.delete_project(project.id)

        current = self.store.load(agent.session_id)
        self.assertEqual(current.project_id, project.id)
        self.assertEqual(agent.list_projects(), [project])


if __name__ == "__main__":
    unittest.main()
