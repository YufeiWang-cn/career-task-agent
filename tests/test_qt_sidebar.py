"""离屏验证项目与会话侧栏，使用临时存储和禁用的模型。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path
from _session_test_support import during_session_write

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QWidget
except ModuleNotFoundError as error:
    if error.name != "PySide6":
        raise
    raise unittest.SkipTest("未安装 PySide6，跳过离屏侧栏测试。") from error

from deepseek_agent import Agent, Settings
from deepseek_agent.desktop import sidebar
from deepseek_agent.memory import JsonProjectStore, JsonSessionStore, ProjectStoreError


def action(menu, name):
    return next(row for row in menu.actions() if row.text() == name)


class SidebarQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        if cls.qt.platformName() != "offscreen":
            raise unittest.SkipTest("只允许在 offscreen 平台运行")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        settings = Settings(
            api_key="offline", model="offline", base_url="https://invalid.example",
            system_prompt="synthetic", workspace_root=root, storage_root=root,
        )
        self.agent = Agent(settings, model=Mock(spec=[]))
        self.start = self.agent.session_id
        self.peer = JsonSessionStore(next(root.rglob(f"{self.start}.json")).parent)
        self.agent.rename_session(self.start, "Python 笔记")
        self.project = self.agent.create_project("实习计划")
        self.current = self.agent.start_new_session(self.project.id).id
        self.agent.rename_session(self.current, "简历")
        self.parent = QWidget()
        self.addCleanup(self.parent.deleteLater)
        self.bar = sidebar.Sidebar(self.parent, self.agent)
        self.tree = self.bar.tree
        self.changed = Mock()
        self.bar.changed.connect(self.changed)
        self.confirm = self.mock(sidebar, "_confirm", False)
        self.text = self.mock(QInputDialog, "getText", ("", False))
        self.error = self.mock(self.bar, "_failure", None)

    def mock(self, owner, name, result):
        item = patch.object(owner, name, return_value=result)
        self.addCleanup(item.stop)
        return item.start()

    def find(self, text):
        return self.tree.findItems(
            text, Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive, 0,
        )[0]

    def test_filter_and_selection_do_not_switch_or_emit(self):
        self.assertEqual(self.bar.sizeHint().width(), 248)
        self.assertEqual(self.tree.currentItem().text(0), "简历")
        for search, expected in (("PYThon", "Python 笔记"), ("实习", "简历")):
            self.bar.search.setText(search)
            self.assertEqual(self.tree.topLevelItemCount(), 1)
            self.assertEqual(self.tree.topLevelItem(0).child(0).text(0), expected)
        self.bar.search.setText("没有结果")
        self.assertEqual(self.tree.topLevelItemCount(), 0)
        self.bar.search.clear()
        self.tree.setCurrentItem(self.find("Python"))
        self.bar.refresh()
        self.assertEqual(self.agent.session_id, self.current)
        self.changed.assert_not_called()

    def test_open_via_menu_and_click_no_repeated_changes(self):
        item = self.find("Python")
        menu = self.bar._menu(item)
        self.assertEqual(self.agent.session_id, self.current)
        action(menu, "打开会话").trigger()
        self.assertEqual(self.agent.session_id, self.start)
        self.tree.itemActivated.emit(self.find("Python"), 0)
        self.changed.assert_called_once_with()
        self.tree.itemClicked.emit(self.find("简历"), 0)
        self.assertEqual(self.agent.session_id, self.current)
        self.assertEqual(self.changed.call_count, 2)

    def test_project_creation_rename_delete_keeps_sessions(self):
        self.bar._add.click()
        self.changed.assert_not_called()
        self.text.return_value = ("新项目", True)
        self.bar._add.click()
        self.find("新项目")
        self.text.return_value = ("秋招", True)
        action(self.bar._menu(self.find("实习")), "重命名项目").trigger()
        menu = self.bar._menu(self.find("秋招"))
        action(menu, "删除项目").trigger()
        self.assertEqual(len(self.agent.list_projects()), 2)
        self.confirm.return_value = True
        action(menu, "删除项目").trigger()
        self.assertEqual(len(self.agent.list_projects()), 1)
        self.assertEqual(len(self.agent.list_sessions()), 2)
        self.assertEqual(self.find("未分类").childCount(), 2)
        self.assertEqual(self.changed.call_count, 3)

    def test_failed_project_delete_refreshes_titles_without_loading_the_conversation(self):
        def intervene(_):
            self.peer.rename(self.current, "简历新标题")
            raise ProjectStoreError("项目写入失败")

        self.confirm.return_value = True
        with patch.object(JsonProjectStore, "delete", side_effect=intervene):
            action(self.bar._menu(self.find("实习")), "删除项目").trigger()
        self.error.assert_called_once()
        self.changed.assert_not_called()
        self.assertEqual(self.agent.session_id, self.current)
        self.assertEqual(self.find("简历新标题").parent().text(0), "实习计划  ·  1")
        self.assertEqual(self.peer.load(self.current).project_id, self.project.id)

    def test_project_and_refresh_failures_show_one_notice_and_retain_the_tree(self):
        self.confirm.return_value = True
        with (
            patch.object(self.agent, "delete_project", side_effect=ProjectStoreError("项目写入失败")),
            patch.object(self.agent, "list_projects", side_effect=OSError("私有路径")),
        ):
            self.bar._delete_project(self.project.id)
        self.error.assert_called_once()
        notice = str(self.error.call_args.args[0])
        self.assertIn("项目写入失败", notice)
        self.assertIn("列表未能刷新", notice)
        self.assertNotIn("私有路径", notice)
        self.assertEqual(self.tree.currentItem().text(0), "简历")
        self.changed.assert_not_called()

    def test_right_click_does_not_load_and_left_click_does(self):
        self.parent.resize(280, 680)
        self.bar.resize(248, 660)
        self.parent.show()
        self.addCleanup(self.parent.close)
        self.qt.processEvents()
        pos = self.tree.visualItemRect(self.find("Python")).center()
        with patch.object(QMenu, "exec", return_value=None):
            QTest.mouseClick(self.tree.viewport(), Qt.MouseButton.RightButton, pos=pos)
        self.changed.assert_not_called()
        QTest.mouseClick(self.tree.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(self.agent.session_id, self.start)
        self.changed.assert_called_once_with()

    def test_menu_delete_cannot_adopt_a_fresh_row_or_a_different_active_session(self):
        menu = self.bar._menu(self.find("Python"))
        self.agent.rename_session(self.start, "最新笔记")
        self.bar.refresh()
        self.confirm.return_value = True
        action(menu, "删除会话").trigger()
        self.error.assert_called_once()
        self.confirm.assert_not_called()
        self.changed.assert_not_called()
        menu = self.bar._menu(self.find("最新笔记"))
        self.agent.load_session(self.start)
        action(menu, "删除会话").trigger()
        self.confirm.assert_not_called()
        self.assertEqual(self.agent.session_id, self.start)
        self.assertEqual({s.id for s in self.agent.list_sessions()}, {self.start, self.current})

    def test_other_session_removed_before_confirmation_only_refreshes_list(self):
        menu = self.bar._menu(self.find("Python"))
        self.agent.delete_session(self.start)
        self.confirm.return_value = True
        action(menu, "删除会话").trigger()
        self.error.assert_called_once()
        self.assertIn("会话未删除", str(self.error.call_args.args[0]))
        self.changed.assert_not_called()
        self.assertEqual(self.agent.session_id, self.current)
        self.assertEqual(self.tree.topLevelItemCount(), 2)
        self.assertEqual(self.find("未分类").childCount(), 0)
        self.assertEqual(self.find("实习").childCount(), 1)
        self.assertEqual(self.tree.currentItem().text(0), "简历")

    def test_move_conflict_refreshes_the_other_row_without_loading_or_copying(self):
        conflict = Mock()
        self.bar.session_conflict.connect(conflict)
        menu = self.bar._menu(self.find("Python"))
        move_action = action(menu, "移动到项目")
        move = move_action.menu()
        self.assertIsNotNone(move)
        with (
            during_session_write(
                self.peer.directory, self.start, lambda: self.peer.rename(self.start, "另一窗口的新标题"),
            ),
            patch.object(self.agent, "load_session") as load,
            patch.object(self.agent, "save_session_copy") as copy,
        ):
            action(move, "实习计划").trigger()
        self.error.assert_called_once()
        self.assertIn("未覆盖", str(self.error.call_args.args[0]))
        conflict.assert_not_called()
        self.changed.assert_not_called()
        load.assert_not_called()
        copy.assert_not_called()
        self.assertEqual(self.agent.session_id, self.current)
        self.assertIsNone(self.peer.load(self.start).project_id)
        self.assertIn("未分类", self.find("另一窗口的新标题").parent().text(0))

    def test_rename_conflict_on_current_row_routes_to_recovery_without_retry(self):
        self.text.return_value = ("本地标题", True)
        conflict = Mock()
        self.bar.session_conflict.connect(conflict)
        menu = self.bar._menu(self.find("简历"))
        with during_session_write(
            self.peer.directory, self.current, lambda: self.peer.rename(self.current, "其他窗口的标题"),
        ):
            action(menu, "重命名会话").trigger()
        conflict.assert_called_once()
        error, title = conflict.call_args.args
        self.assertEqual(title, "会话未重命名")
        self.assertFalse(error.pending)
        self.assertFalse(error.unavailable)
        self.error.assert_not_called()
        self.changed.assert_not_called()
        self.assertEqual(self.peer.load(self.current).title, "其他窗口的标题")

    def test_move_rename_and_delete_current_session(self):
        menu = self.bar._menu(self.find("Python"))
        move_action = action(menu, "移动到项目")
        move = move_action.menu()
        self.assertFalse(action(move, "未分类").isEnabled())
        action(move, "实习计划").trigger()
        self.assertEqual(self.find("实习").childCount(), 2)
        self.text.return_value = ("求职建议", True)
        action(self.bar._menu(self.find("简历")), "重命名会话").trigger()
        menu = self.bar._menu(self.find("求职建议"))
        action(menu, "删除会话").trigger()
        self.assertEqual(self.agent.session_id, self.current)
        self.confirm.return_value = True
        action(menu, "删除会话").trigger()
        self.assertNotEqual(self.agent.session_id, self.current)
        self.assertEqual(self.find("实习").childCount(), 2)
        self.assertEqual(self.changed.call_count, 3)

    def test_disabled_controls_new_session_and_footer_signals(self):
        settings, update = Mock(), Mock()
        self.bar.settings_requested.connect(settings)
        self.bar.update_requested.connect(update)
        self.bar.setDisabled(True)
        self.bar._new.click()
        self.bar.new_session()
        self.changed.assert_not_called()
        self.bar.setEnabled(True)
        self.bar.search.setText("实习")
        self.bar._new.click()
        self.assertFalse(self.bar.search.text())
        self.assertEqual(self.find("实习").childCount(), 2)
        self.changed.assert_called_once_with()
        self.bar._settings.click()
        self.bar._update.click()
        settings.assert_called_once_with()
        update.assert_called_once_with()

    def test_failure_retains_current_and_skips_signal(self):
        self.text.return_value = ("实习计划", True)
        self.bar._add.click()
        self.error.assert_called_once()
        self.changed.assert_not_called()
        self.assertEqual(self.tree.currentItem().text(0), "简历")
