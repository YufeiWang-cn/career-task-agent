"""在临时目录用模拟的 Release、附件和 HTTPS 响应核对下载，禁止真实网络访问。"""

import hashlib
import io
import os
import tempfile
import unittest
from contextlib import ExitStack
from http.client import HTTPException, HTTPResponse
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import update_download as download
from deepseek_agent.updates import UpdateError, UpdateInfo


RELEASES = "https://github.com/YufeiWang-cn/career-task-agent/releases"
INFO = UpdateInfo("1.2.3", RELEASES + "/tag/v1.2.3")
WINDOWS = "CareerTask-Setup-1.2.3.exe"
CONTENT = b"offline package" * 10000
DIGEST = hashlib.sha256(CONTENT).hexdigest()


def asset(name, data):
    return dict(name=name, state="uploaded", size=len(data),
                browser_download_url=f"{RELEASES}/download/v1.2.3/{name}",
                digest="sha256:" + hashlib.sha256(data).hexdigest())


class DownloadTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        mkdtemp = tempfile.mkdtemp
        stack.enter_context(patch.object(
            download.tempfile, "mkdtemp", side_effect=lambda **kwargs: mkdtemp(dir=self.root, **kwargs),
        ))
        self.connect = stack.enter_context(patch.object(download, "HTTPSConnection"))
        self.latest = stack.enter_context(patch.object(download.updates, "_latest_release"))
        stack.enter_context(patch("sys.platform", "win32"))
        self.machine = stack.enter_context(patch.object(download.updates, "machine", return_value="AMD64"))
        self.getresponse = self.connect.return_value.getresponse
        self.events = []
        self.prepare()

    def response(self, data=b"", status=200, **headers):
        # 让标准库在内存中按真实 HTTP 响应解析重定向、长度和分块数据。
        head = f"HTTP/1.1 {status} test\r\n"
        head += "".join(f"{key}: {value}\r\n" for key, value in headers.items())
        sock = Mock()
        sock.makefile.return_value = io.BytesIO(head.encode("ascii") + b"\r\n" + data)
        result = HTTPResponse(sock)
        self.addCleanup(result.close)
        result.begin()
        return result

    def prepare(self, name=WINDOWS, checksum=None):
        if checksum is None:
            checksum = f"{DIGEST}  {name}\n".encode()
        self.checksum = checksum
        self.installer = asset(name, CONTENT)
        self.sidecar = asset(name + ".sha256", checksum)
        self.release = dict(tag_name="v1.2.3", html_url=INFO.page_url, draft=False, prerelease=False,
                            assets=[self.installer, self.sidecar])
        self.latest.return_value = self.release
        self.getresponse.side_effect = [self.response(checksum), self.response(CONTENT)]

    def fetch(self, info=INFO, cancelled=lambda: False):
        return download.download_installer(
            info, progress=lambda count, size: self.events.append((count, size)), cancelled=cancelled,
        )

    def assert_clean(self):
        self.assertEqual(list(self.root.iterdir()), [])

    def test_check_requires_complete_assets_before_offering_install(self):
        result = download.updates.check_update("1.0.0")
        self.assertTrue(result.download_ready)
        for key in ("digest", "size", "browser_download_url"):
            self.prepare()
            del self.sidecar[key]
            self.assertFalse(download.updates.check_update("1.0.0").download_ready)
        self.prepare()
        self.release["assets"].pop()
        self.assertFalse(download.updates.check_update("1.0.0").download_ready)
        self.connect.assert_not_called()

    def test_change_to_either_file_under_the_same_tag_requires_a_new_check(self):
        for index in (0, 1):
            with self.subTest(asset=index):
                self.prepare()
                checked = download.updates.check_update("1.0.0")
                self.release["assets"][index]["digest"] = "sha256:" + "0" * 64
                with self.assertRaises(download.updates.UpdateChanged):
                    self.fetch(checked)
                self.connect.assert_not_called()
                self.assert_clean()

    def test_removed_installer_invalidates_previous_update_offer(self):
        checked = download.updates.check_update("1.0.0")
        self.release["assets"].remove(self.installer)
        with self.assertRaises(download.updates.UpdateChanged):
            self.fetch(checked)
        self.connect.assert_not_called()
        self.assert_clean()

    def test_exact_native_assets_redirects_and_anonymous_requests(self):
        for platform, machine, glibc, name in [
            ("win32", "AMD64", "", WINDOWS),
            ("win32", "ARM64", "", "CareerTask-Setup-1.2.3-arm64.exe"),
            ("darwin", "arm64", "", "CareerTask-1.2.3-macos-arm64.dmg"),
            ("darwin", "x86_64", "", "CareerTask-1.2.3-macos-x86_64.dmg"),
            ("linux", "x86_64", "2.35", "CareerTask-1.2.3-linux-amd64.deb"),
            ("linux", "aarch64", "2.36", "CareerTask-1.2.3-linux-jammy-arm64.deb"),
            ("linux", "aarch64", "2.39", "CareerTask-1.2.3-linux-arm64.deb"),
        ]:
            with (
                self.subTest(name=name), patch("sys.platform", platform),
                patch.object(download.updates, "libc_ver", return_value=("glibc", glibc)),
                patch.dict(os.environ, GITHUB_TOKEN="private", DEEPSEEK_API_KEY="private"),
            ):
                self.machine.return_value = machine
                self.connect.reset_mock()
                self.events.clear()
                self.prepare(name, f"{DIGEST}  {name}\r\n".encode())
                redirect = self.response(status=302, Location="https://release-assets.githubusercontent.com/file?key=abc")
                content = self.response(CONTENT, **{"Content-Length": str(len(CONTENT))})
                self.getresponse.side_effect = [self.response(self.checksum), redirect, content]
                path = self.fetch().path
                self.assertEqual(path.parent.parent, self.root)
                self.assertEqual(path.name, name)
                self.assertEqual(list(path.parent.iterdir()), [path])
                self.assertEqual(path.read_bytes(), CONTENT)
                if os.name == "posix":
                    self.assertEqual(path.parent.stat().st_mode & 0o077, 0)
                    self.assertEqual(path.stat().st_mode & 0o077, 0)
                self.assertTrue(redirect.closed and content.closed)
                self.assertEqual([c.args[0] for c in self.connect.call_args_list],
                                 ["github.com", "github.com", "release-assets.githubusercontent.com"])
                calls = self.connect.return_value.request.call_args_list
                self.assertTrue(calls[0].args[1].endswith("/" + name + ".sha256"))
                self.assertTrue(calls[1].args[1].endswith("/" + name))
                self.assertEqual(calls[2].args, ("GET", "/file?key=abc"))
                for call in calls:
                    self.assertEqual(call.kwargs["headers"], {"User-Agent": "CareerTask"})
                self.assertEqual(self.events[0], (0, len(CONTENT)))
                self.assertEqual(self.events[-1], (len(CONTENT), len(CONTENT)))
                self.assertGreater(len(self.events), 2)
                self.assertEqual(self.events, sorted(set(self.events)))

    def test_release_must_still_match_the_selected_stable_version(self):
        for info in (UpdateInfo("01.2.3", INFO.page_url), UpdateInfo("1.2.3", "https://other.invalid")):
            with self.assertRaises(UpdateError):
                self.fetch(info)
        self.latest.assert_not_called()
        for changes in ({"tag_name": "v1.2.4"}, {"html_url": INFO.page_url + "?changed"},
                        {"draft": True}, {"prerelease": True}, {"draft": 0}, {"assets": None},
                        {"assets": []}, {"assets": [self.installer]}, {"assets": [self.sidecar]}):
            self.latest.return_value = {**self.release, **changes}
            with self.subTest(changes=changes), self.assertRaises(UpdateError):
                self.fetch()
        self.machine.return_value = "ARM64"
        self.latest.return_value = self.release
        with self.assertRaises(UpdateError):
            self.fetch()
        self.connect.assert_not_called()
        self.assert_clean()

    def test_invalid_or_duplicate_record_for_either_asset_prevents_every_download(self):
        for index in (0, 1):
            for changes in (None, {"state": "starter"}, {"name": "other"}, {"size": True},
                            {"size": 0}, {"size": 500 * 1024 * 1024 + 1 if not index else 1025},
                            {"digest": None}, {"digest": DIGEST}, {"digest": "sha256:" + "g" * 64},
                            {"browser_download_url": INFO.page_url}):
                self.prepare()
                items = self.release["assets"]
                if changes is None:
                    items.append(dict(items[index]))
                else:
                    items[index].update(changes)
                with self.subTest(index=index, changes=changes), self.assertRaises(UpdateError):
                    self.fetch()
        self.connect.assert_not_called()
        self.assert_clean()

    def test_redirects_cannot_switch_repository_scheme_port_or_asset_host(self):
        for location in (
            "", "http://release-assets.githubusercontent.com/file", "file:///local",
            "https://github.com/other/project/releases/download/v1.2.3/pkg",
            "https://release-assets.githubusercontent.com.other.invalid/file",
            "https://private@objects.githubusercontent.com/file", "https://objects.githubusercontent.com:443/file",
            "https://objects.githubusercontent.com/a#private", "https://objects.githubusercontent.com/a\nb",
            "https://objects.githubusercontent.com/a\r\nLocation: https://objects.githubusercontent.com/b",
        ):
            self.connect.reset_mock()
            self.getresponse.side_effect = [self.response(status=302, Location=location)]
            with self.subTest(location=location), self.assertRaises(UpdateError) as caught:
                self.fetch()
            self.assertNotIn("private", str(caught.exception))
            self.assertEqual(self.connect.call_count, 1)
        self.getresponse.side_effect = [
            self.response(status=307, Location="https://objects.githubusercontent.com/file") for _ in range(10)
        ]
        self.connect.reset_mock()
        with self.assertRaises(UpdateError):
            self.fetch()
        self.assertEqual(self.connect.call_count, download._MAX_REDIRECTS + 1)
        self.assert_clean()

    def test_chunked_response_without_a_length_is_still_counted_and_verified(self):
        body = f"{len(CONTENT):x}\r\n".encode() + CONTENT + b"\r\n0\r\n\r\n"
        stream = self.response(body, **{"Transfer-Encoding": "chunked"})
        self.getresponse.side_effect = [self.response(self.checksum), stream]
        self.assertEqual(self.fetch().path.read_bytes(), CONTENT)
        self.assertEqual(self.events[-1], (len(CONTENT), len(CONTENT)))

    def test_checksum_file_must_match_its_digest_filename_and_installer_hash(self):
        for checksum in (f"{DIGEST}  other.exe\n", f"{DIGEST}  {WINDOWS}\nextra\n",
                         f"{'0' * 64}  {WINDOWS}\n", f"{DIGEST}  {WINDOWS}\n"):
            self.prepare(checksum=checksum.encode())
            if checksum.encode() == f"{DIGEST}  {WINDOWS}\n".encode():
                self.sidecar["digest"] = "sha256:" + "0" * 64
            self.connect.reset_mock()
            with self.assertRaises(UpdateError):
                self.fetch()
            self.assertEqual(self.connect.call_count, 1)
        self.assert_clean()

    def test_truncation_overrun_wrong_digest_or_network_failure_never_leaves_a_file(self):
        for failure in (
            self.response(CONTENT[:-1]), self.response(CONTENT + b"!"), self.response(b"x" * len(CONTENT)),
            self.response(CONTENT, **{"Content-Length": "1"}), self.response(b"private", 500),
            HTTPException("private"), TimeoutError("private"),
        ):
            self.events.clear()
            self.getresponse.side_effect = [self.response(self.checksum), failure]
            with self.subTest(failure=failure), self.assertRaises(UpdateError) as caught:
                self.fetch()
            self.assertNotIn("private", str(caught.exception))
            self.assertNotIn((len(CONTENT), len(CONTENT)), self.events)
            self.assert_clean()

    def test_cancel_before_request_during_stream_and_after_last_progress(self):
        with self.assertRaises(download.UpdateCancelled):
            self.fetch(cancelled=lambda: True)
        self.latest.assert_not_called()
        for count in (0, 1, len(CONTENT)):
            self.events.clear()
            self.prepare()
            with self.subTest(count=count), self.assertRaises(download.UpdateCancelled):
                self.fetch(cancelled=lambda: bool(self.events and self.events[-1][0] >= count))
            self.assert_clean()

    def test_failed_publication_cleans_only_current_download(self):
        prior = self.fetch().path
        self.prepare()
        with patch.object(Path, "rename", side_effect=OSError("private")), self.assertRaises(UpdateError):
            self.fetch()
        self.assertEqual(list(self.root.iterdir()), [prior.parent])
        self.assertEqual(prior.read_bytes(), CONTENT)

    def test_digest_handoff_only_after_verified_publication(self):
        self.getresponse.side_effect = [self.response(self.checksum), self.response(b"x" * len(CONTENT))]
        with self.assertRaises(UpdateError):
            self.fetch()
        self.assert_clean()
        self.prepare()
        with patch.object(Path, "rename", side_effect=OSError("private")), self.assertRaises(UpdateError):
            self.fetch()
        self.assert_clean()
        self.prepare()
        result = self.fetch()
        self.assertEqual(result.path.read_bytes(), CONTENT)
        self.assertEqual(result.digest, DIGEST)
        self.assertTrue(result.matches())
        result.discard()
        self.assert_clean()
