"""Use isolated settings and simulated OS removal, never a real bundle or package."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.desktop import removal
from deepseek_agent.desktop.removal import Removal


class DesktopRemovalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.directory = self.root / "career-task-agent"
        self.directory.mkdir()
        self.target = self.root / "CareerTask"
        self.settings = self.directory / "settings.json"
        self.language = self.directory / "language.txt"
        self.settings.write_bytes(b"{}")
        self.language.write_bytes(b"en")

    def attempt(self, platform, *, removed=True, success=True, error=False, **options):
        self.target.touch()

        def simulate(target, version):
            self.assertEqual((target, version), (self.target, "0.3.0"))
            clear.assert_not_called()
            if removed:
                target.unlink()
            return success

        with (
            patch.object(sys, "platform", platform),
            patch.object(removal, "installed_target", return_value=self.target),
            patch.object(removal, "_remove_mac", side_effect=simulate) as mac,
            patch.object(removal, "_remove_deb", side_effect=simulate) as deb,
            patch.object(removal, "_clear_preferences", side_effect=OSError if error else None) as clear,
        ):
            result = removal.uninstall(self.directory, "0.3.0", **options)
            self.assertEqual((mac.call_count, deb.call_count), (1, 0) if platform == "darwin" else (0, 1))
            if removed and success and options.get("clear"):
                clear.assert_called_once_with(self.directory)
            else:
                clear.assert_not_called()
            return result

    def test_cancel_failure_or_remaining_program_blocks_cleanup(self):
        for platform in ("darwin", "linux"):
            for removed, success in ((False, False), (True, False), (False, True)):
                with self.subTest(platform=platform, removed=removed, success=success):
                    result = self.attempt(platform, removed=removed, success=success, clear=True)
                    self.assertIs(result, Removal.FAILED)
                    self.assertEqual(self.settings.read_bytes(), b"{}")
                    self.assertEqual(self.language.read_bytes(), b"en")

    def test_cleanup_requires_explicit_opt_in_and_verified_removal(self):
        for platform in ("darwin", "linux"):
            with self.subTest(platform=platform):
                self.assertIs(self.attempt(platform), Removal.KEPT)
                self.assertIs(self.attempt(platform, clear=True), Removal.CLEARED)
                self.assertIs(self.attempt(platform, clear=True, error=True), Removal.INCOMPLETE)

    def test_settings_replaced_during_authorization_are_kept(self):
        def replace(target, version):
            target.unlink()
            self.directory.rename(self.root / "original")
            self.directory.mkdir()
            self.settings.write_bytes(b"new")
            return True

        self.target.touch()
        with (
            patch.object(sys, "platform", "linux"),
            patch.object(removal, "installed_target", return_value=self.target),
            patch.object(removal, "_remove_deb", side_effect=replace),
            patch.object(removal, "_clear_preferences") as clear,
        ):
            result = removal.uninstall(self.directory, "0.3.0", clear=True)
            self.assertIs(result, Removal.INCOMPLETE)
            clear.assert_not_called()
        self.assertEqual(self.settings.read_bytes(), b"new")
        self.assertEqual((self.root / "original/settings.json").read_bytes(), b"{}")

    def test_only_frozen_standard_installs_get_an_entry_point(self):
        for system, path, expected in (
            ("darwin", "/Applications/CareerTask.app/Contents/MacOS/CareerTask", "/Applications/CareerTask.app"),
            ("darwin", "/Volumes/DMG/CareerTask.app/Contents/MacOS/CareerTask", None),
            ("linux", "/opt/career-task-agent/CareerTask", "/opt/career-task-agent/CareerTask"),
            ("linux", "/tmp/opt/career-task-agent/CareerTask", None),
            ("win32", "CareerTask.exe", None),
        ):
            with (
                self.subTest(system=system, path=path),
                patch.object(sys, "platform", system),
                patch.object(sys, "executable", path),
                patch.object(sys, "frozen", True, create=True),
            ):
                self.assertEqual(removal.installed_target(), Path(expected) if expected else None)
                sys.frozen = False
                self.assertIsNone(removal.installed_target())

    def test_deb_requires_installed_version_success_and_final_status(self):
        installed = b"install ok installed\t0.3.0"
        absent = b"dpkg-query: no packages found matching career-task-agent\n"
        for before, code, after, error, expected in (
            (b"install ok installed\t0.4.0", 0, b"", absent, False),
            (installed, 126, b"", absent, False),
            (installed, 1, b"", absent, False),
            (installed, 0, installed, b"", False),
            (installed, 0, b"deinstall ok half-installed\t0.3.0", b"", False),
            (installed, 0, b"deinstall ok config-files\t0.3.0", b"", True),
            (installed, 0, b"", absent, True),
        ):
            with self.subTest(code=code, after=after), patch.object(subprocess, "run") as run:
                run.side_effect = [
                    subprocess.CompletedProcess([], 0, before, b""),
                    subprocess.CompletedProcess([], code),
                    subprocess.CompletedProcess([], int(bool(error)), after, error),
                ]
                self.assertEqual(removal._remove_deb(removal._LAUNCHER, "0.3.0"), expected)
                if before != installed:
                    self.assertEqual(run.call_count, 1)
                    continue
                command = run.call_args_list[1]
                self.assertEqual(command.args[0], [
                    "/usr/bin/pkexec", "--disable-internal-agent", "/usr/bin/dpkg",
                    "--remove", "career-task-agent",
                ])
                self.assertIn("/usr/sbin", command.kwargs["env"]["PATH"].split(":"))
                self.assertEqual(run.call_count, 2 if code else 3)

    @unittest.skipUnless(os.name == "posix", "Requires directory file descriptors")
    def test_only_preferences_removed_and_missing_files_are_harmless(self):
        keep = ("usage.sqlite3", "workspaces/id/session", "settings.json.bak", "logs/agent.log")
        for name in keep:
            path = self.directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")
        removal._clear_preferences(self.directory)
        self.assertFalse(self.settings.exists())
        self.assertFalse(self.language.exists())
        removal._clear_preferences(self.directory)
        for name in keep:
            self.assertEqual((self.directory / name).read_bytes(), b"keep")

    @unittest.skipUnless(os.name == "posix", "Requires directory file descriptors")
    def test_preference_symlink_and_same_named_directory_are_not_removed(self):
        other = self.root / "private"
        other.write_bytes(b"keep")
        self.settings.unlink()
        self.settings.symlink_to(other)
        self.language.unlink()
        self.language.mkdir()
        with self.assertRaises(OSError):
            removal._clear_preferences(self.directory)
        self.assertTrue(self.settings.is_symlink())
        self.assertEqual(other.read_bytes(), b"keep")
        self.assertTrue(self.language.is_dir())

    @unittest.skipUnless(os.name == "posix", "Requires directory file descriptors")
    def test_profile_symlink_does_not_redirect_cleanup(self):
        alias = self.root / "alias" / "career-task-agent"
        alias.parent.mkdir()
        alias.symlink_to(self.directory, target_is_directory=True)
        with self.assertRaises(OSError):
            removal._clear_preferences(alias)
        self.assertEqual(self.settings.read_bytes(), b"{}")
        self.assertEqual(self.language.read_bytes(), b"en")
