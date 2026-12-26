"""桌面发行包的模型自检必须离线走完真实工具循环。"""

import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.desktop import sdk_check
from deepseek_agent.tools import CalculatorTool


class DesktopSdkCheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "probe"
        for target in ("socket.getaddrinfo", "socket.socket.connect"):
            guard = patch(target, side_effect=AssertionError("自检不应解析地址或建立连接"))
            blocked = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(blocked.assert_not_called)

    def test_runs_real_tool_without_network(self):
        with patch.object(CalculatorTool, "execute", autospec=True,
                          side_effect=CalculatorTool.execute) as execute:
            sdk_check.check_chat(self.root)
        execute.assert_called_once()
        self.assertEqual(execute.call_args.args[1], {"expression": "6*7"})

    def test_never_reuses_an_existing_profile_directory(self):
        self.root.mkdir()
        with self.assertRaises(FileExistsError):
            sdk_check.check_chat(self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_missing_usage_cannot_be_masked_by_token_estimates(self):
        stream = sdk_check._stream

        def without_usage(tool_turn):
            return (chunk for chunk in stream(tool_turn) if b'"usage"' not in chunk)

        with (
            patch.object(sdk_check, "_stream", without_usage),
            self.assertRaisesRegex(RuntimeError, "用量"),
        ):
            sdk_check.check_chat(self.root)

    def test_wrong_tool_result_cannot_pass_with_a_canned_final_answer(self):
        with (
            patch.object(CalculatorTool, "execute", return_value="41"),
            self.assertRaisesRegex(RuntimeError, "工具结果"),
        ):
            sdk_check.check_chat(self.root)

    def test_no_transport_fallback_if_sdk_client_is_unknown(self):
        with (
            patch.object(sdk_check, "DefaultHttpxClient", socket.socket),
            self.assertRaisesRegex(RuntimeError, "传输"),
        ):
            sdk_check.check_chat(self.root)
