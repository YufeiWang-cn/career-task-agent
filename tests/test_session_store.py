"""验证会话文件的保存、恢复、排序和兼容性。"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.memory import JsonSessionStore, Session, SessionListChangedError, SessionStoreError
from deepseek_agent.memory import json_store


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

    def test_replacement_during_scan_does_not_cache_old_content_as_new(self) -> None:
        for peer in (False, True):
            with self.subTest(peer=peer):
                reader = JsonSessionStore(self.directory / str(peer))
                writer = JsonSessionStore(reader.directory) if peer else reader
                session = Session.create([{"role": "system", "content": "system"}], title="旧")
                reader.save(session)
                replacement = session.snapshot()
                replacement.title = "保存后的标题"
                read = reader._read_session
                replaced = False

                def replace_after_read(path: Path):
                    nonlocal replaced
                    result = read(path)
                    if not replaced:
                        replaced = True
                        writer.save(replacement)
                    return result

                with patch.object(reader, "_read_session", side_effect=replace_after_read):
                    reader.list_sessions()
                self.assertTrue(replaced)
                self.assertEqual(reader.load(session.id), replacement)
                self.assertEqual(reader.list_sessions(), [replacement])

    def test_external_replacement_with_same_size_and_mtime_refreshes_cache_once(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}], title="旧标题")
        self.store.save(session)
        path = self.directory / f"{session.id}.json"
        original = path.stat()
        self.assertEqual(self.store.list_sessions(), [session])

        replacement = session.snapshot()
        replacement.title = "新标题"
        JsonSessionStore(self.directory).save(replacement)
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
        current = path.stat()
        self.assertEqual(current.st_size, original.st_size)
        self.assertEqual(current.st_mtime_ns, original.st_mtime_ns)

        self.assertEqual(self.store.list_sessions(), [replacement])
        with patch.object(self.store, "_read_session", wraps=self.store._read_session) as read:
            self.assertEqual(self.store.list_sessions(), [replacement])
            read.assert_not_called()

    def test_continuous_replacement_retries_once_and_does_not_cache_unstable_read(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)
        read = self.store._read_session
        writer = JsonSessionStore(self.directory)
        titles = iter(("第二版", "第三版"))

        def replace_each_time(path):
            result = read(path)
            session.title = next(titles)
            writer.save(session)
            return result

        with patch.object(self.store, "_read_session", side_effect=replace_each_time) as scan:
            self.store.list_sessions()
            self.assertEqual(scan.call_count, 2)
        self.assertNotIn(session.id, self.store._cache)
        self.assertEqual(self.store.list_sessions(), [session])

    def test_late_scan_cannot_displace_a_newer_cached_session(self) -> None:
        original = Session.create([{"role": "system", "content": "system"}], title="第一版")
        self.store.save(original)
        writer = JsonSessionStore(self.directory)
        version_of = json_store._path_version
        refreshed = []

        def finish_new_scan_before_publish(path):
            version = version_of(path)
            if not refreshed:
                writer.rename(original.id, "第二版")
                with patch.object(json_store, "_path_version", version_of):
                    refreshed.extend(self.store.list_sessions())
            return version

        with patch.object(json_store, "_path_version", finish_new_scan_before_publish):
            self.store.list_sessions()
        self.assertEqual(refreshed[0].title, "第二版")
        self.assertIs(self.store.list_sessions()[0], refreshed[0])

    def test_conditional_save_rechecks_after_writing_temporary_file(self) -> None:
        original = Session.create([{"role": "system", "content": "system"}], project_id="first")
        self.store.save(original)
        expected = self.store.load(original.id)
        candidate = expected.snapshot()
        candidate.move_to_project(None)
        peer = JsonSessionStore(self.directory)
        write = Path.write_text
        edited = False

        def intervene(path, *args, **kwargs):
            nonlocal edited
            result = write(path, *args, **kwargs)
            if not edited:
                edited = True
                peer.move_to_project(original.id, "second")
            return result

        with patch.object(Path, "write_text", new=intervene):
            with self.assertRaisesRegex(SessionStoreError, "未覆盖"):
                self.store.save(candidate, expected_session=expected)
        self.assertEqual(self.store.load(original.id).project_id, "second")
        self.assertEqual(list(self.directory.glob("*.tmp")), [])

    def test_list_delete_refuses_missing_ambiguous_and_retargeted_ids(self) -> None:
        first = Session.create([{"role": "system", "content": "system"}])
        self.store.save(first)
        listed, = self.store.list_sessions()
        prefix = first.id[:8]
        other = first.snapshot()
        other.id = prefix + ("0" if first.id[8] != "0" else "1") + first.id[9:]
        self.store.save(other)
        with self.assertRaises(SessionListChangedError):
            self.store.delete(prefix, expected_session=listed)
        self.store.delete(first.id)
        for key in (first.id, prefix):
            with self.assertRaises(SessionListChangedError):
                self.store.delete(key, expected_session=listed)
        self.assertEqual(self.store.list_sessions(), [other])

    def test_versioned_delete_needs_no_message_read_and_detects_replacement(self) -> None:
        first = Session.create([{"role": "system", "content": "system"}])
        self.store.save(first)
        row = self.store.list_sessions()[0].snapshot(include_messages=False)
        changed = first.snapshot()
        changed.messages[0]["content"] = "edited"
        JsonSessionStore(self.directory).save(changed)
        with self.assertRaises(SessionListChangedError):
            self.store.delete(first.id, expected_session=row)
        fresh = self.store.list_sessions()[0].snapshot(include_messages=False)
        self.assertEqual(row, fresh)  # 列表可见的字段完全相同。
        with patch.object(self.store, "_read_session", wraps=self.store._read_session) as read:
            self.assertEqual(self.store.delete(first.id, expected_session=fresh), first.id)
            self.assertEqual(read.call_count, int(fresh._file_version is None))

    def test_list_delete_without_file_identity_checks_only_selected_content(self) -> None:
        first = Session.create([{"role": "system", "content": "system"}])
        self.store.save(first)
        other = Session.create(first.messages)
        self.store.save(other)
        with patch.object(json_store, "_file_version", return_value=None):
            rows = {s.id: s.snapshot(include_messages=False) for s in self.store.list_sessions()}
            saved = rows[first.id]
            self.assertNotIn("_content_digest", saved.to_dict())
            first.messages[0]["content"] = "edited"
            self.store.save(first)
            with self.assertRaises(SessionListChangedError):
                self.store.delete(first.id, expected_session=saved)
            with patch.object(self.store, "_read_session", wraps=self.store._read_session) as read:
                self.store.delete(other.id, expected_session=rows[other.id])
                read.assert_called_once_with(self.directory / f"{other.id}.json")
            self.assertEqual(self.store.list_sessions(), [first])

    def test_unavailable_file_identity_keeps_reads_working_without_caching(self) -> None:
        session = Session.create([{"role": "system", "content": "system"}])
        self.store.save(session)
        with patch("deepseek_agent.memory.json_store.os.fstat", side_effect=OSError):
            self.assertEqual(self.store.list_sessions(), [session])
            self.assertEqual(self.store.load(session.id), session)
        self.assertNotIn(session.id, self.store._cache)

    def test_active_session_skips_body_read_and_detects_replacement_during_save(self) -> None:
        original = Session.create([{"role": "system", "content": "system"}])
        self.store.save(original)
        loaded = self.store.load(original.id)
        self.assertNotIn("_file_version", loaded.to_dict())
        if loaded._file_version is not None:
            with patch.object(self.store, "_read_session", side_effect=AssertionError):
                self.assertIsNone(self.store.read_if_changed(loaded.snapshot()))

        writer = JsonSessionStore(self.directory)
        replace_file = Path.replace

        def publish_and_change(source, destination):
            result = replace_file(source, destination)
            with patch.object(Path, "replace", replace_file):
                writer.rename(original.id, "另一窗口的新标题")
            return result

        with patch.object(Path, "replace", publish_and_change):
            self.store.save(loaded)
        latest = self.store.read_if_changed(loaded)
        self.assertEqual(latest.title, "另一窗口的新标题")

    def test_failed_writes_preserve_cache_and_successful_recreation_reads_new_record(self) -> None:
        original = Session.create([{"role": "system", "content": "system"}], title="旧")
        self.store.save(original)
        cached, = self.store.list_sessions()
        replacement = original.snapshot()
        replacement.title = "新"
        for operation, action in (
            ("replace", lambda: self.store.save(replacement)),
            ("unlink", lambda: self.store.delete(original.id)),
        ):
            with self.subTest(operation=operation):
                with patch.object(Path, operation, side_effect=OSError("private-path")):
                    with self.assertRaises(SessionStoreError) as error:
                        action()
                self.assertNotIn("private-path", str(error.exception))
                self.assertIs(self.store.list_sessions()[0], cached)

        self.store.delete(original.id)
        self.assertNotIn(original.id, self.store._cache)
        self.assertEqual(self.store.list_sessions(), [])
        self.store.save(replacement)
        self.assertEqual(self.store.list_sessions(), [replacement])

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
