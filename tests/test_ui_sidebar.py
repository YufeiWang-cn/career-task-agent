"""验证项目与会话侧边栏的交互状态。"""

import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.memory import (
    Project,
    Session,
    SessionConflictError,
    SessionListChangedError,
    SessionWriteConflictError,
)
from deepseek_agent.ui.sidebar import ProjectSessionSidebar


class FakeNavigationAgent:
    def __init__(self) -> None:
        self.projects = [Project.create("演示项目")]
        self.sessions = [
            Session.create([], title="项目会话", project_id=self.projects[0].id),
            Session.create([], title="未分类会话"),
        ]
        self.current_session_id = self.sessions[0].id
        self.started_in_project: str | None = None
        self.start_error: Exception | None = None

    @property
    def session_id(self) -> str:
        return self.current_session_id

    def list_projects(self) -> list[Project]:
        return list(self.projects)

    def list_sessions(self, *, include_messages: bool = True) -> list[Session]:
        return [s.snapshot(include_messages=include_messages) for s in self.sessions]

    def start_new_session(self, project_id: str | None = None) -> Session:
        if self.start_error is not None:
            raise self.start_error
        self.started_in_project = project_id
        session = Session.create([], title="新会话", project_id=project_id)
        self.sessions.append(session)
        self.current_session_id = session.id
        return session


