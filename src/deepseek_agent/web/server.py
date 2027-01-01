"""回环 HTTP 适配器。静态资源白名单与受保护的 JSON API 分离。"""

import json
import secrets
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from typing import cast

from ..i18n import tr
from .controller import BusyError, LanguageSaveError, Payload, PendingCopyError, Workbench

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/render.js": ("render.js", "text/javascript"),
    "/language.js": ("language.js", "text/javascript"),
}
MAX_REQUEST = 256 * 1024
REJECTION_DRAIN_SECONDS = 0.2


def _encode(data: Payload) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class LocalServer(ThreadingHTTPServer):
    # 关闭前等待运行中的本地写入结束。
    daemon_threads = False

    def __init__(self, workbench: Workbench, port: int = 0) -> None:
        self.workbench = workbench
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), _Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    @property
    def launch_url(self) -> str:
        # 片段不会随静态资源请求发送到服务器。
        return f"{self.origin}/#{self.token}"

    def server_close(self) -> None:
        self.workbench.close()
        super().server_close()


class _Handler(BaseHTTPRequestHandler):
    timeout = 15
    server_version = "Agent"

    @property
    def local(self) -> LocalServer:
        return cast(LocalServer, self.server)

    def log_message(self, format: str, *args: object) -> None:
        # 不记录 URL、头信息或用户请求。
        pass

    def _headers(self, status: int, mime: str, size: int | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
                         "object-src 'none'; form-action 'none'; img-src 'self' data:")
        if size is not None:
            self.send_header("Content-Length", str(size))
        self.end_headers()

    def _json(self, data: Payload, status: int = 200) -> None:
        body = _encode(data)
        self._headers(status, "application/json", len(body))
        self.wfile.write(body)

    def _same_host(self) -> bool:
        return self.headers.get("Host") == f"127.0.0.1:{self.local.server_port}"

    def _reject_post(self, message: str, status: int) -> None:
        """先发出拒绝响应，再限时丢弃在途字节，避免 Windows 复位连接。"""
        self.close_connection = True
        try:
            self._json({"message": message}, status)
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            # RFC 9112 §9.6。只排空套接字，不解析请求体，也不根据对方声明的长度等待。
            deadline = monotonic() + REJECTION_DRAIN_SECONDS
            remaining = MAX_REQUEST
            while remaining:
                timeout = deadline - monotonic()
                if timeout <= 0:
                    break
                self.connection.settimeout(timeout)
                chunk = self.connection.recv(min(remaining, 8192))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            # 客户端已断开或等待超时，本次连接直接结束。
            return

    def do_GET(self) -> None:
        asset = ASSETS.get(self.path)
        if not self._same_host() or not asset:
            self._json({"message": tr("资源不存在。")}, 404)
            return
        filename, mime = asset
        body = (STATIC / filename).read_bytes()
        self._headers(200, mime, len(body))
        self.wfile.write(body)

    def _stream(self, payload: Payload) -> None:
        self.wfile.write(_encode(payload) + b"\n")
        self.wfile.flush()

    def _read_json(self) -> Payload:
        if self.headers.get_content_type() != "application/json":
            raise ValueError("需要 JSON 请求。")
        length = int(self.headers.get("Content-Length", "0"))
        if self.headers.get("Transfer-Encoding") or not 0 < length <= MAX_REQUEST:
            raise ValueError("请求长度无效，单次请求最多 256 KiB。")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("需要 JSON 对象。")
        return data

    def do_POST(self) -> None:
        if (not self._same_host()
                or self.headers.get("Origin", self.local.origin) != self.local.origin
                or not secrets.compare_digest(
                    self.headers.get("Authorization", "").encode(),
                    f"Bearer {self.local.token}".encode(),
                )):
            self._reject_post(tr("连接无效，请重新打开本机启动链接。"), 403)
            return
        if not self.path.startswith("/api/"):
            self._reject_post(tr("接口不存在。"), 404)
            return
        route = self.path[5:]
        app = self.local.workbench
        try:
            data = self._read_json()
            if route == "chat":
                final = app.chat(
                    data, lambda: self._headers(200, "application/x-ndjson"), self._stream
                )
                self._stream(final)
            else:
                self._json(app.request(route, data))
        except PendingCopyError as exc:
            self._json({"message": str(exc), "session_id": exc.session_id,
                        "copy_id": exc.copy_id}, 409)
        except BusyError as exc:
            self._json({"message": str(exc)}, 409)
        except LanguageSaveError:
            self._json({"message": tr("无法保存语言设置，请检查个人目录的写入权限。")}, 500)
        except (ValueError, RecursionError):
            self._reject_post(tr("请求参数无效或操作已过期。"), 400)
        except (ConnectionError, TimeoutError):
            return
        except Exception:
            self._json({"message": tr("本地操作失败，请检查会话和档案状态。")}, 500)
