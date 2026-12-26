"""拒绝本机工作台请求后，先送达响应，再限时、限量排空连接。"""

import io
import socket
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.web import server


class RejectedPostTests(unittest.TestCase):
    def reject(self, receive):
        connection = Mock()
        connection.makefile.return_value = io.BytesIO(
            b"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:8000\r\nContent-Length: 2\r\n\r\n"
        )
        connection.recv.side_effect = receive
        local = SimpleNamespace(server_port=8000, origin="http://127.0.0.1:8000", token="local")
        # 不提供工作台，拒绝路径不能触发业务操作。
        server._Handler(connection, ("127.0.0.1", 50000), local)
        wire = b"".join(call.args[0] for call in connection.sendall.call_args_list)
        self.assertIn(b"403 Forbidden", wire)
        self.assertIn("连接无效".encode(), wire)
        connection.shutdown.assert_called_once_with(socket.SHUT_WR)
        calls = [call[0] for call in connection.method_calls]
        last_write = max(i for i, name in enumerate(calls) if name == "sendall")
        self.assertLess(last_write, calls.index("shutdown"))
        self.assertLess(calls.index("shutdown"), calls.index("recv"))
        return connection

    def test_rejection_precedes_late_body_and_disconnect(self):
        for tail in (b"", TimeoutError(), ConnectionResetError()):
            with self.subTest(tail=tail), patch.object(server, "monotonic", return_value=0):
                conn = self.reject([b"{}", tail])
                self.assertEqual(conn.recv.call_count, 2)

    def test_discard_stops_at_byte_limit_even_if_sender_keeps_writing(self):
        with patch.object(server, "MAX_REQUEST", 10), patch.object(server, "monotonic", return_value=0):
            conn = self.reject([b"123456", b"7890"])
        self.assertEqual([call.args[0] for call in conn.recv.call_args_list], [10, 4])

    def test_slow_input_does_not_extend_deadline(self):
        with patch.object(server, "monotonic", side_effect=[0, 0, server.REJECTION_DRAIN_SECONDS]):
            conn = self.reject([b"{"])
        self.assertEqual(conn.recv.call_count, 1)
        conn.settimeout.assert_called_with(server.REJECTION_DRAIN_SECONDS)
