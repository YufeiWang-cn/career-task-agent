"""验证会话文件的保存、恢复、排序和兼容性。"""

import json
import tempfile
import unittest
from pathlib import Path

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.memory import JsonSessionStore, Session, SessionStoreError


class JsonSessionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        self.store = JsonSessionStore(self.directory)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_save_and_load_preserve_tool_messages(self) -> None:
        messages = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "1+1"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "calculator",
                            "arguments": '{"expression":"1+1"}',
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "call_1",
                "name": "calculator",
                "content": "2",
            },
        ]
        session = Session.create(messages, title="计算")
        session.move_to_project("project-1")

        self.store.save(session)
        loaded = self.store.load(session.id[:8])

        self.assertEqual(loaded.id, session.id)
        self.assertEqual(loaded.messages, messages)
        self.assertEqual(loaded.project_id, "project-1")
        self.assertTrue(loaded.created_at.endswith("+08:00"))

    def test_session_from_dictionary_isolated_unless_the_decoder_transfers_ownership(self) -> None:
        original = Session.create([{"role": "system", "content": "system"}])
        payload = original.to_dict()
        copied = Session.from_dict(payload)
        copied.messages[0]["content"] = "外部修改"
        self.assertEqual(original.messages[0]["content"], "system")

        decoded = json.loads(json.dumps(payload))
        owned = Session.from_dict(decoded, copy_messages=False)
        self.assertIs(owned.messages, decoded["messages"])
        self.assertEqual(owned, original)

    def test_old_session_without_project_id_remains_compatible(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        data = session.to_dict()
        data.pop("project_id")
        (self.directory / f"{session.id}.json").write_text(
            json.dumps(data, ensure_ascii=False),
            encoding="utf-8",
        )

        loaded = self.store.load(session.id)

        self.assertIsNone(loaded.project_id)

    def test_rename_and_move_session(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)

        renamed = self.store.rename(session.id, "新的名称")
        moved = self.store.move_to_project(session.id, "project-1")

        self.assertEqual(renamed.title, "新的名称")
        self.assertEqual(moved.project_id, "project-1")
        self.assertEqual(self.store.load(session.id).title, "新的名称")

    def test_sessions_are_sorted_by_updated_time(self) -> None:
        older = Session.create([{"role": "system", "content": "system"}])
        newer = Session.create([{"role": "system", "content": "system"}])
        older.updated_at = "2026-01-01T00:00:00+00:00"
        newer.updated_at = "2026-02-01T00:00:00+00:00"
        self.store.save(older)
        self.store.save(newer)

        sessions = self.store.list_sessions()

        self.assertEqual([session.id for session in sessions], [newer.id, older.id])

    def test_list_sessions_cache_refreshes_after_save(self) -> None:
        """缓存命中提速的同时，保存后的修改必须立刻可见。"""
        session = Session.create([{"role": "system", "content": "system"}])
        session.title = "旧标题"
        self.store.save(session)
        self.assertEqual(self.store.list_sessions()[0].title, "旧标题")

        session.title = "新标题"
        self.store.save(session)

        self.assertEqual(self.store.list_sessions()[0].title, "新标题")
        self.assertEqual(self.store.load(session.id).title, "新标题")

    def test_load_returns_exclusive_object_not_shared_with_cache(self) -> None:
        """load 的对象被原地修改后不得污染 list_sessions 的缓存视图。"""
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)
        self.store.list_sessions()  # 填充缓存

        loaded = self.store.load(session.id)
        loaded.title = "被调用方修改的标题"
        loaded.move_to_project("should-not-leak")

        self.assertEqual(self.store.list_sessions()[0].title, session.title)
        self.assertIsNone(self.store.list_sessions()[0].project_id)

    def test_sessions_with_mixed_offsets_sort_by_actual_instant(self) -> None:
        earlier = Session.create([{"role": "system", "content": "system"}])
        later = Session.create([{"role": "system", "content": "system"}])
        earlier.updated_at = "2026-01-01T00:30:00+08:00"
        later.updated_at = "2025-12-31T17:00:00+00:00"
        self.store.save(earlier)
        self.store.save(later)

        sessions = self.store.list_sessions()

        self.assertEqual([session.id for session in sessions], [later.id, earlier.id])

    def test_delete_accepts_short_id(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)

        deleted_id = self.store.delete(session.id[:8])

        self.assertEqual(deleted_id, session.id)
        with self.assertRaises(SessionStoreError):
            self.store.load(session.id)

    def test_corrupt_file_does_not_break_session_listing(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)
        (self.directory / "bad.json").write_text("{not json", encoding="utf-8")

        sessions = self.store.list_sessions()

        self.assertEqual([item.id for item in sessions], [session.id])

    def test_invalid_documents_are_isolated_and_repaired_file_can_be_loaded(self) -> None:
        healthy = Session.create([{"role": "system", "content": "system"}])
        self.store.save(healthy)
        other = Session.create(healthy.messages, title="修复后的会话")
        path = self.directory / f"{other.id}.json"
        for kind, raw in (
            ("null", b"null"), ("boolean", b"true"), ("number", b"42"),
            ("deep", b"[" * 1300 + b"0" + b"]" * 1300),
        ):
            with self.subTest(kind=kind):
                path.write_bytes(raw)
                with self.assertLogs("deepseek_agent.memory.json_store", level="WARNING"):
                    self.assertEqual(self.store.list_sessions(), [healthy])
                with self.assertRaises(SessionStoreError):
                    self.store.load(other.id)
                self.assertEqual(path.read_bytes(), raw)

        path.write_text(json.dumps(other.to_dict()), encoding="utf-8")
        self.assertCountEqual(self.store.list_sessions(), [healthy, other])
        self.assertEqual(self.store.load(other.id), other)

    def test_invalid_message_structures_are_rejected_before_render_or_snapshot(self) -> None:
        system = {"role": "system", "content": "system"}
        session = Session.create([system])
        path = self.directory / f"{session.id}.json"
        for messages in (
            [], [{"role": "user", "content": "缺少系统消息"}],
            [system, {"role": "assistant", "tool_calls": 1}],
            [system, {"role": "assistant", "tool_calls": [None]}],
            [system, {"role": "assistant", "tool_calls": [{"id": "a", "function": None}]}],
            [system, {"role": "tool", "tool_call_id": []}],
        ):
            with self.subTest(messages=messages):
                path.write_text(json.dumps({**session.to_dict(), "messages": messages}), "utf-8")
                with self.assertRaises(SessionStoreError):
                    self.store.load(session.id)

        # 解码器可读的深层扩展字段也可能使后续消息副本创建失败。
        data = session.to_dict()
        data["messages"][0]["extra"] = "nested"
        raw = json.dumps(data).replace('"nested"', "[" * 550 + "0" + "]" * 550)
        path.write_text(raw, "utf-8")
        with self.assertLogs("deepseek_agent.memory.json_store", level="WARNING"):
            self.assertEqual(self.store.list_sessions(), [])
        with self.assertRaises(SessionStoreError):
            self.store.load(session.id)

    def test_invalid_plan_value_is_not_exposed_in_log_or_load_error(self) -> None:
        healthy = Session.create([{"role": "system", "content": "system"}])
        self.store.save(healthy)
        other = Session.create(healthy.messages)
        secret = "private-plan-marker"
        data = other.to_dict()
        data["plan"] = {"steps": [
            {"step": "准备", "status": secret},
            {"step": "核对", "status": "pending"},
        ]}
        path = self.directory / f"{other.id}.json"
        raw = json.dumps(data).encode("utf-8")
        path.write_bytes(raw)

        with self.assertLogs("deepseek_agent.memory.json_store", level="WARNING") as logs:
            self.assertEqual(self.store.list_sessions(), [healthy])
        with self.assertRaises(SessionStoreError) as error:
            self.store.load(other.id)
        self.assertNotIn(secret, "\n".join(logs.output))
        self.assertNotIn(secret, str(error.exception))
        self.assertEqual(path.read_bytes(), raw)

        data["plan"]["steps"][0]["status"] = "in_progress"
        data["plan"]["revision"] = True
        path.write_text(json.dumps(data), "utf-8")
        with self.assertRaises(SessionStoreError):
            self.store.load(other.id)

    def test_saved_json_does_not_contain_api_key(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)

        data = json.loads((self.directory / f"{session.id}.json").read_text("utf-8"))

        self.assertNotIn("api_key", data)


if __name__ == "__main__":
    unittest.main()
