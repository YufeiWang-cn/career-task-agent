"""Qt 求职窗口只使用离屏平台、临时工作区和合成档案。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget
except ModuleNotFoundError as error:
    if error.name != "PySide6":
        raise
    raise unittest.SkipTest("未安装 PySide6，跳过离屏窗口测试。") from error

from deepseek_agent.career.domain import CareerDataError
from deepseek_agent.career.service import CareerService
from deepseek_agent.career.store import CareerStore
from deepseek_agent.desktop import career


class CareerQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        if cls.qt.platformName() != "offscreen":
            raise unittest.SkipTest("只允许在 offscreen 平台运行")

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = self.root / "合成工作区"
        self.workspace.mkdir()
        self.store = CareerStore(self.root / "profile.sqlite3")
        self.app = CareerService(self.store, self.workspace, 100_000).application
        self.parent = QWidget()
        self.addCleanup(self.parent.deleteLater)
        self.resume = self.store.import_document("resume", "合成简历", "设计接口。完成测试。")
        self.fact = self.save_fact()
        self.confirm_prompt = career._confirm
        self.confirm = self.mock(career, "_confirm", False)
        self.error = self.mock(career, "_error", None)
        self.open_file = self.mock(career.QFileDialog, "getOpenFileName", ("", ""))
        self.save_file = self.mock(career.QFileDialog, "getSaveFileName", ("", ""))

    def mock(self, module, name, value):
        mock = patch.object(module, name, return_value=value)
        self.addCleanup(mock.stop)
        return mock.start()

    def save_fact(self, statement="设计接口。", key="职责"):
        return self.store.save_fact(
            key=key, category="project", statement=statement, source_id=self.resume["id"],
            source_quote=statement,
        )

    def save_review(self, title="合成建议"):
        return self.store.save_review(
            resume_id=self.resume["id"], job_id=None, title=title, changes=[],
            findings=[dict(text="说明设计思路。", evidence_fact_ids=[self.fact["id"]])],
            general_advice=["核对项目成果。"],
        )

    def test_resume_cancel_inside_outside_and_sensitive(self):
        def choose(path):
            self.open_file.return_value = str(path), ""
            return career.choose_resume(self.parent, self.workspace)

        self.assertIsNone(choose(""))
        inside = self.workspace / "本机.pdf"
        inside.write_bytes(b"synthetic pdf")
        self.assertEqual(choose(inside), inside.name)
        outside = self.root / "个人姓名.md"
        outside.write_bytes(b"synthetic text")
        self.assertIsNone(choose(outside))
        self.assertEqual(list(self.workspace.iterdir()), [inside])
        self.confirm.return_value = True
        copy = choose(outside)
        self.assertNotIn("个人姓名", copy)
        self.assertEqual((self.workspace / copy).read_bytes(), outside.read_bytes())
        self.assertIsNone(choose(self.root / "secret.txt"))
        self.assertEqual(self.confirm.call_count, 2)
        self.error.assert_called_once()

    def test_copy_resume_defaults_to_cancel_and_requires_explicit_consent(self):
        source = self.root / "outside.txt"
        source.write_bytes(b"synthetic resume")
        self.open_file.return_value = str(source), ""
        self.confirm.side_effect = self.confirm_prompt

        def check_choice(box):
            self.assertEqual(box.buttonRole(box.defaultButton()), box.ButtonRole.RejectRole)
            self.assertIs(box.defaultButton(), box.escapeButton())
            box.defaultButton().click()

        with patch.object(career.QMessageBox, "exec", check_choice):
            self.assertIsNone(career.choose_resume(self.parent, self.workspace))
        self.confirm.assert_called_once()
        self.error.assert_not_called()
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_memory_selected_content_and_delete(self):
        other = self.save_fact("完成测试。", "验收")
        dialog = career.CareerMemoryDialog(self.parent, self.app)
        self.assertTrue(dialog._body.isReadOnly())
        for index in range(2):
            dialog._list.setCurrentItem(dialog._list.topLevelItem(index))
            if dialog._selected() == other["id"]:
                break
        for text in ("合成简历", "验收", "完成测试。"):
            self.assertIn(text, dialog._body.toPlainText())
        self.assertNotIn(other["id"], dialog._body.toPlainText())
        dialog._delete.click()
        self.assertEqual(dialog._list.topLevelItemCount(), 2)
        self.confirm.return_value = True
        dialog._delete.click()
        self.assertEqual(dialog._selected(), self.fact["id"])
        dialog._delete.click()
        self.assertFalse(dialog._delete.isEnabled())
        self.assertIn("还没有", dialog._body.toPlainText())

    def test_changed_fact_and_read_failure_disable_destructive_action(self):
        dialog = career.CareerMemoryDialog(self.parent, self.app)
        self.save_fact("完成测试。")
        self.confirm.return_value = True
        dialog._delete.click()
        self.assertIn("未删除", dialog._notice.text())
        self.assertIn("完成测试。", dialog._body.toPlainText())
        with patch.object(self.app, "execute", side_effect=CareerDataError("合成错误")):
            dialog.refresh()
        self.assertFalse(dialog._delete.isEnabled())
        self.assertEqual(dialog._list.topLevelItemCount(), 0)
        self.assertIn("合成错误", dialog._body.toPlainText())

    def test_report_empty_read_accept_reject_and_retain_selection(self):
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.assertFalse(dialog._accept.isEnabled())
        report = self.save_review()
        dialog.refresh()
        self.save_review("另一份报告")
        dialog.refresh()
        self.assertEqual(dialog._selected(), report["id"])
        self.assertIn("说明设计思路", dialog._body.toPlainText())
        self.assertIn("原话「设计接口。」", dialog._evidence.toPlainText())
        dialog._accept.click()
        self.assertEqual(self.store.review(report["id"])["status"], "draft")
        self.confirm.return_value = True
        dialog._accept.click()
        self.assertEqual(self.store.review(report["id"])["status"], "accepted")
        dialog._reject.click()
        self.assertEqual(self.store.review(report["id"])["status"], "rejected")

    def test_reading_body_and_sources_does_not_change_the_archive(self):
        report = self.save_review()
        generation = self.store.generation
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.assertEqual(dialog._list.topLevelItemCount(), 1)
        self.assertEqual(dialog._selected(), report["id"])
        self.assertTrue(dialog._body.isReadOnly())
        self.assertTrue(dialog._evidence.isReadOnly())
        self.assertIn(self.fact["source_quote"], dialog._evidence.toPlainText())
        self.assertIn(self.fact["source_id"], dialog._evidence.toPlainText())
        self.assertEqual(self.store.generation, generation)

    def test_outdated_report_remains_readable_and_can_only_be_rejected(self):
        self.save_review()
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.save_fact("完成测试。")
        dialog.refresh()
        self.assertIn("已更新", dialog._evidence.toPlainText())
        self.assertIn("已过期", dialog._heading.text())
        self.assertIn("说明设计思路", dialog._body.toPlainText())
        self.assertFalse(dialog._accept.isEnabled())
        self.assertFalse(dialog._export.isEnabled())
        self.assertTrue(dialog._reject.isEnabled())

    def test_export_notice_does_not_follow_selection_between_identical_titles(self):
        self.save_review("同名建议")
        self.save_review("同名建议")
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        first = dialog._selected()
        target = self.workspace / "第一份建议.md"
        self.save_file.return_value = str(target), ""
        self.confirm.return_value = True
        dialog._export.click()
        self.assertIn(target.name, dialog._notice.text())
        dialog.refresh()
        self.assertEqual(dialog._selected(), first)
        self.assertIn(target.name, dialog._notice.text())
        dialog._list.setCurrentItem(dialog._list.topLevelItem(1))
        self.assertNotEqual(dialog._selected(), first)
        self.assertEqual(dialog._notice.text(), "")
        self.assertEqual(self.store.review(dialog._selected())["status"], "draft")
        dialog._accept.click()
        self.assertIn("已接受", dialog._notice.text())
        dialog._list.setCurrentItem(dialog._list.topLevelItem(0))
        self.assertEqual(dialog._selected(), first)
        self.assertEqual(dialog._notice.text(), "")
        self.assertEqual(self.store.review(first)["status"], "draft")
        self.assertEqual(len(self.store.list_exports()), 1)

    def test_refresh_clears_old_decision_and_export_after_report_changes(self):
        report = self.save_review()
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.confirm.return_value = True
        dialog._accept.click()
        dialog.refresh()
        self.assertIn("已接受", dialog._notice.text())
        self.store.decide_review(report["id"], "rejected")
        dialog.refresh()
        self.assertIn("已拒绝", dialog._heading.text())
        self.assertEqual(dialog._notice.text(), "")
        target = self.workspace / "审阅版本.md"
        self.save_file.return_value = str(target), ""
        dialog._export.click()
        self.assertIn(target.name, dialog._notice.text())
        self.save_fact("完成测试。")
        dialog.refresh()
        self.assertIn("已过期", dialog._heading.text())
        self.assertEqual(dialog._notice.text(), "")
        self.assertFalse(dialog._export.isEnabled())
        self.assertTrue(target.exists())

    def test_failed_report_refresh_clears_last_action_notice(self):
        self.save_review()
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.confirm.return_value = True
        dialog._reject.click()
        self.assertIn("已拒绝", dialog._notice.text())
        with patch.object(self.app, "execute", side_effect=CareerDataError("合成错误")):
            dialog.refresh()
        self.assertIn("合成错误", dialog._body.toPlainText())
        self.assertFalse(dialog._accept.isEnabled())
        self.assertEqual(dialog._notice.text(), "")

    def test_stale_evidence_rechecked_after_confirmation(self):
        report = self.save_review()
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)

        def revise(*args):
            self.save_fact("完成测试。")
            return True

        self.confirm.side_effect = revise
        dialog._accept.click()
        self.error.assert_called_once()
        self.assertEqual(self.store.review(report["id"])["status"], "draft")
        self.assertIn("已更新至", dialog._evidence.toPlainText())
        self.assertNotIn("完成测试", dialog._evidence.toPlainText())
        self.assertFalse(dialog._export.isEnabled())
        self.assertFalse(dialog._accept.isEnabled())
        self.store.forget_fact(self.fact["id"])
        dialog.refresh()
        self.assertIn("已删除", dialog._evidence.toPlainText())
        self.confirm.side_effect = None
        self.confirm.return_value = True
        dialog._reject.click()
        self.assertEqual(self.store.review(report["id"])["status"], "rejected")

    def test_legacy_report_and_evidence_warning(self):
        self.store.save_review(
            resume_id=self.resume["id"], job_id=None, title="旧建议", changes=[],
            markdown="## 原报告\n保留历史内容。",
        )
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.assertIn("保留历史内容", dialog._body.toPlainText())
        self.assertIn("缺少完整", dialog._evidence.toPlainText())
        self.assertFalse(dialog._accept.isEnabled())
        self.assertFalse(dialog._export.isEnabled())

    def test_export_cancel_confirm_reuse_and_protect_edits(self):
        self.save_review()
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        dialog._export.click()
        self.confirm.assert_not_called()
        target = self.workspace / "修改建议.md"
        self.save_file.return_value = str(target.with_suffix("")), ""
        dialog._export.click()
        self.assertFalse(target.exists())
        self.confirm.return_value = True
        dialog._export.click()
        self.assertIn("核对项目成果", target.read_text(encoding="utf-8"))
        dialog._export.click()
        self.assertIn("复用", dialog._notice.text())
        self.assertEqual(len(self.store.list_exports()), 1)
        target.write_bytes(b"manual changes")
        dialog._export.click()
        self.error.assert_called_once()
        self.assertEqual(target.read_bytes(), b"manual changes")

    def test_export_refuses_outside_and_protected_paths(self):
        self.save_review()
        dialog = career.CareerReportDialog(self.parent, self.app, self.workspace)
        self.confirm.return_value = True
        for path in (self.root / "outside.md", self.workspace / "data/career/test.md"):
            self.save_file.return_value = str(path), ""
            dialog._export.click()
            self.assertFalse(path.exists())
        self.assertEqual(self.error.call_count, 2)
        self.assertEqual(self.store.list_exports(), [])

    def test_offscreen_fullscreen_and_escape(self):
        self.save_review()
        for dialog in (
            career.CareerMemoryDialog(self.parent, self.app),
            career.CareerReportDialog(self.parent, self.app, self.workspace),
        ):
            dialog.show()
            self.qt.processEvents()
            QTest.keyClick(dialog._body, Qt.Key.Key_F11)
            self.qt.processEvents()
            self.assertTrue(dialog.isFullScreen())
            QTest.keyClick(dialog._body, Qt.Key.Key_Escape)
            self.assertFalse(dialog.isFullScreen())
            self.assertTrue(dialog.isVisible())
            QTest.keyClick(dialog._body, Qt.Key.Key_Escape)
            self.assertFalse(dialog.isVisible())
