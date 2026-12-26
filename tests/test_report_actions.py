"""用临时档案验证 Tk 报告操作、确认和导出边界。"""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.career.service import CareerService
from deepseek_agent.career.store import CareerStore
from deepseek_agent.ui.career_reports import CareerReportWindow


class ReportActionTests(unittest.TestCase):
    def setUp(self):
        try:
            self.parent = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk 不可用：{error}")
        self.parent.withdraw()
        self.addCleanup(self.parent.destroy)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.store = CareerStore(self.workspace / "local.sqlite3")
        self.app = CareerService(self.store, self.workspace, 100_000).application
        self.resume = self.store.import_document("resume", "模拟简历", "编写了脚本。")
        self.busy = False
        self.statuses = []
        self.window = CareerReportWindow(
            self.parent, self.app, self.workspace,
            is_busy=lambda: self.busy, set_status=self.statuses.append,
        )
        self.assertTrue(self.window._accept.instate(["disabled"]))
        self.assertTrue(self.window._export.instate(["disabled"]))
        self.report = self.review("初次建议")
        self.window.refresh()

    def review(self, title):
        return self.store.save_review(
            resume_id=self.resume["id"], job_id=None, title=title, findings=[],
            changes=[], general_advice=["补充脚本用途。"],
        )

    def test_decisions_require_confirmation_and_follow_selection_across_refresh(self):
        other = self.review("另一份")
        self.window.refresh()
        self.assertEqual(self.window._reports.selection(), (self.report["id"],))
        self.window._reports.selection_set(other["id"])
        self.parent.update()
        with patch("tkinter.messagebox.askyesno", side_effect=[False, True, True]) as confirm:
            self.window._accept.invoke()
            self.assertEqual(self.store.review(other["id"])["status"], "draft")
            self.window._accept.invoke()
            self.assertEqual(self.store.review(other["id"])["status"], "accepted")
            self.window._reject.invoke()
            self.assertEqual(self.store.review(other["id"])["status"], "rejected")
            self.assertEqual(confirm.call_count, 3)
        self.assertEqual(self.store.review(self.report["id"])["status"], "draft")

    def test_busy_or_cancelled_dialog_does_not_change_archive(self):
        generation = self.store.generation
        with (
            patch("tkinter.messagebox.askyesno", return_value=False) as confirm,
            patch("tkinter.filedialog.asksaveasfilename", return_value="") as choose,
        ):
            self.busy = True
            self.window._accept.invoke()
            self.window._export.invoke()
            choose.assert_not_called()
            self.busy = False
            self.window._export.invoke()
            choose.assert_called_once()
            confirm.assert_not_called()
        self.assertEqual(self.store.generation, generation)

    def test_untracked_legacy_report_keeps_its_body_and_warns_before_review(self):
        legacy = self.store.save_review(
            resume_id=self.resume["id"], job_id=None, title="历史记录", changes=[],
            markdown="## 旧建议\n补充维护周期。",
        )
        self.window.refresh()
        self.window._reports.selection_set(legacy["id"])
        self.parent.update()
        self.assertIn("补充维护周期", self.window._body.text.get("1.0", "end"))
        self.assertEqual(self.window._body.text.cget("state"), "disabled")
        self.assertIn("缺少完整", self.window._evidence.get("1.0", "end"))
        self.assertTrue(self.window._accept.instate(["disabled"]))
        self.assertTrue(self.window._export.instate(["disabled"]))

    def test_export_requires_confirmation_and_preserves_receipt_on_retry(self):
        path = self.workspace / "建议.md"
        with (
            patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)),
            patch("tkinter.messagebox.askyesno", side_effect=[False, True, True]),
        ):
            self.window._export.invoke()
            self.assertFalse(path.exists())
            self.window._export.invoke()
            self.assertIn("补充脚本用途", path.read_text(encoding="utf-8"))
            receipt = self.store.list_exports()[0]["id"]
            self.window._export.invoke()
            self.assertIn("复用", self.statuses[-1])
            self.assertEqual([row["id"] for row in self.store.list_exports()], [receipt])

    def test_outside_workspace_and_protected_paths_are_refused(self):
        paths = [self.workspace.parent / "outside.md", self.workspace / "data/career/test.md"]
        with (
            patch("tkinter.filedialog.asksaveasfilename", side_effect=list(map(str, paths))),
            patch("tkinter.messagebox.askyesno", return_value=True),
            patch("tkinter.messagebox.showerror") as error,
        ):
            for _ in paths:
                self.window._export.invoke()
            self.assertEqual(error.call_count, 2)
        self.assertEqual(self.store.list_exports(), [])

    def test_fact_deleted_during_confirmation_blocks_acceptance_but_allows_rejection(self):
        fact = self.store.save_fact(
            key="脚本", category="project", statement="编写了脚本。",
            source_id=self.resume["id"], source_quote="编写了脚本。",
        )
        report = self.store.save_review(
            resume_id=self.resume["id"], job_id=None, title="脚本", changes=[],
            findings=[dict(text="项目经历", evidence_fact_ids=[fact["id"]])],
        )
        self.window.refresh()
        self.window._reports.selection_set(report["id"])
        self.parent.update()

        def delete_and_confirm(*args, **kwargs):
            self.store.forget_fact(fact["id"])
            return True

        with (
            patch("tkinter.messagebox.askyesno", side_effect=delete_and_confirm),
            patch("tkinter.messagebox.showerror") as error,
        ):
            self.window._accept.invoke()
            error.assert_called_once()
        self.assertEqual(self.store.review(report["id"])["status"], "draft")
        self.assertIn("已删除", self.window._evidence.get("1.0", "end"))
        self.assertTrue(self.window._export.instate(["disabled"]))
        with patch("tkinter.messagebox.askyesno", return_value=True):
            self.window._reject.invoke()
        self.assertEqual(self.store.review(report["id"])["status"], "rejected")
