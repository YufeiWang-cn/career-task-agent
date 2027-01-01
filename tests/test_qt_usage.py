"""用临时 SQLite 数据和离屏 Qt 控件核对本机用量汇总。"""

import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
try:
    from PySide6.QtCore import QDate, QEvent
    from PySide6.QtWidgets import QApplication, QProgressBar, QWidget
except ModuleNotFoundError as error:
    if error.name != "PySide6":
        raise
    raise unittest.SkipTest("未安装桌面依赖 PySide6") from error

from deepseek_agent.desktop.account import BalanceMonitor, DesktopUsage
from deepseek_agent.desktop.usage import UsageDialog
from deepseek_agent.i18n import tr, using_language
from deepseek_agent.models import UsageUpdate


class UsageDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("仅在 Qt 离屏平台运行")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.usage = DesktopUsage(Path(temp.name))
        self.parent = QWidget()
        self.monitor = BalanceMonitor(self.parent, "offline")
        self.addCleanup(self.close_widgets)
        clock = patch("deepseek_agent.desktop.usage.date", wraps=date)
        clock.start().today.return_value = date(2026, 1, 7)
        self.addCleanup(clock.stop)
        refresh = patch.object(self.monitor, "refresh")
        self.refresh = refresh.start()
        self.addCleanup(refresh.stop)
        self.addCleanup(self.refresh.assert_not_called)

    def close_widgets(self):
        self.parent.deleteLater()
        self.app.sendPostedEvents(self.parent, QEvent.Type.DeferredDelete)

    def open_dialog(self):
        dialog = UsageDialog(self.parent, self.monitor, self.usage)
        dialog.show()
        self.app.processEvents()
        return dialog

    def seed(self):
        # 近 30 天跨年，首尾两周均不完整。同日不同模型、同一模型多次调用各有样本。
        for day, model, incoming, outgoing in (
            ("2025-12-08", "alpha", 9000, 0),  # 范围之前
            ("2025-12-09", "alpha", 100, 20),
            ("2026-01-04", "alpha", 300, 50),  # 周日
            ("2026-01-04", "beta", 80, 20),
            ("2026-01-05", "beta", 225, 25),  # 周一
            ("2026-01-07", "alpha", 100, 30),
            ("2026-01-07", "alpha", 40, 10),
            ("2026-01-08", "beta", 9000, 0),  # 明天
        ):
            self.usage.store.record(
                model, UsageUpdate(incoming, outgoing, incoming + outgoing), day=date.fromisoformat(day),
            )

    @staticmethod
    def rows(dialog):
        table = dialog.table
        return [tuple(table.item(row, col).text() for col in range(5))
                for row in range(table.rowCount())]

    def assert_empty(self, dialog, message):
        self.assertEqual(self.rows(dialog), [])
        self.assertTrue(dialog.table.isHidden())
        self.assertFalse(dialog.empty.isHidden())
        self.assertEqual(dialog.empty.text(), message)
        self.assertEqual([item.text() for item in dialog.numbers], ["—"] * 4)

    def test_default_period_and_translated_controls(self):
        self.seed()
        for language, title, period, locale in (
            ("zh", "账户与 Token 用量", "近 30 天", "zh_CN"),
            ("en", "Account and token usage", "Last 30 days", "en_US"),
        ):
            with self.subTest(language=language), using_language(language):
                dialog = self.open_dialog()
                self.assertEqual(dialog.windowTitle(), title)
                self.assertEqual(dialog.period.currentText(), period)
                self.assertEqual(dialog.start.locale().name(), locale)
                self.assertEqual(dialog.end.locale().name(), locale)
                self.assertEqual(dialog.start.date(), QDate(2025, 12, 9))
                self.assertEqual(dialog.end.date(), QDate(2026, 1, 7))
                self.assertEqual(dialog.end.maximumDate(), dialog.end.date())
                self.assertEqual(dialog.model.currentText(), tr("全部模型"))
                self.assertEqual(dialog.table.horizontalHeaderItem(0).text(), tr("日期"))
                self.assertEqual([item.text() for item in dialog.numbers], ["1,000", "845", "155", "6"])
                self.assertEqual(self.rows(dialog), [
                    ("2026-01-07", "180", "140", "40", "2"),
                    ("2026-01-05", "250", "225", "25", "1"),
                    ("2026-01-04", "450", "380", "70", "2"),
                    ("2025-12-09", "120", "100", "20", "1"),
                ])
                if language == "en":
                    texts = [dialog.scope.text(), dialog.model.currentText()]
                    for combo in (dialog.period, dialog.group):
                        texts.extend(combo.itemText(i) for i in range(combo.count()))
                    texts.extend(item.accessibleName() for item in dialog.numbers)
                    texts.extend(dialog.table.horizontalHeaderItem(i).text() for i in range(6))
                    self.assertNotRegex(" ".join(texts), r"[\u3400-\u9fff]")
                dialog.close()

    def test_weekly_buckets_start_monday_and_clip_to_selected_range(self):
        self.seed()
        dialog = self.open_dialog()
        dialog.group.setCurrentIndex(1)
        self.assertEqual(dialog.table.horizontalHeaderItem(0).text(), tr("周区间"))
        self.assertEqual(self.rows(dialog), [
            ("2026-01-05 – 2026-01-07", "430", "365", "65", "3"),
            ("2025-12-29 – 2026-01-04", "450", "380", "70", "2"),
            ("2025-12-09 – 2025-12-14", "120", "100", "20", "1"),
        ])
        for period, start, total in (
            (0, QDate(2026, 1, 7), "180"),
            (1, QDate(2026, 1, 5), "430"),
            (2, QDate(2026, 1, 1), "880"),
            (3, QDate(2025, 12, 9), "1,000"),
        ):
            dialog.period.setCurrentIndex(period)
            self.assertEqual(dialog.period.currentIndex(), period)
            self.assertEqual(dialog.start.date(), start)
            self.assertEqual(dialog.numbers[0].text(), total)

    def test_model_filter_updates_totals_and_share_across_views(self):
        self.seed()
        dialog = self.open_dialog()
        dialog.group.setCurrentIndex(2)
        self.assertEqual(dialog.table.horizontalHeaderItem(0).text(), tr("请求模型"))
        self.assertEqual(self.rows(dialog), [
            ("alpha", "650", "540", "110", "4"),
            ("beta", "350", "305", "45", "2"),
        ])
        bar = dialog.table.cellWidget(0, 5).findChild(QProgressBar)
        self.assertEqual(bar.accessibleName(), "65.0%")
        dialog.model.setCurrentIndex(dialog.model.findData("beta"))
        self.assertEqual(self.rows(dialog), [("beta", "350", "305", "45", "2")])
        self.assertEqual([item.text() for item in dialog.numbers], ["350", "305", "45", "2"])
        bar = dialog.table.cellWidget(0, 5).findChild(QProgressBar)
        self.assertEqual(bar.value(), bar.maximum())
        dialog.group.setCurrentIndex(0)
        self.assertEqual(self.rows(dialog), [
            ("2026-01-05", "250", "225", "25", "1"),
            ("2026-01-04", "100", "80", "20", "1"),
        ])
        dialog.period.setCurrentIndex(0)
        self.assert_empty(dialog, tr("所选范围内暂无用量记录。"))
        dialog.model.setCurrentIndex(0)
        self.assertEqual(dialog.numbers[0].text(), "180")

    def test_custom_range_is_inclusive_and_reversed_dates_clear_results(self):
        self.seed()
        dialog = self.open_dialog()
        dialog.start.setDate(QDate(2026, 1, 4))
        dialog.end.setDate(QDate(2026, 1, 5))
        self.assertEqual(dialog.period.currentText(), tr("自定义"))
        self.assertEqual(dialog.numbers[0].text(), "700")
        dialog.start.setDate(QDate(2026, 1, 5))
        self.assertEqual(dialog.numbers[0].text(), "250")
        with patch.object(self.usage.store, "query") as query:
            dialog.end.setDate(QDate(2026, 1, 4))
            query.assert_not_called()
        self.assert_empty(dialog, tr("开始日期不能晚于结束日期。"))
        dialog.period.setCurrentIndex(3)
        self.assertEqual(dialog.numbers[0].text(), "1,000")

    def test_query_failure_removes_previous_results_and_can_recover(self):
        self.seed()
        with using_language("en"):
            dialog = self.open_dialog()
            self.assertEqual(dialog.table.rowCount(), 4)
            with patch.object(self.usage.store, "query", side_effect=sqlite3.OperationalError("private")):
                dialog.group.setCurrentIndex(1)
            self.assert_empty(dialog, tr("无法读取本机用量，请检查数据目录或稍后重试。"))
            self.assertNotIn("private", dialog.empty.text())
            dialog.group.setCurrentIndex(2)
            self.assertFalse(dialog.table.isHidden())
            self.assertTrue(dialog.empty.isHidden())
            self.assertEqual(dialog.table.rowCount(), 2)

    def test_empty_profile_and_incomplete_usage_warning(self):
        self.usage.write_failed.set()
        dialog = self.open_dialog()
        self.assert_empty(dialog, tr("所选范围内暂无用量记录。"))
        self.assertEqual(dialog.warning.text(), tr("本次运行有用量未能保存，统计可能不完整。"))
        self.assertFalse(self.usage.store.path.exists())

    def test_explicit_zero_report_counts_as_a_call_and_has_zero_share(self):
        self.usage.store.record("alpha", UsageUpdate(0, 0, 0), day=date(2026, 1, 7))
        dialog = self.open_dialog()
        self.assertEqual([item.text() for item in dialog.numbers], ["0", "0", "0", "1"])
        self.assertEqual(self.rows(dialog), [("2026-01-07", "0", "0", "0", "1")])
        bar = dialog.table.cellWidget(0, 5).findChild(QProgressBar)
        self.assertEqual(bar.value(), 0)
        self.assertEqual(bar.accessibleName(), "0.0%")

    def test_unavailable_model_list_still_allows_grouping_all_models(self):
        self.seed()
        with patch.object(self.usage.store, "models", side_effect=sqlite3.OperationalError("private")):
            dialog = self.open_dialog()
        self.assertEqual(dialog.warning.text(), tr("无法加载模型列表，请重新打开用量窗口。"))
        self.assertEqual(dialog.model.count(), 1)
        self.assertIsNone(dialog.model.currentData())
        dialog.group.setCurrentIndex(2)
        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertEqual(dialog.numbers[0].text(), "1,000")
