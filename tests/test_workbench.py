"""工作台协议集成测试。仅使用回环 HTTP、临时档案和脚本模型。"""

import json
import tempfile
import unittest
from dataclasses import replace
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread, current_thread
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.agent import Agent
from deepseek_agent.config import Settings
from deepseek_agent.memory import JsonProjectStore, JsonSessionStore
from deepseek_agent.models import ReasoningDelta, TextDelta, ToolCallRequest
from deepseek_agent.tools import ReadWebPageTool, TavilyExtractClient, ToolRegistry
from deepseek_agent.web.controller import ApprovalGate, PAGE_SIZE, Workbench
from deepseek_agent.web.server import LocalServer


class OfflineModel:
    model_name = "offline"
    available_models = ("offline", "other")

    def __init__(self):
        self.responses = []
        self.calls = 0

    def select_model(self, name):
        if name not in self.available_models:
            raise ValueError("未知模型")
        self.model_name = name

    def stream(self, messages, tools):
        self.calls += 1
        yield from self.responses.pop(0)


class WorkbenchTests(unittest.TestCase):
    def start(self, *, career=False, tools=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.model = OfflineModel()
        self.gate = ApprovalGate(timeout=15)
        settings = Settings(
            "offline",
            "https://example.invalid",
            "offline",
            "PRIVATE_SYSTEM",
            workspace_root=self.root,
            **({"agent_mode": "career"} if career else {}),
        )
        self.agent = Agent(
            settings,
            model=self.model,
            tools=tools,
            confirmer=self.gate,
            session_store=JsonSessionStore(self.root / "sessions"),
            project_store=JsonProjectStore(self.root / "projects.json"),
        )
        self.server = LocalServer(Workbench(self.agent, self.gate))
        thread = Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, **headers):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET" if body is None else "POST", path, body, headers)
        response = conn.getresponse()
        self.addCleanup(response.close)
        return response

    def post(self, route, data=None, **headers):
        flags = {
            "Authorization": "Bearer " + self.server.token,
            "Origin": self.server.origin,
            "Content-Type": "application/json",
            **headers,
        }
        body = json.dumps({} if data is None else data, ensure_ascii=False).encode()
        return self.request("/api/" + route, body, **flags)

    def api(self, route, data=None, *, status=200):
        response = self.post(route, data)
        self.assertEqual(response.status, status)
        self.assertEqual(response.headers.get_content_type(), "application/json")
        return json.loads(response.read())

    def chat(self):
        response = self.post("chat", {"prompt": "运行测试"})
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers.get_content_type(), "application/x-ndjson")
        return response

    def test_api_checks_loopback_host_origin_and_token_before_any_action(self):
        self.start()
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.server.launch_url, self.server.origin + "/#" + self.server.token)
        current = self.agent.session_id
        for headers in [
            {"Authorization": ""},
            {"Authorization": "Bearer incorrect"},
            {"Origin": "https://example.invalid"},
            {"Host": "example.invalid"},
        ]:
            with self.subTest(header=next(iter(headers))):
                result = self.post("state", {"action": "new"}, **headers)
                self.assertEqual(result.status, 403)
                self.assertNotIn(self.server.token.encode(), result.read())
        self.assertEqual(self.api("state")["session_id"], current)
        self.assertEqual(self.model.calls, 0)

    def test_only_public_assets_are_served_without_api_credentials(self):
        self.start()
        for path, mime in [
            ("/", "text/html"),
            ("/app.css", "text/css"),
            ("/app.js", "text/javascript"),
            ("/render.js", "text/javascript"),
        ]:
            with self.subTest(path=path):
                response = self.request(path)
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get_content_type(), mime)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
                body = response.read()
                self.assertTrue(body)
                self.assertNotIn(self.server.token.encode(), body)
        for path in ("/server.py", "/static/app.js", "/api/state", "/missing"):
            self.assertEqual(self.request(path).status, 404)
        self.assertEqual(self.request("/", Host="example.invalid").status, 404)

    def test_invalid_inputs_are_rejected_before_streaming_or_state_changes(self):
        self.start()
        self.assertEqual(self.post("state", **{"Content-Type": "text/plain"}).status, 400)
        self.api("state", [], status=400)
        self.api("chat", {"prompt": "  "}, status=400)
        self.api("reports", status=400)
        for before in (True, -1, 1, "0"):
            self.api("history", {"before": before}, status=400)
        self.assertEqual(self.model.calls, 0)

    def test_history_pages_do_not_return_reasoning_system_prompt_or_tool_arguments(self):
        self.start()
        conversation = self.agent._conversation
        for index in range(PAGE_SIZE):
            conversation.add_user(str(index))
        request = ToolCallRequest("calc", "calculator", '{"expression":"PRIVATE_ARGS"}')
        conversation.add_assistant_tool_calls(
            [request.as_message_dict()], content="计算中", reasoning_content="PRIVATE_REASONING"
        )
        conversation.add_tool_result("calc", "calculator", "42")
        conversation.add_assistant("完成", reasoning_content="PRIVATE_REASONING")
        with patch.object(self.agent, "history", side_effect=AssertionError("不应复制完整历史")):
            newest = self.api("state")
        self.assertEqual(newest["before"], 3)
        self.assertEqual(len(newest["messages"]), PAGE_SIZE)
        earlier = self.api("history", {"before": newest["before"]})
        self.assertEqual(earlier["before"], 0)
        combined = earlier["messages"] + newest["messages"]
        self.assertEqual(
            [m["content"] for m in combined],
            [str(i) for i in range(PAGE_SIZE)] + ["计算中", "42", "完成"],
        )
        self.assertNotIn("PRIVATE_", str((newest, earlier)))
        self.assertNotIn("tool_calls", str(combined))
        self.assertEqual([m["position"] for m in combined], list(range(PAGE_SIZE + 3)))
        self.assertEqual(self.api("history", {"before": 0})["messages"], [])

    def test_stream_session_switch_and_model_selection_preserve_actual_conversation(self):
        self.start()
        self.model.responses = [
            [ReasoningDelta("PRIVATE_REASONING"), TextDelta("第"), TextDelta("一\n行")]
        ]
        first = self.api("state")
        events = [json.loads(line) for line in self.chat()]
        self.assertEqual(
            events,
            [
                {"type": "text", "content": "第"},
                {"type": "text", "content": "一\n行"},
                {"type": "done", "status": "completed"},
            ],
        )
        other = self.api("state", {"action": "new"})
        self.assertNotEqual(first["session_id"], other["session_id"])
        self.assertEqual(other["messages"], [])
        restored = self.api("state", {"action": "load", "value": first["session_id"]})
        self.assertEqual([m["content"] for m in restored["messages"]], ["运行测试", "第一\n行"])
        self.assertNotIn("PRIVATE_", str(restored))
        selected = self.api("state", {"action": "model", "value": "other"})
        self.assertEqual(selected["model"], "other")
        self.api("state", {"action": "model", "value": "missing"}, status=400)
        self.assertEqual(self.api("state")["model"], "other")
        self.assertEqual(self.model.calls, 1)

    def pending_write(self):
        self.model.responses = [
            [
                ToolCallRequest(
                    "write", "write_text_file", '{"path":"out.txt","content":"PRIVATE_TEXT"}'
                )
            ],
            [TextDelta("结束")],
        ]
        stream = self.chat()
        started = json.loads(stream.readline())
        self.assertEqual(started, {"type": "tool", "id": "write", "name": "write_text_file"})
        pending = json.loads(stream.readline())
        self.assertEqual(pending["type"], "confirm")
        self.assertIn("PRIVATE_TEXT", pending["detail"])
        self.assertFalse((self.root / "out.txt").exists())
        return stream, pending["id"]

    def test_approval_is_single_use_and_session_changes_are_rejected_while_busy(self):
        self.start()
        stream, ticket = self.pending_write()
        self.api("chat", {"prompt": "并发"}, status=409)
        self.api("state", {"action": "new"}, status=409)
        self.api("confirm", {"id": "expired", "allow": True}, status=400)
        self.api("confirm", {"id": ticket, "allow": "yes"}, status=400)
        decision = {"id": ticket, "allow": True}
        self.assertTrue(self.api("confirm", decision)["ok"])
        self.api("confirm", decision, status=400)
        result, text, done = [json.loads(line) for line in stream]
        self.assertEqual(
            (result["type"], result["id"], result["status"]), ("result", "write", "succeeded")
        )
        self.assertEqual(text["content"], "结束")
        self.assertEqual(done["status"], "completed")
        self.assertEqual((self.root / "out.txt").read_text(encoding="utf-8"), "PRIVATE_TEXT")
        self.assertNotIn("PRIVATE_TEXT", str(self.api("history")))
        self.assertEqual(self.model.calls, 2)

    def test_cancel_unblocks_pending_approval_and_invalidates_ticket(self):
        self.start()
        stream, ticket = self.pending_write()
        self.assertTrue(self.api("cancel")["ok"])
        events = [json.loads(line) for line in stream]
        self.assertEqual(events[-1], {
            "type": "done", "status": "cancelled", "history_preserved": True,
        })
        self.api("confirm", {"id": ticket, "allow": True}, status=400)
        self.assertFalse((self.root / "out.txt").exists())
        self.assertEqual(self.model.calls, 1)
        self.assertEqual([json.loads(line)["type"] for line in self.chat()], ["text", "done"])

    def test_stop_during_approval_keeps_prior_write_and_cancels_the_rest_of_batch(self):
        self.start()
        self.model.responses = [[
            ToolCallRequest(name, "write_text_file", json.dumps({
                "path": name + ".txt", "content": name,
            }))
            for name in ("first", "second", "third")
        ]]
        stream = self.post("chat", {"prompt": "分三次写入", "request_id": "batch"})
        self.assertEqual(json.loads(stream.readline())["id"], "first")
        first = json.loads(stream.readline())
        self.assertEqual(first["type"], "confirm")
        self.api("confirm", {"id": first["id"], "allow": True})
        self.assertEqual(json.loads(stream.readline())["status"], "succeeded")
        self.assertEqual(json.loads(stream.readline())["id"], "second")
        pending = json.loads(stream.readline())
        self.assertEqual(pending["type"], "confirm")
        self.api("cancel", {"request_id": "batch"})
        rest = [json.loads(line) for line in stream]
        self.assertFalse(any(event["type"] == "confirm" for event in rest))
        self.assertEqual(rest[-1], {
            "type": "done", "status": "cancelled", "history_preserved": True,
        })
        self.api("confirm", {"id": pending["id"], "allow": True}, status=400)
        self.assertEqual((self.root / "first.txt").read_text(encoding="utf-8"), "first")
        for name in ("second", "third"):
            self.assertFalse((self.root / (name + ".txt")).exists())
        self.assertEqual(self.model.calls, 1)
        history = self.api("history")["messages"]
        self.assertEqual(
            [m["status"] for m in history if m["role"] == "tool"],
            ["succeeded", "rejected", "skipped"],
        )
        self.assertNotIn("third", [event.get("id") for event in rest])

    def test_stop_after_page_dispatch_distinguishes_unknown_result_from_skipped_page(self):
        workers = []

        def stop_in_transport(body, headers, timeout_seconds):
            workers.append(current_thread())
            self.gate.cancel()
            return b'{"results":[]}'

        client = TavilyExtractClient("offline", transport=stop_in_transport)
        self.start(tools=ToolRegistry([ReadWebPageTool("offline", client=client)]))
        self.model.responses = [[
            ToolCallRequest(name, "read_web_page", json.dumps({
                "urls": [f"https://{name}.example.org/"], "question": "PRIVATE_REQUEST"
            })) for name in ("one", "two")
        ]]
        events = [json.loads(line) for line in self.chat()]
        for worker in workers:
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
        self.assertEqual(len(workers), 1)
        self.assertEqual(events[-1]["status"], "cancelled")
        history = self.api("history")["messages"]
        self.assertEqual([m["status"] for m in history if m["role"] == "tool"],
                         ["result_unknown", "skipped"])
        self.assertNotIn("PRIVATE_REQUEST", str((events, history)))

    def test_interrupted_history_survives_paging_and_session_switch_with_reused_ids(self):
        self.start()
        workbench = self.server.workbench
        session_id = self.agent.session_id
        calc = ToolCallRequest("shared", "calculator", '{"expression":"6*7"}')
        self.model.responses = [
            [calc],
            [
                ReasoningDelta("PRIVATE_REASONING"),
                ToolCallRequest("second", "calculator", '{"expression":"4+5"}'),
                ToolCallRequest("shared", "calculator", '{"expression":"PRIVATE_ARGS"}'),
                *[ToolCallRequest(str(i), "calculator", "{}") for i in range(PAGE_SIZE)],
            ],
        ]
        events = []

        def stop_in_second_batch(event):
            events.append(event)
            if event["type"] == "result" and event["id"] == "second":
                workbench.request("cancel", {"request_id": "batch"})

        with patch.object(self.agent, "history", side_effect=AssertionError("不应复制完整历史")):
            result = workbench.chat(
                {"prompt": "分两批", "request_id": "batch"}, lambda: None, stop_in_second_batch
            )
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual([e["id"] for e in events if e["type"] == "result"], ["shared", "second"])
        self.api("state", {"action": "new"})
        self.model.responses = [
            [ToolCallRequest("shared", "calculator", "{}")], [TextDelta("已结束")]
        ]
        list(self.chat())
        other = self.api("history")["messages"]
        self.assertEqual([m["status"] for m in other if m["role"] == "tool"], ["failed"])

        latest = self.api("state", {"action": "load", "value": session_id})
        self.assertGreater(latest["before"], 0)
        older = self.api("history", {"before": latest["before"]})
        rows = older["messages"] + latest["messages"]
        self.assertEqual(
            [m["status"] for m in rows if m["role"] == "tool"],
            ["succeeded", "succeeded"] + ["skipped"] * (PAGE_SIZE + 1),
        )
        self.assertNotIn("PRIVATE_", str((events, rows)))
        self.assertNotIn("tool_call_id", str(rows))

    def test_failure_after_recording_before_event_retains_result_and_skipped_status(self):
        self.start()
        self.model.responses = [[
            ToolCallRequest("a", "calculator", '{"expression":"1+1"}'),
            ToolCallRequest("b", "calculator", '{"expression":"PRIVATE_ARGS"}'),
        ]]
        with patch.object(self.agent, "_record_tool_finished", side_effect=OSError("PRIVATE_LOG")):
            events = [json.loads(line) for line in self.chat()]
        self.assertEqual([event["type"] for event in events], ["tool", "error"])
        self.assertTrue(events[-1]["history_preserved"])
        messages = self.api("history")["messages"]
        self.assertEqual([m["status"] for m in messages if m["role"] == "tool"],
                         ["succeeded", "skipped"])
        self.assertNotIn("PRIVATE_", str((events, messages)))

    def test_failure_while_closing_interrupted_batch_does_not_invite_a_duplicate_run(self):
        self.start()
        self.model.responses = [[ToolCallRequest("calc", "calculator", '{"expression":"1+1"}')]]
        with (
            patch.object(self.agent, "_record_tool_finished", side_effect=OSError("PRIVATE_LOG")),
            patch.object(self.agent, "_close_interrupted_batch", side_effect=ValueError("PRIVATE_END")),
        ):
            events = [json.loads(line) for line in self.chat()]
        self.assertIsNone(self.agent.last_turn_outcome)
        self.assertTrue(events[-1]["history_preserved"])
        self.assertNotIn("PRIVATE_", str(events))
        self.assertFalse(self.server.workbench._statuses)

    def test_chat_start_failure_cannot_reuse_previous_retained_outcome(self):
        self.start()
        self.model.responses = [
            [ToolCallRequest("a", "calculator", '{"expression":"3+4"}')], [TextDelta("7")]
        ]
        with patch.object(self.agent, "_save_completed_turn", side_effect=OSError("PRIVATE_LOG")):
            first = [json.loads(line) for line in self.chat()]
        self.assertTrue(first[-1]["history_preserved"])
        workbench = self.server.workbench
        previous = self.api("history")
        with patch.object(self.agent, "chat", side_effect=RuntimeError("PRIVATE_PROVIDER")):
            events = [json.loads(line) for line in self.chat()]
        self.assertFalse(events[-1]["history_preserved"])
        self.assertEqual(self.api("history"), previous)
        self.assertIsNone(self.gate.emit)
        self.assertEqual(len(workbench._statuses), 1)

    def test_interrupted_batch_keeps_only_the_latest_statuses_at_the_cache_limit(self):
        self.start()
        workbench = self.server.workbench
        self.model.responses = [[
            ToolCallRequest(str(i), "calculator", '{"expression":"1+1"}') for i in range(5)
        ]]

        def stop_after_first(event):
            if event["type"] == "result":
                workbench.request("cancel", {})

        with patch("deepseek_agent.web.controller.STATUS_LIMIT", 3):
            workbench.chat({"prompt": "停止后续步骤"}, lambda: None, stop_after_first)
        self.assertEqual(len(workbench._statuses), 3)
        messages = self.api("history")["messages"]
        self.assertEqual(
            [m["status"] for m in messages if m["role"] == "tool"],
            [None, None, "skipped", "skipped", "skipped"],
        )

    def test_empty_file_and_reused_id_keep_distinct_statuses_until_eviction(self):
        self.start()
        (self.root / "empty.txt").touch()
        self.model.responses = [
            [ToolCallRequest("id", "read_text_file", '{"path":"empty.txt"}')], [TextDelta("空")],
            [ToolCallRequest("id", "calculator", "{}")], [TextDelta("失败")],
            [ToolCallRequest("id", "calculator", '{"expression":"1+1"}')], [TextDelta("2")],
        ]
        with patch("deepseek_agent.web.controller.STATUS_LIMIT", 2):
            for expected in (["succeeded"], ["succeeded", "failed"], [None, "failed", "succeeded"]):
                list(self.chat())
                rows = [m for m in self.api("history")["messages"] if m["role"] == "tool"]
                self.assertEqual([m["status"] for m in rows], expected)
                self.assertEqual(rows[0]["content"], "")

    def test_statuses_require_a_complete_match_with_the_latest_retained_turn(self):
        self.start()
        workbench = self.server.workbench
        self.model.responses = [
            [ToolCallRequest("a", "calculator", '{"expression":"2+2"}'),
             ToolCallRequest("b", "calculator", '{"expression":"2+3"}')],
            [TextDelta("完成")],
        ]
        list(self.chat())
        outcome = self.agent.last_turn_outcome
        first, last = outcome.tool_records
        workbench._statuses.clear()
        for invalid in (
            replace(outcome, session_id="other"),
            replace(outcome, history_preserved=False),
            replace(outcome, tool_records=(replace(first, call_id="wrong"), last)),
            replace(outcome, tool_records=(replace(first, tool_name="wrong"), last)),
            replace(outcome, tool_records=(replace(first, model_result="wrong"), last)),
        ):
            workbench._remember_statuses(invalid)
            self.assertFalse(workbench._statuses)
        self.agent._conversation.add_user("下一轮")
        workbench._remember_statuses(outcome)
        self.assertFalse(workbench._statuses)

    def test_page_change_during_status_lookup_does_not_replace_terminal_event(self):
        self.start()
        self.model.responses = [
            [ToolCallRequest("id", "calculator", '{"expression":"1+1"}')], [TextDelta("2")]
        ]
        with patch.object(self.agent, "history_page", side_effect=ValueError("PRIVATE_PAGE")):
            result = self.server.workbench.chat({"prompt": "计算"}, lambda: None, lambda _: None)
        self.assertEqual(result, {"type": "done", "status": "completed"})
        self.assertFalse(self.server.workbench._statuses)

    def test_denial_leaves_file_untouched_and_returns_result_to_model(self):
        self.start()
        stream, ticket = self.pending_write()
        self.api("confirm", {"id": ticket, "allow": False})
        events = [json.loads(line) for line in stream]
        self.assertEqual(events[0]["status"], "rejected")
        self.assertEqual(events[-1]["status"], "completed")
        self.assertFalse((self.root / "out.txt").exists())
        messages = self.api("state")["messages"]
        self.assertEqual(next(m for m in messages if m["role"] == "tool")["status"], "rejected")

    def test_stale_tab_cannot_act_in_a_different_session(self):
        self.start()
        previous = self.api("state")["session_id"]
        current = self.api("state", {"action": "new"})["session_id"]
        for route, data in [
            ("history", {"before": 0}), ("chat", {"prompt": "not for this tab"}),
            ("state", {"action": "model", "value": "other"}),
        ]:
            self.api(route, dict(data, expected_session_id=previous), status=409)
        self.assertEqual(self.api("state")["session_id"], current)
        self.assertEqual(self.model.calls, 0)
        self.assertEqual(self.model.model_name, "offline")

    def test_stop_from_last_text_event_rolls_back_this_request(self):
        self.start()
        self.model.responses = [[TextDelta("最后一段")]]
        workbench = self.server.workbench

        def stop_on_text(event):
            if event["type"] == "text":
                workbench.request("cancel", {"request_id": "current"})

        result = workbench.chat({"prompt": "发言", "request_id": "current"}, lambda: None, stop_on_text)
        self.assertEqual(result, {"type": "done", "status": "cancelled", "history_preserved": False})
        self.assertEqual(self.agent.history(), [])
        self.assertEqual(self.model.calls, 1)

    def test_delayed_stop_cannot_cancel_next_chat(self):
        self.start()
        self.model.responses = [[ToolCallRequest(
            "write", "write_text_file", '{"path":"x.txt","content":"x"}'
        )]]
        response = self.post("chat", {"prompt": "写入", "request_id": "current"})
        self.assertEqual(json.loads(response.readline())["type"], "tool")
        self.assertEqual(json.loads(response.readline())["type"], "confirm")
        self.api("cancel", {"request_id": "old"}, status=409)
        self.api("cancel", {}, status=409)
        self.assertFalse(self.gate.cancelled.is_set())
        self.api("cancel", {"request_id": "current"})
        terminal = [json.loads(line) for line in response][-1]
        self.assertEqual(terminal["status"], "cancelled")
        self.assertTrue(terminal["history_preserved"])
        self.assertFalse((self.root / "x.txt").exists())

    def test_failure_after_tool_execution_never_copies_exception_into_history(self):
        self.start()
        self.model.responses = [[ToolCallRequest("calc", "calculator", '{"expression":"1+1"}')]]
        with patch.object(self.agent, "_save_completed_turn", side_effect=OSError("PRIVATE_PATH")):
            self.model.responses.append([TextDelta("2")])
            events = [json.loads(line) for line in self.chat()]
        self.assertTrue(events[-1]["history_preserved"])
        self.assertNotIn("PRIVATE_PATH", str(self.api("state")))
        self.assertNotIn("PRIVATE_PATH", str(events))

    def test_unexpected_error_does_not_expose_provider_details(self):
        self.start()
        with patch.object(self.agent, "chat", side_effect=RuntimeError("PRIVATE_PROVIDER")):
            events = [json.loads(line) for line in self.chat()]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "error")
        self.assertFalse(events[0]["history_preserved"])
        self.assertNotIn("PRIVATE_PROVIDER", str(events))
        self.assertIsNone(self.gate.emit)
        self.assertEqual(self.api("state")["messages"], [])

    def test_career_reports_expose_status_and_rendered_preview_without_source_quotes(self):
        self.start(career=True)
        store = self.agent._career.store
        resume = store.import_document("resume", "合成简历", "PRIVATE_RESUME")
        fact = store.save_fact(
            key="技能",
            category="skill",
            statement="单元测试",
            source_id=resume["id"],
            source_quote="PRIVATE_RESUME",
        )
        review = store.save_review(
            resume_id=resume["id"],
            job_id=None,
            title="报告",
            changes=[],
            findings=[{"text": "补充测试过程", "evidence_fact_ids": [fact["id"]]}],
        )
        self.assertTrue(self.api("state")["career"])
        entry = self.api("reports")["reports"][0]
        self.assertEqual(
            entry, {"id": review["id"], "title": "报告", "status": "draft", "stale": False}
        )
        preview = self.api("reports", {"id": entry["id"]})
        self.assertIn("补充测试过程", preview["content"])
        self.assertNotIn("PRIVATE_RESUME", str(preview))
        store.forget_fact(fact["id"])
        self.assertTrue(self.api("reports", {"id": entry["id"]})["stale"])
        self.api("reports", {"id": "missing"}, status=400)
        self.assertEqual(self.model.calls, 0)
