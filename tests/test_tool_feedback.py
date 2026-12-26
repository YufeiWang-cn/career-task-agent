"""用脚本模型验证工具失败后的纠错、重复调用保护与轮次边界。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.agent import Agent, AgentCancelledError
from deepseek_agent.config import Settings
from deepseek_agent.memory import JsonProjectStore, JsonSessionStore
from deepseek_agent.models import TextDelta, ToolCallRequest
from deepseek_agent.runtime import RunStatus
from deepseek_agent.tool_execution import ToolExecutionStatus as Status
from deepseek_agent.tools import Tool, ToolEffect, ToolExecutionError, ToolRegistry
from test_runtime_regressions import ScriptedModel


class Probe(Tool):
    name = "probe"
    description = "离线工具"
    parameters = {}

    def __init__(self):
        self.calls = []

    def execute(self, arguments):
        self.calls.append(arguments)
        if arguments.get("fail"):
            raise ToolExecutionError(
                "PRIVATE_ERROR", side_effect_possible=bool(arguments.get("write"))
            )
        return "ok"


class ToolFeedbackTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.sessions = JsonSessionStore(self.root / "sessions")
        self.probe = Probe()
        self.confirmer = Mock()
        self.confirmer.confirm.return_value = True

    def agent(self, responses, **settings):
        self.model = ScriptedModel(responses)
        return Agent(
            Settings(
                "offline",
                "https://example.invalid",
                "offline",
                "system",
                workspace_root=self.root,
                **settings,
            ),
            model=self.model,
            tools=ToolRegistry([self.probe]),
            confirmer=self.confirmer,
            session_store=self.sessions,
            project_store=JsonProjectStore(self.root / "projects.json"),
        )

    def system(self, index):
        return self.model.requests[index][0]["content"]

    def test_corrected_arguments_reset_repeated_failure_and_keep_messages_paired(self):
        original = '{"fail":true, "item":{"a":"PRIVATE_ARG", "b":2}}'
        reordered = '{"item":{"b":2,"a":"PRIVATE_ARG"},"fail":true}'
        calls = [
            ToolCallRequest(str(i), "probe", args)
            for i, args in enumerate([original, reordered, original, '{"fail":false}', original])
        ]
        agent = self.agent([[call] for call in calls] + [[TextDelta("done")]])
        events = []
        outcome = agent.chat("check", on_event=events.append)
        self.assertEqual(len(self.probe.calls), 4)
        self.assertEqual(len(self.model.requests), 6)
        self.assertEqual(outcome.steps_completed, 6)
        self.assertEqual(
            [r.status for r in outcome.tool_records],
            [
                Status.FAILED,
                Status.FAILED,
                Status.SKIPPED,
                Status.SUCCEEDED,
                Status.FAILED,
            ],
        )
        self.assertFalse(outcome.tool_records[2].execution_started)
        self.assertEqual(
            tuple(e.tool_record for e in events if e.tool_record), outcome.tool_records
        )
        self.assertIn("[工具反馈]", self.system(1))
        self.assertIn("连续失败", self.system(2))
        self.assertIn("连续失败", self.system(3))
        self.assertNotIn("[工具反馈]", self.system(4))
        self.assertNotIn("连续失败", self.system(5))
        for i in range(len(self.model.requests)):
            self.assertNotIn("PRIVATE", self.system(i))
        saved = self.sessions.load(agent.session_id).messages
        self.assertNotIn("[工具反馈]", str(saved))
        results = [m for m in saved if m["role"] == "tool"]
        self.assertEqual([m["tool_call_id"] for m in results], [c.id for c in calls])
        self.assertEqual(
            [m["content"] for m in results], [r.model_result for r in outcome.tool_records]
        )

    def test_rejection_blocks_repeated_confirmation_until_next_user_turn(self):
        self.probe.requires_confirmation = True
        self.confirmer.confirm.side_effect = [False, True]
        agent = self.agent(
            [
                [
                    ToolCallRequest("deny", "probe", "{}"),
                    ToolCallRequest("retry", "probe", " { } "),
                ],
                [TextDelta("stopped")],
                [ToolCallRequest("fresh", "probe", "{}")],
                [TextDelta("done")],
            ]
        )
        outcome = agent.chat("try")
        self.assertEqual(
            [r.status for r in outcome.tool_records], [Status.REJECTED, Status.SKIPPED]
        )
        self.assertIn("拒绝", self.system(1))
        self.assertEqual(self.confirmer.confirm.call_count, 1)
        self.assertEqual(self.probe.calls, [])
        self.assertEqual(agent.chat("try again").tool_records[0].status, Status.SUCCEEDED)
        self.assertNotIn("[工具反馈]", self.system(2))
        self.assertEqual(self.confirmer.confirm.call_count, 2)

    def test_other_tool_or_arguments_start_a_new_failure_streak(self):
        requests = [
            ToolCallRequest("first", "missing", "{}"),
            ToolCallRequest("second", "missing", "{}"),
            ToolCallRequest("other", "PRIVATE_TOOL", "{}"),
            ToolCallRequest("changed", "PRIVATE_TOOL", '{"id":1}'),
            ToolCallRequest("again", "PRIVATE_TOOL", '{"id":1}'),
            ToolCallRequest("blocked", "PRIVATE_TOOL", '{"id":1}'),
        ]
        agent = self.agent([requests, [TextDelta("done")]])
        outcome = agent.chat("check")
        self.assertEqual(
            [r.status for r in outcome.tool_records], [Status.FAILED] * 5 + [Status.SKIPPED]
        )
        self.assertNotIn("PRIVATE_TOOL", self.system(1))

    def test_unknown_write_is_not_replayed_even_after_other_success(self):
        self.probe.effect = ToolEffect.REVERSIBLE_WRITE
        self.probe.requires_confirmation = True
        args = '{"fail":true,"write":true}'
        agent = self.agent(
            [
                [ToolCallRequest("unknown", "probe", args)],
                [ToolCallRequest("other", "probe", "{}")],
                [ToolCallRequest("repeat", "probe", args)],
                [TextDelta("verify")],
            ]
        )
        outcome = agent.chat("write")
        self.assertEqual(
            [r.status for r in outcome.tool_records],
            [
                Status.RESULT_UNKNOWN,
                Status.SUCCEEDED,
                Status.SKIPPED,
            ],
        )
        self.assertTrue(outcome.tool_records[0].may_have_side_effect)
        self.assertFalse(outcome.tool_records[-1].may_have_side_effect)
        self.assertEqual(len(self.probe.calls), 2)
        self.assertEqual(self.confirmer.confirm.call_count, 2)
        self.assertIn("核对", self.system(1))
        self.assertIn("核对", self.system(3))

    def test_cancel_after_skipping_malformed_request_preserves_records_and_resets_streak(self):
        calls = [ToolCallRequest(str(i), "probe", "{") for i in range(4)]
        agent = self.agent([calls[:3], [calls[3]], [TextDelta("done")]])
        stopped = []
        with self.assertRaises(AgentCancelledError):
            agent.chat(
                "try",
                on_tool_result=lambda request, result, status: stopped.append(status),
                should_cancel=lambda: Status.SKIPPED in stopped,
            )
        self.assertEqual(stopped, [Status.FAILED, Status.FAILED, Status.SKIPPED])
        self.assertEqual(agent.last_turn_outcome.status, RunStatus.CANCELLED)
        self.assertEqual(agent.chat("retry").tool_records[0].status, Status.FAILED)
        self.assertNotIn("[工具反馈]", self.system(1))
        self.assertIn("JSON", self.system(2))
        self.assertEqual(self.probe.calls, [])

    def test_failure_does_not_override_finalization(self):
        agent = self.agent(
            [
                [ToolCallRequest("bad", "probe", '{"fail":true}')],
                [TextDelta("incomplete")],
            ],
            max_agent_steps=1,
        )
        self.assertEqual(agent.chat("try").steps_completed, 2)
        self.assertNotIn("[工具反馈]", self.system(1))
        self.assertIn("只能收尾", self.model.requests[1][-1]["content"])