class ProjectSessionSidebarTests(unittest.TestCase):
    def test_move_and_rename_conflicts_offer_recovery_only_for_the_active_session(self):
        sidebar = ProjectSessionSidebar.__new__(ProjectSessionSidebar)
        sidebar._root = Mock()
        sidebar._agent = Mock(session_id="active")
        sidebar._is_busy = Mock(return_value=False)
        sidebar._selected_session = Mock(return_value=Mock(id="other", project_id=None))
        sidebar._set_status = Mock()
        sidebar.refresh = Mock()
        sidebar._agent.move_session.side_effect = SessionWriteConflictError("other")
        with patch("tkinter.messagebox.showwarning") as notice:
            sidebar._move_session_to_project("target")
        notice.assert_called_once()
        sidebar.refresh.assert_called_once_with(select_session_id="active")
        sidebar._agent.load_session.assert_not_called()
        sidebar._agent.save_session_copy.assert_not_called()
        sidebar._selected_session.return_value = Mock(id="active", title="当前")
        sidebar._agent.rename_session.side_effect = SessionConflictError(pending=False)
        with (
            patch("tkinter.simpledialog.askstring", return_value="新标题"),
            patch("tkinter.messagebox.askyesno", return_value=False) as confirm,
        ):
            sidebar._rename_selected_session()
        self.assertEqual(confirm.call_args.args[0], "会话未重命名")
        self.assertEqual(confirm.call_args.kwargs["default"], "no")
        sidebar._agent.rename_session.assert_called_once_with("active", "新标题")
        sidebar._agent.load_session.assert_not_called()

    def test_project_delete_failure_refreshes_only_the_sidebar_and_preserves_original_error(self):
        sidebar = ProjectSessionSidebar.__new__(ProjectSessionSidebar)
        sidebar._root = Mock()
        sidebar._agent = Mock()
        sidebar._agent.list_sessions.return_value = []
        sidebar._agent.delete_project.side_effect = OSError("写入失败")
        sidebar._is_busy = Mock(return_value=False)
        sidebar._selected_project = Mock(return_value=Project.create("实习"))
        sidebar.refresh = Mock(side_effect=OSError("私有路径"))
        with (
            patch("tkinter.messagebox.askyesno", return_value=True) as confirm,
            patch("tkinter.messagebox.showerror") as popup,
        ):
            sidebar._delete_selected_project()
        self.assertEqual(confirm.call_args.kwargs["default"], "no")
        sidebar.refresh.assert_called_once()
        sidebar._agent.load_session.assert_not_called()
        popup.assert_called_once()
        notice = popup.call_args.args[1]
        self.assertIn("写入失败", notice)
        self.assertIn("未能刷新", notice)
        self.assertNotIn("私有路径", notice)

    def test_menu_delete_rejects_reselected_item_and_refreshes_only_the_list_on_conflict(self):
        sidebar = ProjectSessionSidebar.__new__(ProjectSessionSidebar)
        sidebar._root = Mock()
        sidebar._agent = Mock(session_id="active")
        sidebar._is_busy = Mock(return_value=False)
        sidebar._render_history = Mock()
        sidebar._set_status = Mock()
        sidebar.refresh = Mock()
        selected = Session.create([], title="其他会话")
        target = selected, "active"
        sidebar._selected_session = Mock(return_value=selected.snapshot())
        with patch("tkinter.messagebox.askyesno", return_value=True) as confirm:
            sidebar._delete_selected_session(target)
            confirm.assert_not_called()
            sidebar._selected_session.side_effect = [selected, selected.snapshot()]
            sidebar._delete_selected_session(target)
            confirm.assert_called_once()
            sidebar._agent.delete_session.assert_not_called()

        sidebar._selected_session = Mock(return_value=selected)
        sidebar._agent.delete_session.side_effect = SessionListChangedError()
        with (
            patch("tkinter.messagebox.askyesno", return_value=True) as confirm,
            patch("tkinter.messagebox.showwarning") as warning,
        ):
            sidebar._delete_selected_session(target)
            warning.assert_called_once()
            confirm.assert_called_once()
        sidebar._agent.delete_session.assert_called_once_with(selected.id, expected_session=selected)
        sidebar._agent.load_session.assert_not_called()
        sidebar._agent.save_session_copy.assert_not_called()
        sidebar._render_history.assert_not_called()
        sidebar.refresh.assert_called_once_with(select_session_id="active")

    def test_delete_conflict_only_recovers_after_consent_and_never_repeats_delete(self):
        for pending, accept in ((False, False), (False, True), (True, True)):
            with self.subTest(pending=pending, accept=accept):
                sidebar = ProjectSessionSidebar.__new__(ProjectSessionSidebar)
                sidebar._root = Mock()
                sidebar._agent = Mock(session_id="abc")
                sidebar._agent.delete_session.side_effect = SessionConflictError(pending=pending)
                sidebar._is_busy = Mock(return_value=False)
                sidebar._selected_session = Mock(return_value=Mock(id="abc", title="当前"))
                sidebar._selected_project_id = Mock(return_value=None)
                sidebar._render_history = Mock()
                sidebar._update_header = Mock()
                sidebar.refresh = Mock()
                sidebar._set_status = Mock()
                with patch("tkinter.messagebox.askyesno", side_effect=[True, accept]) as ask:
                    sidebar._delete_selected_session()
                self.assertEqual(ask.call_count, 2)
                self.assertEqual(ask.call_args.kwargs["default"], "no")
                sidebar._agent.delete_session.assert_called_once_with("abc", replacement_project_id=None)
                self.assertEqual(sidebar._agent.load_session.called, accept and not pending)
                self.assertEqual(sidebar._agent.save_session_copy.called, accept and pending)
                self.assertEqual(sidebar._render_history.called, accept)

    def _create_sidebar(
        self,
        root: tk.Tk,
        agent: FakeNavigationAgent,
    ) -> tuple[ProjectSessionSidebar, list[str], list[str]]:
        rendered: list[str] = []
        statuses: list[str] = []
        sidebar = ProjectSessionSidebar(
            root,
            agent,
            is_busy=lambda: False,
            render_history=lambda: rendered.append("rendered"),
            update_header=lambda: rendered.append("header"),
            set_status=statuses.append,
        )
        sidebar.pack(fill="both", expand=True)
        # 在隐藏的测试窗口销毁前处理 ttk 的主题初始化事件。
        root.update_idletasks()
        return sidebar, rendered, statuses

    def test_refresh_groups_sessions_and_applies_title_filter(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk 不可用：{error}")
        root.withdraw()
        try:
            agent = FakeNavigationAgent()
            sidebar, _rendered, _statuses = self._create_sidebar(root, agent)

            sidebar.refresh(select_project_id=agent.projects[0].id)

            self.assertEqual(
                sidebar._project_tree.item(agent.projects[0].id, "text"),
                "演示项目  (1)",
            )
            self.assertEqual(
                sidebar._session_tree.get_children(),
                (agent.sessions[0].id,),
            )

            sidebar._filter_var.set(" 不存在 ")
            sidebar._refresh_sessions(agent.list_sessions())

            self.assertEqual(sidebar._session_tree.get_children(), ())
        finally:
            root.destroy()

    def test_new_session_uses_selected_project_and_notifies_main_view(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk 不可用：{error}")
        root.withdraw()
        try:
            agent = FakeNavigationAgent()
            sidebar, rendered, statuses = self._create_sidebar(root, agent)
            sidebar.refresh(select_project_id=agent.projects[0].id)

            sidebar.new_session()

            self.assertEqual(agent.started_in_project, agent.projects[0].id)
            self.assertEqual(rendered, ["rendered", "header"])
            self.assertEqual(statuses, ["已创建新会话"])
            self.assertEqual(
                sidebar._session_tree.selection(),
                (agent.session_id,),
            )
        finally:
            root.destroy()

    def test_failed_new_session_does_not_refresh_or_report_success(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk 不可用：{error}")
        root.withdraw()
        try:
            agent = FakeNavigationAgent()
            agent.start_error = RuntimeError("保存失败")
            sidebar, rendered, statuses = self._create_sidebar(root, agent)
            sidebar.refresh(select_project_id=agent.projects[0].id)
            original_session_id = agent.session_id

            with patch("deepseek_agent.ui.sidebar.messagebox.showerror") as error:
                sidebar.new_session()

            self.assertEqual(agent.session_id, original_session_id)
            self.assertEqual(rendered, [])
            self.assertEqual(statuses, [])
            error.assert_called_once()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
