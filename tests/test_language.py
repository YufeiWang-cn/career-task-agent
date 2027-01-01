"""Translations must not touch evidence, stored chats, protocol identifiers or preferences."""

import json
import tempfile
import unittest
from pathlib import Path
from string import Formatter
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.career.presentation import review_status
from deepseek_agent.career.rendering import render_resume_draft, render_review
from deepseek_agent.desktop_profile import DesktopProfile, ProfileError
from deepseek_agent.i18n import get_language, load_language, set_language, tr, using_language
from deepseek_agent.i18n import desktop, messages, runtime, tk, tools
from deepseek_agent.memory import Session
from deepseek_agent.tools import WriteTextFileTool
from deepseek_agent.updates import UpdateError, _installer_names, check_update


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, get_language(), persist=False)

    def test_preference_does_not_replace_private_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            settings = directory / "settings.json"
            settings.write_bytes(b"untouched")
            for language in ("en", "zh"):
                set_language(language, directory)
                self.assertEqual(load_language(directory), language)
                self.assertEqual(settings.read_bytes(), b"untouched")
            with self.assertRaises(ValueError):
                set_language("bad", directory)
            with patch("deepseek_agent.i18n.os.replace", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    set_language("en", directory)
            self.assertEqual(get_language(), "zh")
            self.assertEqual(load_language(directory), "zh")
            self.assertFalse(list(directory.glob(".language-*")))
            (directory / "language.txt").write_bytes(b"\xff")
            with patch("locale.getlocale", return_value=("en_GB", "utf8")):
                self.assertEqual(load_language(directory), "en")
            with patch("locale.getlocale", return_value=("zh_CN", "utf8")):
                self.assertEqual(load_language(directory), "zh")

    def test_catalogs_do_not_change_format_arguments(self):
        def fields(value):
            return sorted((name, spec, conv) for _, name, spec, conv in Formatter().parse(value)
                          if name is not None)

        with using_language("en"):
            seen = set()
            for catalog in (desktop, messages, runtime, tools, tk):
                self.assertFalse(seen.intersection(catalog.MESSAGES))
                seen.update(catalog.MESSAGES)
                for key, translation in catalog.MESSAGES.items():
                    with self.subTest(key=key):
                        self.assertTrue(translation.strip())
                        self.assertEqual(fields(key), fields(translation))
                        self.assertEqual(fields(key), fields(tr(key)))

    def test_english_reports_keep_quotes_and_user_values_exactly(self):
        original = "求职报告 {0}\n原文 · C++"
        fact = dict(id="f", revision=3, category="project", statement=original,
                    source_id="s", source_quote="已拒绝")
        review = dict(title="我的报告", status="accepted", stale=False, resume_id="s", job_id=None,
                      findings=[dict(text="My finding", evidence_fact_ids=["f"])],
                      general_advice=[], changes=[])
        with using_language("en"):
            self.assertEqual(review_status(review), "Accepted")
            self.assertIn("Projects and experience", render_resume_draft([fact]))
            self.assertIn(original, render_resume_draft([fact]))
            report = render_review(review, [fact])
            self.assertIn("Job source: Unspecified", report)
            self.assertIn("我的报告", report)
            self.assertIn(original, report)
            self.assertIn("Excerpt: 已拒绝", report)
        with using_language("zh"):
            self.assertIn("确认事实与来源", render_review(review, [fact]))

    def test_tools_and_chats_use_the_selected_language_at_creation(self):
        tool = WriteTextFileTool(Mock())
        with using_language("zh"):
            initial = tool.schema
            chat = Session.create([])
            self.assertEqual(chat.title, "新会话")
        with using_language("en"):
            self.assertEqual(Session.create([]).title, "New chat")
            self.assertEqual(chat.title, "新会话")
            self.assertEqual(tool.schema["function"]["name"], "write_text_file")
            self.assertNotRegex(json.dumps(tool.schema, ensure_ascii=False), r"[一-鿿]")
            with self.assertRaisesRegex(ProfileError, "API key"):
                DesktopProfile(Path(".")).settings(Path("."))
        with using_language("zh"):
            self.assertEqual(tool.schema, initial)
            self.assertIn("工作目录", tool.description)

    def test_native_installers_match_os_cpu_and_glibc(self):
        for system, arch, version, expected in (
            ("win32", "AMD64", "", "CareerTask-Setup-1.0.0.exe"),
            ("win32", "ARM64", "", "CareerTask-Setup-1.0.0-arm64.exe"),
            ("linux", "aarch64", "2.35", "CareerTask-1.0.0-linux-jammy-arm64.deb"),
            ("linux", "arm64", "2.36", "CareerTask-1.0.0-linux-jammy-arm64.deb"),
            ("linux", "arm64", "2.39", "CareerTask-1.0.0-linux-arm64.deb"),
            ("linux", "arm64", "2.41", "CareerTask-1.0.0-linux-arm64.deb"),
            ("linux", "x86_64", "2.35", "CareerTask-1.0.0-linux-amd64.deb"),
        ):
            with self.subTest(expected=expected), patch(
                "deepseek_agent.updates.machine", return_value=arch
            ), patch("deepseek_agent.updates.libc_ver", return_value=("glibc", version)):
                self.assertEqual(_installer_names(system)[0].format("1.0.0"), expected)
        with patch("deepseek_agent.updates.machine", return_value="arm64"), using_language("en"):
            with patch("deepseek_agent.updates._latest_release") as latest:
                latest.return_value = dict(
                    draft=False, prerelease=False, tag_name="v1.0.0",
                    html_url="https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v1.0.0",
                    assets=[{"name": "CareerTask-Setup-1.0.0.exe"}],
                )
                with self.assertRaisesRegex(UpdateError, "no installer"):
                    check_update("0.3.0", platform="win32")
