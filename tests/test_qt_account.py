"""离屏核对标准版余额、账户入口和已接入运行时的用量记录。"""

from datetime import date
from decimal import Decimal
from threading import Event
from unittest.mock import patch

from test_qt_window import TextDelta, WorkspaceCase

from deepseek_agent.desktop import app
from deepseek_agent.desktop.account import DesktopUsage
from deepseek_agent.desktop.usage import UsageDialog
from deepseek_agent.i18n import get_language, set_language
from deepseek_agent.models import DeepSeekModel, UsageUpdate
from deepseek_agent.models.balance import AccountBalance, Balance, BalanceError


def sample(value="25.50"):
    return AccountBalance(True, (Balance("CNY", Decimal(value), Decimal("0"), Decimal(value)),))


class AccountTests(WorkspaceCase):
    def setUp(self):
        self.addCleanup(set_language, get_language(), persist=False)
        super().setUp()
        self.fetch = self._patch(patch("deepseek_agent.desktop.account.fetch_balance"))
        self.fetch.return_value = sample()

    def finish_check(self):
        self.wait_for(lambda: not self.win.balance.busy)

    def test_account_links_use_only_the_public_platform_address(self):
        captured = []

        def visit(dialog):
            self.assertIsInstance(dialog, UsageDialog)
            captured.append(dialog.windowTitle())
            dialog.visit.click()
            dialog.deleteLater()

        self.browser.return_value = True
        self.win.account_button.click()
        with patch.object(self.win, "show_dialog", visit):
            self.win.usage_button.click()
        self.assertEqual(captured, ["账户与 Token 用量"])
        self.assertEqual(self.browser.call_count, 2)
        for arguments in self.browser.call_args_list:
            self.assertEqual(arguments.args[0].toString(), "https://platform.deepseek.com/")
        self.browser.reset_mock()
        self.fetch.assert_not_called()
        self.assertEqual(self.model.requests, [])

    def test_browser_failure_has_manual_address_and_no_key(self):
        self.browser.return_value = False
        self.win.account_button.click()
        self.browser.reset_mock()
        self.warning.assert_called_once()
        message = self.warning.call_args.args[2]
        self.assertIn("https://platform.deepseek.com/", message)
        self.assertNotIn(self.win.profile.key, message)
        self.warning.reset_mock()

    def test_initial_query_and_failure_keep_last_balance_on_language_switch(self):
        controller = app.Application(self.win.directory)
        controller.show(self.win)
        self.finish_check()
        self.fetch.assert_called_once_with(self.win.profile.key)
        self.assertIn("¥25.50", self.win.usage_button.text())
        self.fetch.side_effect = BalanceError("timeout")
        self.win.balance.refresh()
        self.finish_check()
        self.assertIn("上次余额", self.win.usage_button.text())
        self.assertIn("超时", self.win.usage_button.toolTip())
        self.win.language_button.click()
        self.assertIn("Last balance", self.win.usage_button.text())
        self.assertIn("¥25.50", self.win.usage_button.text())
        self.assertIn("timed out", self.win.usage_button.toolTip())
        self.assertEqual(self.fetch.call_count, 2)

    def test_dialog_refresh_handles_multiple_currencies_and_unavailable_account(self):
        monitor = self.win.balance
        dialog = UsageDialog(self.win, monitor, self.win.usage)
        dialog.show()
        self.fetch.return_value = AccountBalance(False, (
            Balance("USD", Decimal("1.0001"), Decimal("0.25"), Decimal("0.7501")),
            Balance("CNY", Decimal("0.00"), Decimal("0"), Decimal("0")),
        ))
        dialog.refresh.click()
        self.assertFalse(dialog.refresh.isEnabled())
        self.finish_check()
        self.assertTrue(dialog.refresh.isEnabled())
        for value in ("USD", "1.0001", "0.7501", "CNY", "0.00", "余额不足"):
            self.assertIn(value, dialog.balance.text())
        self.assertIn("$1.0001 / ¥0.00", self.win.usage_button.text())
        self.assertFalse(self.win.usage.store.path.exists())
        dialog.reject()

    def test_duplicate_clicks_coalesce_but_final_report_schedules_one_fresh_query(self):
        pending = Event()
        started = Event()

        def respond(key):
            started.set()
            pending.wait(4)
            return sample()

        self.fetch.side_effect = respond
        self.win.balance.refresh()
        try:
            self.wait_for(started.is_set)
            self.win.balance.refresh()
            self.win.language_button.click()
            self.win.balance.after_turn(self.win.usage)
            self.win.usage.record("demo", UsageUpdate(10, 4, 14))
            self.win.balance.after_turn(self.win.usage)
            self.fetch.assert_called_once()
        finally:
            pending.set()
        self.finish_check()
        self.assertEqual(self.fetch.call_count, 2)
        self.assertIn("Balance", self.win.usage_button.text())

    def test_failure_does_not_disclose_exceptions_or_imply_a_zero_balance(self):
        self.fetch.side_effect = RuntimeError("sensitive-example")
        self.win.balance.refresh()
        self.finish_check()
        self.assertIn("未获取", self.win.usage_button.text())
        self.assertNotIn("sensitive", self.win.usage_button.toolTip())
        self.assertNotIn("0", self.win.usage_button.text())
        self.assertTrue(self.win.submit.isEnabled())

    def test_storage_failure_is_visible_without_replaying_the_request(self):
        with patch.object(self.win.usage.store, "record", side_effect=OSError("private")):
            self.win.usage.record("demo", UsageUpdate(9, 2, 11))
        dialog = UsageDialog(self.win, self.win.balance, self.win.usage)
        self.assertIn("未能保存", dialog.warning.text())
        self.assertNotIn("private", dialog.warning.text())
        self.assertFalse(self.model.requests)
        dialog.reject()

    def test_production_window_records_real_reports_and_refreshes_once_per_turn(self):
        directory = self.win.directory.parent / "isolated"
        with patch.object(app, "build_file_logger", return_value=None):
            window = app.build_window(self.win.profile, directory, lambda _: None)
        self.addCleanup(window.deleteLater)
        self.fetch.assert_not_called()
        with patch.object(DeepSeekModel, "stream", return_value=iter([
            TextDelta("done"), UsageUpdate(15, 2, 17), UsageUpdate(15, 3, 18),
        ])) as stream:
            window.prompt.setPlainText("offline request")
            window.submit.click()
            self.assertFalse(window.usage_button.isEnabled())
            self.wait_for(lambda: window.worker is None and not window.balance.busy)
        self.assertTrue(window.usage_button.isEnabled())
        stream.assert_called_once()
        self.fetch.assert_called_once()
        today = date.today()
        rows = DesktopUsage(directory).store.query(today, today)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].model, window.agent.model_name)
        self.assertEqual((rows[0].calls, rows[0].total_tokens), (1, 18))
        self.assertFalse(self.win.usage.store.path.exists())
