"""模拟 HTTPS 请求测试余额查询，不访问网络或读取真实密钥。"""

import io
import json
import os
import ssl
import traceback
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from http.client import HTTPException
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.models.balance import AccountBalance, Balance, BalanceError, fetch_balance


KEY = "sk-dummy-for-local-test"
CNY = {
    "currency": "CNY",
    "total_balance": "110.00",
    "granted_balance": "10.00",
    "topped_up_balance": "100.00",
}


class Response(io.BytesIO):
    def __init__(self, data, status):
        super().__init__(data)
        self.status = status
        self.reads = []

    def read(self, size=-1):
        self.reads.append(size)
        return super().read(size)


class BalanceTests(unittest.TestCase):
    def setUp(self):
        mock = patch("deepseek_agent.models.balance.HTTPSConnection")
        self.connect = mock.start()
        self.addCleanup(mock.stop)
        self.connection = self.connect.return_value

    def serve(self, data, status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode("utf-8")
        response = Response(data, status)
        self.connection.getresponse.return_value = response
        return response

    def assert_rejected(self, code, key=KEY):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            try:
                fetch_balance(key)
            except BalanceError as error:
                self.assertEqual(error.code, code)
                self.assertEqual(error.args, (code,))
                self.assertIsNone(error.__cause__)
                self.assertIsNone(error.__context__)
                self.assertNotIn(KEY, traceback.format_exc())
            else:
                self.fail("未拒绝异常响应")
        self.assertNotIn(KEY, output.getvalue())

    def test_only_one_authenticated_get_to_official_host(self):
        response = self.serve({"is_available": True, "balance_infos": [CNY]})
        with patch.dict(os.environ, {
            "DEEPSEEK_API_KEY": "unused",
            "DEEPSEEK_BASE_URL": "https://example.invalid",
            "HTTPS_PROXY": "https://example.invalid",
        }):
            result = fetch_balance(KEY)
        self.assertEqual(result, AccountBalance(True, (
            Balance("CNY", Decimal("110.00"), Decimal("10.00"), Decimal("100.00")),
        )))
        self.connect.assert_called_once_with("api.deepseek.com", timeout=5)
        self.connection.set_debuglevel.assert_called_once_with(0)
        self.connection.request.assert_called_once_with(
            "GET", "/user/balance",
            headers={"Authorization": f"Bearer {KEY}", "Accept": "application/json"},
        )
        self.assertEqual(response.reads, [65537])
        self.assertTrue(response.closed)
        self.connection.close.assert_called_once()

    def test_preserves_precise_values_order_and_availability_without_converting_currencies(self):
        usd = dict(CNY, currency="USD", total_balance="-0.00000000000000000071",
                   granted_balance="0.000", topped_up_balance="-0.00000000000000000071")
        self.serve({"is_available": False, "balance_infos": [usd, CNY], "extra": "ignored"})
        result = fetch_balance(KEY)
        self.assertIs(result.is_available, False)
        first, second = result.balances
        self.assertEqual(first.currency, "USD")
        self.assertIsInstance(first.total_balance, Decimal)
        self.assertEqual(first.total_balance, Decimal(usd["total_balance"]))
        self.assertEqual(str(first.granted_balance), "0.000")
        self.assertEqual(second.currency, "CNY")
        self.assertEqual(str(second.topped_up_balance), "100.00")

    def test_empty_balance_list_is_not_a_zero_amount(self):
        self.serve({"is_available": False, "balance_infos": []})
        self.assertEqual(fetch_balance(KEY), AccountBalance(False, ()))

    def test_malformed_key_rejected_before_connection(self):
        for key in ("", " ", "a b", KEY + "\r\nX-Test: value", KEY + "\n", "密钥"):
            with self.subTest(key=key):
                self.assert_rejected("invalid_key", key)
        self.connect.assert_not_called()

    def test_no_redirect_following_or_error_body_reads(self):
        for status, code in (
            (301, "redirect"), (302, "redirect"), (307, "redirect"), (308, "redirect"),
            (401, "invalid_key"), (403, "forbidden"), (429, "rate_limit"),
            (204, "service"), (500, "service"),
        ):
            with self.subTest(status=status):
                self.connect.reset_mock()
                response = self.serve(KEY.encode(), status)
                self.assert_rejected(code)
                self.connect.assert_called_once()
                self.connection.request.assert_called_once()
                self.assertEqual(response.reads, [])
                self.assertTrue(response.closed)
                self.connection.close.assert_called_once()

    def test_transport_exceptions_and_echoed_secrets_do_not_escape(self):
        for failure, code in (
            (TimeoutError(KEY), "timeout"), (OSError(KEY), "network"),
            (ssl.SSLError(KEY), "network"), (HTTPException(KEY), "network"),
        ):
            with self.subTest(failure=type(failure)):
                self.connection.reset_mock()
                self.connection.getresponse.side_effect = failure
                self.assert_rejected(code)
                self.connection.close.assert_called_once()

    def test_read_limit_applies_even_to_otherwise_valid_json(self):
        data = json.dumps({"is_available": True, "balance_infos": [CNY]}).encode()
        self.serve(data.ljust(65536))
        self.assertTrue(fetch_balance(KEY).is_available)
        response = self.serve(data.ljust(70000))
        self.assert_rejected("invalid_response")
        self.assertEqual(response.reads, [65537])
        self.assertTrue(response.closed)

    def test_rejects_malformed_or_ambiguous_responses(self):
        for data in (
            b"\xff", b"[]" + KEY.encode(), b"[" * 1500, [], None, {},
            b'{"is_available":true,"is_available":false,"balance_infos":[]}',
            {"is_available": True}, {"balance_infos": []},
            {"is_available": 1, "balance_infos": [CNY]},
            {"is_available": True, "balance_infos": {}},
            {"is_available": True, "balance_infos": [CNY, None]},
            {"is_available": False, "balance_infos": [dict(CNY, currency="EUR")]},
        ):
            with self.subTest(data=repr(data)[:70]):
                self.serve(data)
                self.assert_rejected("invalid_response")

    def test_rejects_missing_non_decimal_or_non_finite_amounts(self):
        for name in ("total_balance", "granted_balance", "topped_up_balance"):
            for value in (None, True, 1, 0.1, "1e90", "NaN", "Infinity", "", " 1", "9" * 65):
                with self.subTest(name=name, value=value):
                    item = CNY.copy()
                    if value is None:
                        del item[name]
                    else:
                        item[name] = value
                    self.serve({"is_available": True, "balance_infos": [item]})
                    self.assert_rejected("invalid_response")


if __name__ == "__main__":
    unittest.main()
