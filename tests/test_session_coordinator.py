"""验证会话协调器的持久化、切换和补偿事务。"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import DEFAULT, patch

from _path_setup import add_src_to_path
from _session_test_support import during_session_write

add_src_to_path()

from deepseek_agent.conversation import Conversation
from deepseek_agent.memory import (
    JsonProjectStore,
    JsonSessionStore,
    ProjectStoreError,
    Session,
    SessionCoordinator,
    SessionConflictError,
    SessionListChangedError,
    SessionStoreError,
    SessionWriteConflictError,
)
from deepseek_agent.planning import TaskPlan


class SessionCoordinatorTests(unittest.TestCase):
    """验证会话协调职责可以脱离 Agent 独立工作。"""

    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.session_store = JsonSessionStore(root / "sessions")
        self.project_store = JsonProjectStore(root / "projects.json")
        self.conversation = Conversation("system")
        self.coordinator = SessionCoordinator(
            self.conversation,
            self.session_store,
            self.project_store,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_save_current_derives_title_and_persists_plan(self) -> None:
        self.conversation.add_user("  分析   Agent 架构  ")
        plan = TaskPlan.create(
            [
                {"step": "读取代码", "status": "in_progress"},
                {"step": "整理结论", "status": "pending"},
            ]
        )

        self.coordinator.save_current(plan)

        saved = self.session_store.load(self.coordinator.current.id)
        self.assertEqual(saved.title, "分析 Agent 架构")
        self.assertEqual(saved.plan, plan)
        self.assertEqual(saved.messages, self.conversation.messages)

    def test_save_current_isolates_snapshot_from_later_conversation_changes(self) -> None:
        """保存后的会话快照不得随对话的后续修改一起变化。"""
        self.conversation.add_user("第一条消息")
        self.coordinator.save_current(None)
        snapshot = self.coordinator.current

        self.conversation.add_user("第二条消息")
        self.coordinator.save_current(None)

        # 旧快照仍停留在保存时刻的消息，新快照包含完整对话。
        self.assertEqual(len(snapshot.messages), 2)
        self.assertEqual(len(self.coordinator.current.messages), 3)
        # 快照内消息与对话消息是不同对象，原地修改互不影响。
        self.assertIsNot(
            self.coordinator.current.messages[1],
            self.conversation.messages[1],
        )
        self.assertIsNot(
            self.coordinator._current.messages[1],
            self.conversation.messages[1],
        )
        persisted = self.session_store.load(self.coordinator.current.id)
        self.assertEqual(len(persisted.messages), 3)

    def test_rolled_back_turn_skips_copy_and_write_but_same_length_edit_saves(self) -> None:
        self.conversation.add_user("问题")
        self.conversation.add_assistant("初稿")
        self.coordinator.save_current(None)
        checkpoint = len(self.conversation)
        self.conversation.add_user("取消的轮次")
        self.conversation.truncate(checkpoint)
        with (
            patch("deepseek_agent.memory.coordinator.deepcopy", side_effect=AssertionError),
            patch.object(self.session_store, "save", side_effect=AssertionError),
        ):
            self.assertFalse(self.coordinator.save_current(None))

        self.conversation.truncate(checkpoint - 1)
        self.conversation.add_assistant("修订稿")
        self.assertTrue(self.coordinator.save_current(None))
        saved = self.session_store.load(self.coordinator.current_id)
        self.assertEqual(saved.messages[-1]["content"], "修订稿")

    def test_plan_only_change_retries_failed_save_before_switching(self) -> None:
        plan = TaskPlan.create([
            {"step": "准备", "status": "in_progress"},
            {"step": "核对", "status": "pending"},
        ])
        original = self.coordinator.current
        with patch.object(self.session_store, "save", side_effect=SessionStoreError("保存失败")):
            with self.assertRaises(SessionStoreError):
                self.coordinator.start_new_session(plan)
        self.assertEqual(self.coordinator.current, original)
        self.assertEqual(self.session_store.load(original.id), original)

        self.coordinator.start_new_session(plan)
        saved = self.session_store.load(original.id)
        self.assertEqual(saved.plan, plan)
        self.assertEqual(saved.messages, original.messages)
        self.assertFalse(self.coordinator.save_current(None))

    def test_next_save_uses_rechecked_version_after_file_timestamps_change(self) -> None:
        self.conversation.add_user("第一轮")
        self.coordinator.save_current(None)
        sid = self.coordinator.current_id
        path = self.session_store.directory / f"{sid}.json"
        # 模拟替换后文件时间与原临时文件不同，但正文没有改动。
        stat = path.stat()
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns - 2_000_000_000))
        self.conversation.add_user("第二轮")
        self.assertTrue(self.coordinator.save_current(None))
        self.assertEqual(self.session_store.load(sid).messages, self.conversation.messages)
        self.assertFalse(self.coordinator.save_current(None))

    def test_unavailable_session_during_save_keeps_local_plan_and_does_not_recreate(self) -> None:
        sid = self.coordinator.current_id
        path = self.session_store.directory / f"{sid}.json"
        self.conversation.add_user("本地问题")
        plan = TaskPlan.create([
            {"step": "准备", "status": "in_progress"},
            {"step": "核对", "status": "pending"},
        ])
        with during_session_write(path.parent, sid, path.unlink):
            with self.assertRaises(SessionConflictError) as raised:
                self.coordinator.save_current(plan)
        self.assertTrue(raised.exception.pending)
        self.assertTrue(raised.exception.unavailable)
        self.assertFalse(path.exists())
        copy = self.coordinator.save_copy(plan)
        self.assertEqual(copy.plan, plan)
        self.assertEqual(copy.messages[-1]["content"], "本地问题")
        self.assertEqual(self.session_store.list_sessions(), [copy])

    def test_corruption_during_clear_with_no_file_identity_leaves_both_versions_intact(self) -> None:
        self.conversation.add_user("保留这条消息")
        self.coordinator.save_current(None)
        original = self.coordinator.current
        path = self.session_store.directory / f"{original.id}.json"
        with (
            patch("deepseek_agent.memory.json_store._file_version", return_value=None),
            during_session_write(path.parent, original.id, lambda: path.write_bytes(b"PRIVATE_DATA")),
        ):
            with self.assertRaises(SessionConflictError) as raised:
                self.coordinator.clear_conversation()
        self.assertFalse(raised.exception.pending)
        self.assertTrue(raised.exception.unavailable)
        self.assertNotIn("PRIVATE_DATA", str(raised.exception))
        self.assertEqual(path.read_bytes(), b"PRIVATE_DATA")
        self.assertEqual(self.coordinator.current, original)
        self.assertEqual(self.conversation.messages, original.messages)

    def test_metadata_writes_report_only_the_affected_session_with_no_file_identity(self) -> None:
        project = self.coordinator.create_project("秋招")
        other = self.coordinator.current_id
        current = self.coordinator.start_new_session(None)
        peer = JsonSessionStore(self.session_store.directory)
        with patch("deepseek_agent.memory.json_store._file_version", return_value=None):
            for sid in (current.id, other):
                for action in ("rename", "move"):
                    with self.subTest(current=sid == current.id, action=action):
                        changed = peer.load(sid)
                        changed.messages.append({"role": "user", "content": "另一窗口的问题"})
                        conflict = SessionConflictError if sid == current.id else SessionWriteConflictError
                        with during_session_write(peer.directory, sid, lambda: peer.save(changed)):
                            with self.assertRaises(conflict) as raised:
                                if action == "rename":
                                    self.coordinator.rename_session(sid[:8], "新名称", None)
                                else:
                                    self.coordinator.move_session(sid[:8], project.id, None)
                        self.assertFalse(raised.exception.unavailable)
                        self.assertEqual(peer.load(sid), changed)
                        self.assertEqual(self.coordinator.current, current)

    def test_external_plan_edit_blocks_pending_writes_until_local_copy_is_saved(self) -> None:
        original = self.coordinator.current
        self.conversation.add_user("本地未写入的问题")
        local = TaskPlan.create([
            {"step": "准备", "status": "in_progress"},
            {"step": "核对", "status": "pending"},
        ])
        peer = JsonSessionStore(self.session_store.directory)
        changed = peer.load(original.id)
        changed.update_plan(local.with_revision(2))
        peer.save(changed)
        for operation in (
            lambda: self.coordinator.check_current(local),
            lambda: self.coordinator.save_current(local),
            lambda: self.coordinator.load_session(original.id[:8], local),
            lambda: self.coordinator.clear_conversation(local),
            lambda: self.coordinator.delete_session(original.id, current_plan=local),
        ):
            with self.assertRaises(SessionConflictError) as raised:
                operation()
            self.assertTrue(raised.exception.pending)
            self.assertEqual(self.coordinator.current, original)
            self.assertEqual(peer.load(original.id), changed)

        with patch.object(self.session_store, "save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.coordinator.save_copy(local)
        self.assertEqual(self.coordinator.current, original)
        copy = self.coordinator.save_copy(local)
        self.assertNotEqual(copy.id, original.id)
        self.assertEqual(copy.plan, local)
        self.assertEqual(copy.messages[-1]["content"], "本地未写入的问题")
        self.assertEqual(peer.load(copy.id), copy)
        self.assertFalse(self.coordinator.save_current(local))
        self.assertEqual(peer.load(original.id), changed)

    def test_legacy_plan_and_no_file_identity_do_not_cause_false_conflicts(self) -> None:
        data = self.coordinator.current.to_dict()
        data["plan"] = {"steps": [
            {"step": "准备", "status": "in_progress"},
            {"step": "核对", "status": "pending"},
        ]}
        path = self.session_store.directory / f"{data['id']}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with patch("deepseek_agent.memory.json_store._file_version", return_value=None):
            restored = self.coordinator.load_session(data["id"], None)
            self.coordinator.check_current(restored.plan)
            self.conversation.add_user("继续")
            self.assertTrue(self.coordinator.save_current(restored.plan))
            self.assertEqual(self.session_store.load(data["id"]).plan, restored.plan)

    def test_short_id_reload_after_metadata_change_adopts_peer_messages_and_plan(self) -> None:
        conversation = Conversation("新版提示词")
        local = SessionCoordinator(conversation, self.session_store, self.project_store)
        peer = JsonSessionStore(self.session_store.directory)
        updated = peer.load(local.current_id)
        updated.messages.append({"role": "user", "content": "另一窗口的问题"})
        updated.update_plan(TaskPlan.create([
            {"step": "阅读", "status": "in_progress"},
            {"step": "回答", "status": "pending"},
        ]))
        peer.save(updated)

        local.rename_session(updated.id, "整理材料", None)
        self.assertFalse(local.save_current(None))
        with self.assertRaises(SessionConflictError) as raised:
            local.check_current(None)
        self.assertFalse(raised.exception.pending)
        restored = local.load_session(updated.id[:8], None)
        self.assertEqual(restored.title, "整理材料")
        self.assertEqual(restored.plan, updated.plan)
        self.assertEqual(restored.messages, updated.messages)
        self.assertEqual(conversation.messages[0]["content"], "新版提示词")
        self.assertEqual(conversation.visible_history(), updated.messages[1:])
        self.assertFalse(local.save_current(restored.plan))
        self.assertEqual(peer.load(updated.id), restored)

    def test_restored_session_is_independent_of_cached_and_returned_messages(self) -> None:
        self.conversation.add_user("原文")
        self.coordinator.save_current(None)
        cached = self.session_store.latest()
        restored = SessionCoordinator(Conversation("system"), self.session_store, self.project_store)
        returned = restored.current
        cached.title = "缓存标题"
        cached.messages[1]["content"] = "缓存内容"
        returned.title = "展示标题"
        returned.messages[1]["content"] = "展示内容"
        self.assertEqual(restored.current_title, "原文")
        self.assertEqual(restored.current.messages[1]["content"], "原文")

    def test_start_load_and_clear_commit_matching_memory_state(self) -> None:
        first_id = self.coordinator.current.id
        self.conversation.add_user("第一条消息")

        second = self.coordinator.start_new_session(None)
        self.assertNotEqual(second.id, first_id)
        self.assertEqual(self.conversation.visible_history(), [])

        loaded = self.coordinator.load_session(first_id, None)
        self.assertEqual(loaded.id, first_id)
        self.assertEqual(self.conversation.visible_history()[0]["content"], "第一条消息")

        cleared = self.coordinator.clear_conversation()
        self.assertIsNone(cleared.plan)
        self.assertEqual(self.conversation.visible_history(), [])
        self.assertEqual(self.session_store.load(first_id).messages[1:], [])

    def test_startup_skips_bad_file_and_failed_switch_preserves_unsaved_turn_and_plan(self) -> None:
        plan = TaskPlan.create([
            {"step": "准备", "status": "in_progress"},
            {"step": "核对", "status": "pending"},
        ])
        self.conversation.add_user("已有问题")
        self.coordinator.save_current(plan)
        saved = self.coordinator.current
        bad = self.session_store.directory / "abcdef42.json"
        bad.write_bytes(b"null")
        conversation = Conversation("system")
        with self.assertLogs("deepseek_agent.memory.json_store", level="WARNING"):
            restored = SessionCoordinator(conversation, self.session_store, self.project_store)
        self.assertEqual(restored.current, saved)
        conversation.add_assistant("未保存的回答")
        with self.assertRaises(SessionStoreError):
            restored.load_session(bad.stem, plan)
        self.assertEqual(restored.current, saved)
        self.assertEqual(self.session_store.load(saved.id), saved)
        self.assertEqual(conversation.messages[-1]["content"], "未保存的回答")
        self.assertEqual(bad.read_bytes(), b"null")

    def test_reload_checks_current_file_before_saving_even_with_short_id(self) -> None:
        current = self.coordinator.current
        path = self.session_store.directory / f"{current.id}.json"
        path.write_bytes(b"false")
        self.conversation.add_user("未保存的问题")
        with self.assertRaises(SessionStoreError):
            self.coordinator.load_session(current.id[:8], None)
        self.assertEqual(path.read_bytes(), b"false")
        self.assertEqual(self.coordinator.current, current)

        self.session_store.save(current)
        reloaded = self.coordinator.load_session(current.id[:8], None)
        self.assertEqual(reloaded.messages, self.conversation.messages)
        self.assertEqual(self.session_store.load(current.id), reloaded)

    def test_failed_project_delete_restores_session_membership(self) -> None:
        project = self.coordinator.create_project("需要回滚的项目")
        current_id = self.coordinator.current.id
        self.coordinator.move_session(current_id, project.id, None)

        with patch.object(
            self.project_store,
            "delete",
            side_effect=OSError("project store unavailable"),
        ):
            with self.assertRaises(OSError):
                self.coordinator.delete_project(project.id, None)

        restored = self.session_store.load(current_id)
        self.assertEqual(restored.project_id, project.id)
        self.assertEqual(self.coordinator.current.project_id, project.id)

    def test_project_rollback_skips_removed_reassigned_and_recreated_sessions(self) -> None:
        project = self.coordinator.create_project("面试")
        target = self.coordinator.create_project("已归档")
        peer = JsonSessionStore(self.session_store.directory)
        removed, moved, replaced = [
            self.coordinator.start_new_session(None, project.id) for _ in range(3)
        ]
        replacement = Session.create(self.conversation.messages, title="新记录")
        replacement.id = replaced.id
        replacement.created_at = "2020-01-01T10:00:00+08:00"

        def intervene(_):
            peer.delete(removed.id)
            peer.move_to_project(moved.id, target.id)
            peer.delete(replaced.id)
            peer.save(replacement)
            raise OSError("写入失败")

        with patch.object(self.project_store, "delete", side_effect=intervene):
            with self.assertRaises(OSError):
                self.coordinator.delete_project(project.id, None)
        self.assertNotIn(removed.id, {s.id for s in peer.list_sessions()})
        self.assertEqual(peer.load(moved.id).project_id, target.id)
        self.assertEqual(peer.load(replaced.id), replacement)

    def test_partial_move_only_restores_successfully_moved_sessions(self) -> None:
        project = self.coordinator.create_project("实习")
        for _ in range(3):
            self.coordinator.start_new_session(None, project.id)
        peer = JsonSessionStore(self.session_store.directory)
        first, failing, last = [s for s in peer.list_sessions() if s.project_id == project.id]
        save = self.session_store.save
        writes = []

        def fail_second(session, **kwargs):
            writes.append(session.id)
            if session.id == failing.id:
                peer.rename(failing.id, "新标题")
                peer.delete(last.id)
                raise OSError("模拟移动中断")
            save(session, **kwargs)

        with (
            patch.object(self.session_store, "save", side_effect=fail_second),
            patch("deepseek_agent.memory.session._now", return_value="2030-01-01T10:00:00+08:00"),
        ):
            with self.assertRaises(OSError):
                self.coordinator.delete_project(project.id, None)
        self.assertEqual(writes, [first.id, failing.id, first.id])
        self.assertEqual(peer.load(first.id), first)
        self.assertEqual(peer.load(failing.id).title, "新标题")
        self.assertNotIn(last.id, {s.id for s in peer.list_sessions()})
        self.assertEqual(self.project_store.get(project.id), project)

    def test_incomplete_rollback_continues_and_hides_low_level_errors(self) -> None:
        project = self.coordinator.create_project("求职")
        for _ in range(2):
            self.coordinator.start_new_session(None, project.id)
        save = self.session_store.save
        attempted = []

        def fail_first_restore(session, **kwargs):
            if session.project_id == project.id:
                attempted.append(session.id)
                if len(attempted) == 1:
                    raise OSError("私有文件路径")
            save(session, **kwargs)

        with (
            patch.object(self.project_store, "delete", side_effect=OSError("项目内部详情")),
            patch.object(self.session_store, "save", side_effect=fail_first_restore),
        ):
            with self.assertRaisesRegex(ProjectStoreError, "部分会话归属未能恢复") as failure:
                self.coordinator.delete_project(project.id, None)
        self.assertTrue(failure.exception.__suppress_context__)
        self.assertNotIn("私有文件路径", str(failure.exception))
        self.assertNotIn("项目内部详情", str(failure.exception))
        self.assertEqual(len(attempted), 2)
        self.assertIsNone(self.session_store.load(attempted[0]).project_id)
        self.assertEqual(self.session_store.load(attempted[1]).project_id, project.id)

    def test_project_delete_respects_reassignment_after_listing(self) -> None:
        project = self.coordinator.create_project("面试")
        other = self.coordinator.create_project("归档")
        moved = self.coordinator.start_new_session(None, project.id)
        retained = self.coordinator.start_new_session(None, project.id)
        peer = JsonSessionStore(self.session_store.directory)
        listed = self.session_store.list_sessions()
        peer.move_to_project(moved.id, other.id)
        peer.rename(retained.id, "最新标题")
        scan = self.session_store.list_sessions
        with patch.object(self.session_store, "list_sessions", side_effect=[listed, DEFAULT], wraps=scan):
            self.assertEqual(self.coordinator.delete_project(project.id, None), project)
        self.assertEqual(peer.load(moved.id).project_id, other.id)
        self.assertIsNone(peer.load(retained.id).project_id)
        self.assertEqual(peer.load(retained.id).title, "最新标题")
        self.assertEqual(self.coordinator.current, peer.load(retained.id))
        self.assertEqual(self.project_store.list_projects(), [other])

    def test_new_member_prevents_deleting_project_and_leaving_an_orphan(self) -> None:
        project = self.coordinator.create_project("秋招")
        first = self.coordinator.start_new_session(None, project.id)
        peer = JsonSessionStore(self.session_store.directory)
        added = Session.create(self.conversation.messages, project_id=project.id)
        save = self.session_store.save

        def add_during_move(session, **kwargs):
            save(session, **kwargs)
            if session.project_id is None:
                peer.save(added)

        with patch.object(self.session_store, "save", side_effect=add_during_move):
            with self.assertRaisesRegex(ProjectStoreError, "项目未删除"):
                self.coordinator.delete_project(project.id, None)
        self.assertEqual(self.project_store.get(project.id), project)
        self.assertEqual(peer.load(first.id), first)
        self.assertEqual(peer.load(added.id), added)

    def test_rollback_does_not_restore_membership_to_a_project_deleted_elsewhere(self) -> None:
        project = self.coordinator.create_project("临时项目")
        first = self.coordinator.start_new_session(None, project.id)
        delete = self.project_store.delete

        def delete_elsewhere(project_id):
            delete(project_id)
            raise OSError("另一窗口已删除")

        with patch.object(self.project_store, "delete", side_effect=delete_elsewhere):
            with self.assertRaisesRegex(ProjectStoreError, "未恢复会话归属"):
                self.coordinator.delete_project(project.id, None)
        self.assertEqual(self.project_store.list_projects(), [])
        self.assertIsNone(self.session_store.load(first.id).project_id)

    def test_current_delete_rechecks_after_creating_replacement(self) -> None:
        current = self.coordinator.current
        peer = JsonSessionStore(self.session_store.directory)
        changed = peer.load(current.id)
        changed.messages.append({"role": "user", "content": "创建替代会话时收到的消息"})
        save = self.session_store.save

        def save_then_edit(replacement):
            save(replacement)
            peer.save(changed)

        with patch.object(self.session_store, "save", side_effect=save_then_edit) as create:
            with self.assertRaises(SessionConflictError) as raised:
                self.coordinator.delete_session(current.id)
        create.assert_called_once()
        self.assertFalse(raised.exception.pending)
        self.assertEqual(self.coordinator.current, current)
        self.assertEqual(peer.list_sessions(), [changed])

    def test_current_delete_conflict_at_storage_boundary_keeps_both_edits(self) -> None:
        current = self.coordinator.current
        self.conversation.add_user("尚未保存的本地内容")
        peer = JsonSessionStore(self.session_store.directory)
        changed = peer.load(current.id)
        changed.messages.append({"role": "user", "content": "另一窗口的新内容"})
        delete = self.session_store.delete

        def intervene(key, **kwargs):
            if current.id.startswith(key):
                peer.save(changed)
            return delete(key, **kwargs)

        with patch.object(self.session_store, "delete", side_effect=intervene):
            with self.assertRaises(SessionConflictError) as raised:
                self.coordinator.delete_session(current.id[:8])
        self.assertTrue(raised.exception.pending)
        self.assertFalse(raised.exception.unavailable)
        self.assertEqual(self.coordinator.current_id, current.id)
        self.assertEqual(self.conversation.messages[-1]["content"], "尚未保存的本地内容")
        self.assertEqual(peer.list_sessions(), [changed])

    def test_noncurrent_delete_rechecks_the_loaded_version(self) -> None:
        target = self.coordinator.current
        active = self.coordinator.start_new_session(None)
        peer = JsonSessionStore(self.session_store.directory)
        changed = peer.load(target.id)
        changed.rename("外部修改")
        delete = self.session_store.delete

        def intervene(key, **kwargs):
            peer.save(changed)
            return delete(key, **kwargs)

        with patch.object(self.session_store, "delete", side_effect=intervene):
            with self.assertRaises(SessionListChangedError):
                self.coordinator.delete_session(target.id)
        self.assertEqual(peer.load(target.id), changed)
        self.assertEqual(self.coordinator.current, active)

    def test_rollback_rechecks_replacement_before_deleting_it(self) -> None:
        current = self.coordinator.current
        peer = JsonSessionStore(self.session_store.directory)
        delete = self.session_store.delete

        def intervene(key, **kwargs):
            if key == current.id:
                raise OSError("original failure")
            changed = peer.load(key)
            changed.messages.append({"role": "user", "content": "回滚时收到的消息"})
            peer.save(changed)
            return delete(key, **kwargs)

        with patch.object(self.session_store, "delete", side_effect=intervene):
            with self.assertRaisesRegex(OSError, "original failure"):
                self.coordinator.delete_session(current.id)
        self.assertEqual(peer.load(current.id), current)
        retained, = [s for s in peer.list_sessions() if s.id != current.id]
        self.assertEqual(retained.messages[-1]["content"], "回滚时收到的消息")

    def test_failed_delete_does_not_remove_replacement_used_by_another_window(self) -> None:
        current = self.coordinator.current
        peer = JsonSessionStore(self.session_store.directory)
        delete = self.session_store.delete

        def edit_replacement_then_fail(session_id, **kwargs):
            if session_id != current.id:
                return delete(session_id, **kwargs)
            replacement, = [s for s in peer.list_sessions() if s.id != current.id]
            updated = peer.load(replacement.id)
            updated.messages.append({"role": "user", "content": "其他窗口已使用"})
            peer.save(updated)
            raise OSError("无法删除")

        with patch.object(self.session_store, "delete", side_effect=edit_replacement_then_fail):
            with self.assertRaisesRegex(OSError, "无法删除"):
                self.coordinator.delete_session(current.id)
        self.assertEqual(self.coordinator.current, current)
        self.assertEqual(peer.load(current.id), current)
        retained, = [s for s in peer.list_sessions() if s.id != current.id]
        self.assertEqual(retained.messages[-1]["content"], "其他窗口已使用")

    def test_short_delete_never_retargets_a_missing_current_session(self) -> None:
        current = self.coordinator.current
        sibling = current.snapshot()
        sibling.id = current.id[:8] + ("0" if current.id[8] != "0" else "1") + current.id[9:]
        peer = JsonSessionStore(self.session_store.directory)
        peer.save(sibling)
        key = f" {current.id[:8].upper()} "
        with self.assertRaisesRegex(SessionStoreError, "前缀不唯一"):
            self.coordinator.delete_session(key)
        peer.delete(current.id)
        for value in (key, current.id):
            with self.assertRaises(SessionConflictError) as raised:
                self.coordinator.delete_session(value)
            self.assertTrue(raised.exception.unavailable)
            self.assertEqual(self.coordinator.current, current)
            self.assertEqual(peer.list_sessions(), [sibling])

    def test_failed_current_delete_removes_unused_replacement(self) -> None:
        current_id = self.coordinator.current.id
        original_delete = self.session_store.delete

        def fail_for_current(session_id: str, **kwargs) -> str:
            if session_id == current_id:
                raise OSError("session delete unavailable")
            return original_delete(session_id, **kwargs)

        with patch.object(self.session_store, "delete", side_effect=fail_for_current):
            with self.assertRaises(OSError):
                self.coordinator.delete_session(current_id)

        self.assertEqual(self.coordinator.current.id, current_id)
        self.assertEqual(
            [session.id for session in self.session_store.list_sessions()],
            [current_id],
        )


if __name__ == "__main__":
    unittest.main()
