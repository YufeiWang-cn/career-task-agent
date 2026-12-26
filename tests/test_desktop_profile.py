"""安装版只读写虚构用户的临时目录。"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.desktop_profile import (
    DesktopProfile, ProfileError, data_directory, read_profile, save_profile,
)
from deepseek_agent.desktop_secrets import SecretError
from deepseek_agent.developer_config import DeveloperConfig


class DesktopProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.directory = self.home / "个人资料"
        self.workspace = self.home / "简历 & 项目"
        self.workspace.mkdir()
        self.profile = DesktopProfile(self.workspace, "career", "sk-fake-key")
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def test_platform_folders_are_independent_of_current_directory(self):
        with patch.dict(os.environ, LOCALAPPDATA=str(self.home), XDG_DATA_HOME="relative"):
            with patch.object(sys, "platform", "win32"):
                self.assertEqual(data_directory(), self.home / "CareerTask")
            with patch.object(sys, "platform", "darwin"):
                self.assertEqual(data_directory(), self.home / "Library/Application Support/CareerTask")
            with patch.object(sys, "platform", "linux"):
                self.assertEqual(data_directory(), self.home / ".local/share/career-task-agent")

    def test_first_launch_has_a_private_workspace_and_no_key_or_program_files(self):
        default = read_profile(self.directory)
        self.assertEqual(default.mode, "career")
        self.assertEqual(default.key, "")
        self.assertTrue(default.workspace.is_dir())
        self.assertFalse(self.directory.exists())
        self.assertFalse(default.workspace.is_relative_to(self.directory))
        self.assertNotIn(self.profile.key, repr(self.profile))

    def test_folder_boundaries_and_placeholder_keys(self):
        self.directory.mkdir()
        locations = (self.home, self.directory, self.home / "missing", Path("relative"))
        for path in locations:
            with self.subTest(path=path), self.assertRaises(ProfileError):
                DesktopProfile(path, key="sk-fake").settings(self.directory)
        for key in ("", "replace_with_your_api_key", "key\r\nother", "secret token"):
            with self.assertRaises(ProfileError) as caught:
                DesktopProfile(self.workspace, key=key).settings(self.directory)
            self.assertNotIn("secret", str(caught.exception))
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(self.workspace / "CareerTask.exe")
        ), self.assertRaises(ProfileError):
            self.profile.settings(self.directory)

    def test_other_platforms_do_not_persist_the_api_key(self):
        with patch.object(sys, "platform", "linux"):
            save_profile(self.directory, self.profile)
            profile = read_profile(self.directory)
            self.assertEqual(profile.workspace, self.workspace)
            self.assertEqual(profile.key, "")
            content = (self.directory / "settings.json").read_text(encoding="utf-8")
            self.assertNotIn("sk-fake-key", content)
            self.assertNotIn("protected_key", content)

    def test_windows_uses_protected_value_and_failed_writes_preserve_settings(self):
        with (
            patch.object(sys, "platform", "win32"),
            patch("deepseek_agent.desktop_profile.protect_key", return_value="protected") as save,
            patch("deepseek_agent.desktop_profile.unprotect_key", return_value=self.profile.key) as get,
        ):
            save_profile(self.directory, self.profile)
            save.assert_called_once_with(self.profile.key)
            self.assertEqual(read_profile(self.directory), self.profile)
            get.assert_called_once_with("protected")
            settings = self.directory / "settings.json"
            original = settings.read_bytes()
            self.assertNotIn(self.profile.key.encode(), original)
            with patch.object(Path, "replace", side_effect=OSError), self.assertRaises(OSError):
                save_profile(self.directory, self.profile)
            self.assertEqual(list(self.directory.iterdir()), [settings])
            save.side_effect = SecretError("不可用")
            with self.assertRaises(SecretError):
                save_profile(self.directory, self.profile)
            self.assertEqual(settings.read_bytes(), original)
            self.assertEqual(read_profile(self.directory, load_key=False).key, "")

    def test_corrupt_profile_fails_without_overwriting(self):
        self.directory.mkdir()
        for value in ("not json", "[]", json.dumps({"schema": 9})):
            file = self.directory / "settings.json"
            file.write_text(value, encoding="utf-8")
            with self.assertRaises(ProfileError):
                read_profile(self.directory)
            self.assertEqual(file.read_text(encoding="utf-8"), value)

    def test_desktop_configuration_restores_advanced_options_and_forgets_them_on_disable(self):
        options = DeveloperConfig(True, "search", 4, 3, 512, "偏好使用中文")
        profile = DesktopProfile(self.workspace, "career", "demo", options)
        with patch.object(sys, "platform", "linux"):
            save_profile(self.directory, profile)
            self.assertEqual(read_profile(self.directory).developer, options)
            self.assertNotIn(options.instructions, repr(profile))
            self.assertNotIn(options.instructions, repr(profile.settings(self.directory)))
            save_profile(self.directory, self.profile)
            self.assertEqual(read_profile(self.directory).developer, DeveloperConfig())
            self.assertNotIn("developer", json.loads(
                (self.directory / "settings.json").read_text(encoding="utf-8")
            ))

    def test_malformed_developer_settings_cannot_raise_permissions_or_substitute_values(self):
        self.directory.mkdir()
        file = self.directory / "settings.json"
        for data in (False, None, {"enabled": "true"}, {"enabled": 1}, {"tool_mode": "bad"},
                     {"max_agent_steps": True}, {"max_agent_steps": 101}, {"instructions": 5},
                     {"max_model_calls_per_turn": 0}, {"max_output_tokens": 8193},
                     {"instructions": "字" * 2001}, {"skip_approval": True}):
            payload = dict(schema=1, mode="career", workspace=str(self.workspace), developer=data)
            file.write_text(json.dumps(payload), encoding="utf-8")
            with self.subTest(data=str(data)[:32]), self.assertRaises(ProfileError):
                read_profile(self.directory)

    def test_settings_scope_by_resolved_workspace(self):
        other = self.home / "另一个项目"
        other.mkdir()
        root = self.profile.settings(self.directory).storage_root
        for path, same in [(self.workspace, True), (other / ".." / self.workspace.name, True),
                           (other, False)]:
            actual = DesktopProfile(path, "general", "demo").settings(self.directory)
            self.assertEqual(actual.storage_root == root, same)
            self.assertEqual(actual.storage_root.parent, self.directory / "workspaces")
