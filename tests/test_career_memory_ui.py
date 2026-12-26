"""求职记忆只使用合成档案。窗口始终隐藏，弹窗由测试替身接管。"""

import tkinter as tk
import unittest
from unittest.mock import Mock, call, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.career.application import CareerApplication
from deepseek_agent.career.commands import ForgetFact, RecallMemory
from deepseek_agent.career.domain import CareerDataError
from deepseek_agent.ui.career_memory import CareerMemoryWindow


class CareerMemoryWindowTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk 不可用：{error}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.app = Mock(spec=CareerApplication)
        self.status = Mock()
        self.first = dict(
            id="hidden-fact-id", category="project", fact_key="实习职责", statement="负责接口测试",
            source_id="hidden-resume-id", source_quote="参与接口回归测试", revision=1,
        )
        self.second = dict(
            id="second-id", category="skill", fact_key="编程语言", statement="熟悉 Python",
            source_id="current_user", source_quote="我熟悉 Python", revision=1,
        )
        self.records = [self.first, self.second]
        self.app.execute.side_effect = self.execute
        for attr in ("askyesno", "showerror"):
            mock = patch("tkinter.messagebox." + attr, return_value=False)
            setattr(self, attr, mock.start())
            self.addCleanup(mock.stop)

    def execute(self, command, *, confirmed=False):
        if command == RecallMemory(limit=200):
            return dict(
                documents=[dict(id="hidden-resume-id", title="实习简历")],
                facts=[dict(fact) for fact in self.records],
            )
        self.assertTrue(confirmed)
        self.assertIsInstance(command, ForgetFact)
        self.records[:] = [item for item in self.records if item["id"] != command.fact_id]
        return dict(deleted=True)

    def window(self):
        with patch.object(tk.Wm, "deiconify", return_value=None):
            window = CareerMemoryWindow(self.root, self.app, set_status=self.status)
            window.withdraw()
            self.root.update_idletasks()
        self.assertFalse(window.winfo_ismapped())
        return window

    def test_select_shows_read_only_source_without_ids(self):
        window = self.window()
        details = window._detail.get("1.0", "end")
        for text in ("实习职责", "负责接口测试", "实习简历", "参与接口回归测试"):
            self.assertIn(text, details)
        self.assertNotIn("hidden-", details)
        self.assertEqual(str(window._detail.cget("state")), "disabled")
        window._list.selection_set(self.second["id"])
        window._select()
        self.assertIn("对话中提供", window._detail.get("1.0", "end"))
        self.app.execute.assert_called_once_with(RecallMemory(limit=200))

    def test_decline_does_not_change_anything(self):
        window = self.window()
        window._delete.invoke()
        self.assertEqual(self.askyesno.call_args.kwargs["default"], "no")
        self.assertIn("实习职责", self.askyesno.call_args.args[1])
        self.app.execute.assert_called_once_with(RecallMemory(limit=200))
        self.status.assert_not_called()

    def test_confirm_deletes_only_selection_then_refreshes(self):
        window = self.window()
        self.askyesno.return_value = True
        window._list.selection_set(self.second["id"])
        window._delete.invoke()
        self.assertIn(call(ForgetFact(self.second["id"]), confirmed=True), self.app.execute.mock_calls)
        self.assertEqual(window._list.get_children(), (self.first["id"],))
        self.status.assert_called_once()
        window._delete.invoke()
        self.assertTrue(window._delete.instate(["disabled"]))
        self.assertIn("还没有", window._detail.get("1.0", "end"))

    def test_revised_fact_is_not_deleted_using_old_confirmation(self):
        window = self.window()
        self.first.update(revision=2, statement="新修订的职责")
        self.askyesno.return_value = True
        window._delete.invoke()
        self.assertEqual(len(self.records), 2)
        self.assertIn("未删除", window._notice.get())
        self.assertIn("新修订的职责", window._detail.get("1.0", "end"))
        self.status.assert_not_called()

    def test_read_error_clears_previous_details_and_disables_delete(self):
        window = self.window()
        self.app.execute.side_effect = CareerDataError("档案不可用")
        window.refresh()
        self.assertTrue(window._delete.instate(["disabled"]))
        self.assertEqual(window._list.get_children(), ())
        self.assertIn("档案不可用", window._detail.get("1.0", "end"))
        self.assertNotIn("实习职责", window._detail.get("1.0", "end"))
