"""核对同一 Agent 的轮次归属及统一事件与兼容回调的交付顺序。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import Agent, AgentEventType, RunJournal, RunStatus, Settings, ToolExecutionStatus
from deepseek_agent.i18n import using_language
from deepseek_agent.memory import JsonProjectStore, JsonSessionStore
from deepseek_agent.models import TextDelta, ToolCallRequest
from test_runtime_regressions import ScriptedModel, plan_request


class TurnContractTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.journal = RunJournal(self.root / "runs")

    def agent(self, responses, **options):
        self.model = ScriptedModel(responses)
        return Agent(
            Settings(
                api_key="offline", base_url="https://example.invalid",
                model=ScriptedModel.model_name, system_prompt="system",
                workspace_root=self.root, storage_root=self.root,
                **options,
            ),
            model=self.model,
            session_store=JsonSessionStore(self.root / "sessions"),
            project_store=JsonProjectStore(self.root / "projects.json"),
            run_journal=self.journal,
        )

    def test_request_language_and_preferences_are_temporary_across_turns(self):
        preference = "Use short paragraphs."
        agent = self.agent(
            [[TextDelta("好")], [TextDelta("OK")]], developer_instructions=preference,
        )
        for language in ("zh", "en"):
            with using_language(language):
                agent.chat("原始材料 / Original text")
        for request, name in zip(self.model.requests, ("Chinese", "English"), strict=True):
            self.assertIn(f"unclear, use {name}.", request[0]["content"])
            self.assertEqual(request[0]["content"].count(preference), 1)
            self.assertEqual(request[-1]["content"], "原始材料 / Original text")
        self.assertEqual(len(self.model.requests), 2)
        saved = agent.list_sessions()[0].messages
        self.assertEqual(saved[0]["content"], "system")
        self.assertEqual(saved[1:], agent.history())

    def test_direct_tool_batches_in_the_same_turn_continue_event_sequence(self):
        agent = self.agent([])
        events = []
        for call_id in ("first", "second"):
            request = ToolCallRequest(call_id, "calculator", '{"expression":"1+2"}')
            agent._execute_tools([request], on_event=events.append)
        self.assertEqual(len({event.turn_id for event in events}), 1)
        self.assertEqual([event.sequence for event in events], [1, 2, 3, 4])

    def test_chat_uses_existing_dispatch_entry_with_the_entire_batch(self):
        requests = [
            ToolCallRequest("first", "calculator", '{"expression":"1+2"}'),
            ToolCallRequest("second", "calculator", '{"expression":"3+4"}'),
        ]
        agent = self.agent([requests, [TextDelta("3, 7")]])
        events = []
        with patch.object(agent, "_execute_tools", wraps=agent._execute_tools) as dispatch:
            outcome = agent.chat("分别计算", on_event=events.append)
        dispatch.assert_called_once()
        self.assertEqual(dispatch.call_args.args[0], requests)
        self.assertEqual(outcome.tool_calls_completed, 2)
        self.assertEqual([event.sequence for event in events], [1, 2, 3, 4, 5, 6])

    def test_tool_turn_after_clear_uses_fresh_records_events_and_journal(self):
        agent = self.agent([
            [ToolCallRequest("old", "calculator", '{"expression":"1+1"}')], [TextDelta("2")],
            [ToolCallRequest("new", "calculator", '{"expression":"3+4"}')], [TextDelta("7")],
        ])
        first, second = [], []
        agent.chat("第一次计算", on_event=first.append)
        agent.clear_conversation()
        outcome = agent.chat("第二次计算", on_event=second.append)

        self.assertNotEqual(first[0].turn_id, second[0].turn_id)
        self.assertEqual([event.sequence for event in second], [1, 2, 3, 4])
        self.assertEqual({event.turn_id for event in second}, {second[0].turn_id})
        self.assertEqual({event.run_id for event in second}, {self.journal.run_id})
        self.assertEqual([record.call_id for record in outcome.tool_records], ["new"])
        self.assertEqual(outcome.tool_calls_completed, 1)
        start, messages, statuses = agent.history_page_with_statuses(10)
        self.assertEqual((start, statuses), (0, {2: "succeeded"}))
        self.assertEqual(messages[2]["tool_call_id"], "new")
        self.assertEqual(messages[2]["content"], "7")
        entries = [json.loads(line) for line in self.journal.path.read_text("utf-8").splitlines()]
        self.assertEqual(
            [(e["turn_id"], e["event"], e.get("call_id")) for e in entries],
            [
                (turn_id, event, call_id if event.startswith("tool_") else None)
                for turn_id, call_id in ((first[0].turn_id, "old"), (second[0].turn_id, "new"))
                for event in ("turn_started", "tool_started", "tool_finished", "turn_finished")
            ],
        )

    def test_structured_events_precede_matching_callbacks_and_follow_tool_history(self):
        request = plan_request("wait", "waiting_user", "entire_plan")
        agent = self.agent([[request], [TextDelta("请"), TextDelta("确认")]])
        order = []

        def observe(event):
            order.append(event.type)
            if event.type is AgentEventType.TOOL_RESULT:
                message = agent.history()[-1]
                self.assertEqual(message["tool_call_id"], request.id)
                self.assertEqual(message["content"], event.tool_result)
            elif event.type is AgentEventType.PLAN_UPDATED:
                self.assertEqual(event.plan, agent.current_plan)

        outcome = agent.chat(
            "制定计划",
            on_event=observe,
            on_tool_call=lambda call: order.append(("call", call)),
            on_tool_result=lambda call, text, status: order.append(("result", call, text, status)),
            on_text=lambda part: order.append(("text", part)),
        )

        self.assertEqual(outcome.status, RunStatus.WAITING_USER)
        self.assertEqual(outcome.final_text, "请确认")
        self.assertEqual(order, [
            AgentEventType.TURN_STARTED,
            AgentEventType.TOOL_CALL, ("call", request),
            AgentEventType.TOOL_RESULT, AgentEventType.PLAN_UPDATED,
            ("result", request, outcome.tool_records[0].model_result, ToolExecutionStatus.SUCCEEDED),
            AgentEventType.TEXT_DELTA, ("text", "请"),
            AgentEventType.TEXT_DELTA, ("text", "确认"),
        ])
