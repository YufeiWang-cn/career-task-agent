"""更新检查只使用模拟的 GitHub 响应，禁止真实网络请求。"""

import io
import json
import os
import unittest
from http.client import HTTPException
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.updates import UpdateError, UpdateInfo, check_update


RELEASES = "https://github.com/YufeiWang-cn/career-task-agent/releases"


def release(version="1.10.0"):
    names = (
        f"CareerTask-Setup-{version}.exe",
        f"CareerTask-{version}.dmg",
        f"CareerTask-{version}.AppImage",
    )
    return {
        "draft": False,
        "prerelease": False,
        "tag_name": "v" + version,
        "html_url": f"{RELEASES}/tag/v{version}",
        "assets": [
            {
                "name": name,
                "size": 32768,
                "state": "uploaded",
                "browser_download_url": f"{RELEASES}/download/v{version}/{name}",
            }
            for name in names
        ],
    }


class Response(io.BytesIO):
    def __init__(self, data, status):
        super().__init__(data)
        self.status = status
        self.reads = []

    def read(self, size=-1):
        self.reads.append(size)
        return super().read(size)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        mocked = patch("deepseek_agent.updates.HTTPSConnection")
        self.connect = mocked.start()
        self.addCleanup(mocked.stop)
        self.connection = self.connect.return_value

    def serve(self, data, status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode("utf-8")
        response = Response(data, status)
        self.connection.getresponse.return_value = response
        return response

    def test_only_one_anonymous_request_to_official_api_and_only_release_page_returned(self):
        response = self.serve(release())
        with (
            patch("sys.platform", "win32"),
            patch.dict(os.environ, GITHUB_TOKEN="private", DEEPSEEK_API_KEY="private"),
        ):
            result = check_update("1.9.9")
        self.assertEqual(result, UpdateInfo("1.10.0", f"{RELEASES}/tag/v1.10.0"))
        self.connect.assert_called_once_with("api.github.com", timeout=5)
        self.connection.request.assert_called_once_with(
            "GET",
            "/repos/YufeiWang-cn/career-task-agent/releases/latest",
            headers={
                "User-Agent": "CareerTask",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2026-03-10",
            },
        )
        self.assertTrue(response.closed)
        self.connection.close.assert_called_once()

    def test_numeric_version_order_never_downgrades(self):
        for current in ("1.10.0", "v1.10.1", "1.11.0", "2.0.0"):
            with self.subTest(current=current):
                self.serve(release())
                self.assertIsNone(check_update(current, platform="win32"))
        for version in ("0.1.10", "0.10.0", "1.0.0"):
            with self.subTest(version=version):
                self.serve(release(version))
                self.assertEqual(check_update("0.1.9", platform="win32").version, version)

    def test_only_the_exact_platform_asset_qualifies(self):
        for index, platform in enumerate(("win32", "darwin", "linux")):
            with self.subTest(platform=platform):
                data = release()
                data["assets"] = [data["assets"][index]]
                self.serve(data)
                self.assertEqual(check_update("0.1.0", platform=platform).version, "1.10.0")
        for platform in ("darwin", "linux"):
            data = release()
            data["assets"] = data["assets"][:1]
            self.serve(data)
            with self.assertRaisesRegex(UpdateError, "当前系统的安装包"):
                check_update("0.1.0", platform=platform)

    @patch("deepseek_agent.updates.libc_ver", return_value=("glibc", "2.39"))
    def test_architecture_specific_installer_requires_matching_name_and_download_url(self, _libc):
        for system, machine, suffix in (
            ("darwin", "x86_64", "macos-x86_64.dmg"),
            ("darwin", "arm64", "macos-arm64.dmg"),
            ("linux", "AMD64", "linux-amd64.deb"),
            ("linux", "aarch64", "linux-arm64.deb"),
        ):
            with self.subTest(machine=machine), patch("deepseek_agent.updates.machine", return_value=machine):
                name = f"CareerTask-1.10.0-{suffix}"
                data = release()
                asset = dict(data["assets"][0], name=name,
                             browser_download_url=f"{RELEASES}/download/v1.10.0/{name}")
                self.serve(dict(data, assets=[asset]))
                self.assertEqual(check_update("0.2.2", platform=system).version, "1.10.0")
                self.serve(dict(data, assets=[dict(asset, browser_download_url="https://invalid")]+data["assets"]))
                with self.assertRaisesRegex(UpdateError, "无法核实"):
                    check_update("0.2.2", platform=system)
                other = "arm64" if machine in ("x86_64", "AMD64") else "x86_64"
                with patch("deepseek_agent.updates.machine", return_value=other):
                    self.serve(dict(data, assets=[asset]))
                    with self.assertRaisesRegex(UpdateError, "当前系统的安装包"):
                        check_update("0.2.2", platform=system)

    def test_unknown_linux_architecture_does_not_query_releases(self):
        with patch("deepseek_agent.updates.machine", return_value="unknown"):
            with self.assertRaisesRegex(UpdateError, "架构"):
                check_update("0.2.2", platform="linux")
        self.connect.assert_not_called()

    def test_unsupported_system_or_bad_current_version_fails_before_network(self):
        for platform, version in (("other", "0.1.0"), ("", "0.1.0"), ("win32", "1.0.dev")):
            with self.subTest(platform=platform), self.assertRaises(UpdateError):
                check_update(version, platform=platform)
        self.connect.assert_not_called()

    def test_drafts_previews_and_invalid_tags_are_rejected(self):
        for fields in (
            {"draft": True}, {"prerelease": True}, {"draft": 0}, {"prerelease": None},
            {"tag_name": None}, {"tag_name": "1.10.0"}, {"tag_name": "v01.10.0"},
            {"tag_name": "v1.10.0-beta.1"}, {"tag_name": "v1.10.0+build"},
            {"tag_name": "v1.10.0\n"}, {"tag_name": "v１.10.0"}, {"tag_name": "v1.10"},
        ):
            self.serve({**release(), **fields})
            with self.subTest(fields=fields), self.assertRaises(UpdateError):
                check_update("0.1.0", platform="win32")

    def test_untrusted_or_mismatched_page_and_asset_urls_are_rejected(self):
        for location in ("page", "installer"):
            for link in (
                "https://github.com.example.org/YufeiWang-cn/career-task-agent/releases/tag/v1.10.0",
                "https://github.com/other/agent/releases/tag/v1.10.0",
                f"{RELEASES}/tag/v1.10.0?redirect=private",
                f"{RELEASES}/download/v1.10.0/CareerTask-Setup-1.10.0.exe#private",
                "http://github.com/YufeiWang-cn/career-task-agent/releases/tag/v1.10.0",
                "file:///tmp/installer",
            ):
                data = release()
                if location == "page":
                    data["html_url"] = link
                else:
                    data["assets"][0]["browser_download_url"] = link
                self.serve(data)
                with self.subTest(location=location, link=link), self.assertRaises(UpdateError):
                    check_update("1.0.0", platform="win32")

    def test_absent_incomplete_or_duplicate_installers_are_rejected(self):
        asset = release()["assets"][0]
        for assets in (
            None, [], [None], [asset, asset], [dict(asset, name="CareerTask-Setup-1.9.0.exe")],
            [dict(asset, state="starter")], [dict(asset, size=0)], [dict(asset, size=True)],
        ):
            self.serve(dict(release(), assets=assets))
            with self.subTest(assets=assets), self.assertRaises(UpdateError):
                check_update("1.0.0", platform="win32")

    def test_no_redirect_or_credential_retry_and_server_text_never_exposed(self):
        from deepseek_agent.updates import UpdateRateLimited

        for status in (301, 302, 307, 308, 401, 403, 404, 429, 500):
            self.connection.reset_mock()
            response = self.serve(b"private", status=status)
            with self.subTest(status=status), self.assertRaises(UpdateError) as caught:
                check_update("1.0.0", platform="win32")
            self.assertNotIn("private", str(caught.exception))
            self.assertEqual(isinstance(caught.exception, UpdateRateLimited), status in (403, 429))
            self.assertEqual(response.reads, [])
            self.connection.request.assert_called_once()
            self.connection.close.assert_called_once()

    def test_bounded_read_and_malformed_payloads_fail_safely(self):
        for data in (b"[]", b"private", b"\xff", b"[" * 3000, b" " * (512 * 1024 + 1)):
            response = self.serve(data)
            with self.assertRaises(UpdateError) as caught:
                check_update("1.0.0", platform="win32")
            self.assertEqual(response.reads, [512 * 1024 + 1])
            self.assertNotIn("private", str(caught.exception))
        self.assertIn("过大", str(caught.exception))

    def test_network_errors_do_not_expose_underlying_details(self):
        for error in (TimeoutError("private"), HTTPException("private"), OSError("private")):
            self.connection.getresponse.side_effect = error
            with self.assertRaises(UpdateError) as caught:
                check_update("1.0.0", platform="win32")
            self.assertNotIn("private", str(caught.exception))
            self.assertTrue(caught.exception.__suppress_context__)
