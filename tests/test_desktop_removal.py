"""Use isolated settings and simulated OS removal, never a real bundle or package."""

import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.desktop import removal
from deepseek_agent.desktop.removal import Removal


class MacBundleRemovalTests(unittest.TestCase):
    """Use a fake home and only replace the system trash operation."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.bundle = home / "Applications/CareerTask.app"
        self.trash = home / "simulated-trash"
        launcher = self.bundle / "Contents/MacOS/CareerTask"
        launcher.parent.mkdir(parents=True)
        launcher.write_bytes(b"fixture")
        self.plist = self.bundle / "Contents/Info.plist"
        self.info = dict(CFBundleIdentifier="io.github.yufeiwang-cn.CareerTask",
                         CFBundleExecutable="CareerTask", CFBundleShortVersionString="0.3.0")
        self.plist.write_bytes(plistlib.dumps(self.info, fmt=plistlib.FMT_BINARY))
        self.data = home / "Library/Application Support/CareerTask"
        self.data.mkdir(parents=True)
        self.preferences = {"settings.json": b'{"mode":"career"}', "language.txt": b"en"}
        self.history = {"usage.sqlite3": b"usage", "workspaces/id/session": b"original"}
        for name, content in {**self.preferences, **self.history}.items():
            path = self.data / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.file = Mock()
        for override in (
            patch.object(Path, "home", return_value=home),
            patch.object(sys, "platform", "darwin"),
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "executable", str(launcher)),
            patch.dict(sys.modules, {"PySide6.QtCore": SimpleNamespace(QFile=self.file)}),
        ):
            override.start()
            self.addCleanup(override.stop)
        self.assertEqual(removal.installed_target(), self.bundle)

    def assert_data(self, *, cleared=False):
        expected = self.history if cleared else {**self.preferences, **self.history}
        self.assertEqual({p.relative_to(self.data).as_posix(): p.read_bytes()
                          for p in self.data.rglob("*") if p.is_file()}, expected)

    def test_bad_metadata_never_reaches_trash(self):
        invalid = [b'<?xml version="1.0"?><plist><dict>', b"not a plist", plistlib.dumps([])]
        invalid.extend(plistlib.dumps({**self.info, key: "unexpected"}) for key in self.info)
        for contents in invalid:
            with self.subTest(contents=contents[:48]):
                self.plist.write_bytes(contents)
                self.assertIs(removal.uninstall(self.data, "0.3.0", clear=True), Removal.FAILED)
                self.file.assert_not_called()
                self.assert_data()

    def test_cancel_permission_denied_or_bundle_still_present_preserve_settings(self):
        self.file.return_value.moveToTrash.side_effect = [False, PermissionError(), True]
        for case in ("cancelled", "denied", "still installed"):
            with self.subTest(case=case):
                self.assertIs(removal.uninstall(self.data, "0.3.0", clear=True), Removal.FAILED)
                self.assertTrue(self.bundle.is_dir())
                self.assert_data()
        self.assertEqual(self.file.return_value.moveToTrash.call_count, 3)

    def simulate_move(self, *, success, clear):
        def move():
            self.assert_data()
            self.bundle.rename(self.trash)
            self.assert_data()
            return success

        self.file.return_value.moveToTrash.side_effect = move
        result = removal.uninstall(self.data, "0.3.0", clear=clear)
        self.file.assert_called_once_with(str(self.bundle))
        self.assertTrue(self.trash.is_dir())
        return result

    def test_missing_bundle_alone_does_not_authorize_cleanup(self):
        self.assertIs(self.simulate_move(success=False, clear=True), Removal.FAILED)
        self.assert_data()

    def test_unchecked_success_keeps_settings(self):
        self.assertIs(self.simulate_move(success=True, clear=False), Removal.KEPT)
        self.assert_data()

    @unittest.skipUnless(os.name == "posix", "Requires directory file descriptors")
    def test_checked_success_clears_only_settings_after_confirmed_move(self):
        self.assertIs(self.simulate_move(success=True, clear=True), Removal.CLEARED)
        self.assert_data(cleared=True)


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

    def test_cancel_denial_and_inconclusive_deb_results_never_clear_preferences(self):
        installed = subprocess.CompletedProcess([], 0, b"install ok installed\t0.3.0", b"")
        for case, reply in (
            ("cancel", 126), ("denied", 127), ("dpkg error", 2),
            ("authorization unavailable", FileNotFoundError()),
            ("query timeout", subprocess.TimeoutExpired("dpkg-query", 10)),
            ("unknown state", subprocess.CompletedProcess([], 1, b"", b"database unavailable")),
            ("still installed", installed),
        ):
            self.target.touch()
            responses = [installed]
            if isinstance(reply, int):
                responses.append(subprocess.CompletedProcess([], reply))
            elif isinstance(reply, FileNotFoundError):
                responses.append(reply)
            else:
                responses.extend([subprocess.CompletedProcess([], 0), reply])

            def invoke(args, **kwargs):
                if args[0] == "/usr/bin/pkexec":
                    # The launcher disappearing is insufficient proof of package removal.
                    self.target.unlink()
                result = responses.pop(0)
                if isinstance(result, Exception):
                    raise result
                return result

            with (
                self.subTest(case=case),
                patch.object(sys, "platform", "linux"),
                patch.object(sys, "executable", str(self.target)),
                patch.object(sys, "frozen", True, create=True),
                patch.object(removal, "_LAUNCHER", self.target),
                patch.object(subprocess, "run", side_effect=invoke),
            ):
                self.assertIs(removal.uninstall(self.directory, "0.3.0", clear=True), Removal.FAILED)
                self.assertEqual(responses, [])
                self.assertEqual(self.settings.read_bytes(), b"{}")
                self.assertEqual(self.language.read_bytes(), b"en")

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
