"""Exercise deployment checks without macOS tools or a signing identity."""

import errno
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

spec = importlib.util.spec_from_file_location("macos_build", Path(__file__).with_name("build.py"))
assert spec is not None and spec.loader is not None
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

spec = importlib.util.spec_from_file_location("macos_install", Path(__file__).with_name("test_install.py"))
assert spec is not None and spec.loader is not None
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)

MODERN = """CareerTask (architecture arm64):
Load command 0
      cmd LC_ID_DYLIB
  current version 15.0.0
Load command 1
      cmd LC_BUILD_VERSION
  cmdsize 32
 platform MACOS
    minos 13.0
      sdk 26.0
   ntools 1
     tool LD
  version 1015.0
"""


class InstallationTests(unittest.TestCase):
    def test_detach_waits_for_a_busy_volume_without_forcing_it(self):
        mount = Path("temporary mount")
        command = ["hdiutil", "detach", mount]
        busy = build.subprocess.CalledProcessError(errno.EBUSY, command)
        with (
            patch.object(build.subprocess, "run", side_effect=[busy, busy, None]) as run,
            patch.object(build.time, "sleep") as sleep,
        ):
            build.detach_image(mount)
        self.assertEqual(run.call_args_list, [call(command, check=True)] * 3)
        self.assertEqual(sleep.call_args_list, [call(1), call(2)])

    def test_detach_propagates_persistent_busy_and_other_errors_without_cleanup(self):
        for code, count in ((errno.EBUSY, 4), (errno.EACCES, 1)):
            error = build.subprocess.CalledProcessError(code, "hdiutil")
            with (
                self.subTest(code=code),
                tempfile.TemporaryDirectory() as test,
                patch.object(build.tempfile, "mkdtemp", return_value=test),
                patch.object(type(Path()), "is_mount", return_value=True),
                patch.object(build.subprocess, "run", side_effect=[None] + [error] * count) as run,
                patch.object(build.time, "sleep") as sleep,
            ):
                with self.assertRaises(build.subprocess.CalledProcessError) as raised:
                    with build.mounted_image(Path("test.dmg")):
                        pass
                self.assertEqual(raised.exception.returncode, code)
                self.assertEqual(run.call_count, count + 1)
                self.assertEqual(sleep.call_count, count - 1)
                self.assertTrue(Path(test).is_dir())

    def test_detaches_readonly_image_when_validation_fails(self):
        with (
            tempfile.TemporaryDirectory() as test,
            patch.object(build.subprocess, "run") as run,
            patch.object(type(Path()), "is_mount", return_value=True),
        ):
            dmg = Path(test) / "candidate.dmg"
            with self.assertRaisesRegex(RuntimeError, "probe"):
                with build.mounted_image(dmg) as mount:
                    raise RuntimeError("probe failed")
            attach, detach = run.call_args_list
            self.assertEqual(attach.args[0][:3], ["hdiutil", "attach", "-readonly"])
            self.assertEqual(attach.args[0][-2:], [mount, dmg])
            self.assertEqual(detach.args[0], ["hdiutil", "detach", mount])
            self.assertFalse(mount.exists())

    def test_never_uses_an_unverified_upgrade_baseline(self):
        with tempfile.TemporaryDirectory() as test, patch.object(install.subprocess, "run") as run:
            for arch in ("arm64", "x86_64"):
                dmg = Path(test) / f"CareerTask-{install.PREVIOUS}-macos-{arch}.dmg"
                dmg.write_bytes(b"damaged")
                with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
                    install.previous_image(Path(test), arch)
                self.assertEqual(run.call_args.args[0][-1], dmg)

    def test_rehearsal_adds_the_matching_release_without_replacing_the_older_upgrade(self):
        with tempfile.TemporaryDirectory() as test:
            home = Path(test).resolve()
            old = home / "original.dmg"
            baseline = home / "CareerTask-0.4.1-macos-arm64.dmg"
            with (
                patch.object(install, "previous_image", return_value=old),
                patch.dict(install.os.environ, CAREERTASK_BASELINE_041=""),
            ):
                self.assertEqual(install.upgrade_images(home, "arm64", "0.4.1"), [("0.3.0", old)])
                install.os.environ["CAREERTASK_BASELINE_041"] = str(baseline)
                with self.assertRaisesRegex(RuntimeError, "matching"):
                    install.upgrade_images(home, "arm64", "0.4.2")
                baseline.touch()
                for arch, version in (("x86_64", "0.4.2"), ("arm64", "0.4.1")):
                    with self.subTest(arch=arch, version=version), self.assertRaises(RuntimeError):
                        install.upgrade_images(home, arch, version)
                self.assertEqual(
                    install.upgrade_images(home, "arm64", "0.4.2"),
                    [("0.3.0", old), ("0.4.1", baseline)],
                )

    def test_requires_retained_data_and_only_selected_preferences_missing(self):
        with tempfile.TemporaryDirectory() as test:
            paths = [Path(test) / name for name in ("settings.json", "language.txt", "usage.sqlite3")]
            data = {path: path.name.encode() for path in paths}
            for path, content in data.items():
                path.write_bytes(content)
            install.verify_data(data)
            for path in paths[:2]:
                with self.assertRaisesRegex(RuntimeError, "still present"):
                    install.verify_data(data, cleared=True)
                path.unlink()
                with self.assertRaises(FileNotFoundError):
                    install.verify_data(data)
            install.verify_data(data, cleared=True)
            paths[2].write_bytes(b"rewritten")
            with self.assertRaisesRegex(RuntimeError, "Unintended change"):
                install.verify_data(data, cleared=True)


class DeploymentTests(unittest.TestCase):
    def test_pins_and_licenses_match_both_macos_wheels(self):
        packages = Path(__file__).resolve().parent
        requirements = (packages / "macos13.txt").read_text(encoding="utf-8")
        for package in ("PySide6-Essentials", "shiboken6"):
            pin = re.escape(f"{package}=={build.PYSIDE}")
            self.assertRegex(requirements, rf"(?m)^{pin} --hash=sha256:[a-f0-9]{{64}}$")
        path = packages.parent / "notices.py"
        spec = importlib.util.spec_from_file_location("packaging_notices", path)
        assert spec and spec.loader
        notices = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(notices)
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(sys, "platform", "darwin"),
            patch.object(notices.metadata, "version", return_value=build.PYSIDE),
        ):
            root = Path(temp)
            for name in ("QtCore", "QtGui", "QtWidgets"):
                lib = root / build.APP / "Contents/Frameworks" / f"{name}.framework/Versions/A"
                lib.mkdir(parents=True)
                (lib / name).touch()
            text = notices._qt_notices(root, True, macos13=True)
            self.assertIn("Contents/Frameworks", text)
            self.assertIn("PySide6-6.8.0.2-src/pyside-setup-everywhere-src-6.8.0.tar.xz", text)
            self.assertIn("/6.8/6.8.0/submodules/qtbase-everywhere-src-6.8.0.tar.xz", text)
            with self.assertRaisesRegex(ValueError, "6.10.3"):
                notices._qt_notices(root, True)
            with patch.object(sys, "platform", "win32"), self.assertRaisesRegex(ValueError, "macOS"):
                notices._qt_notices(root, True, macos13=True)
        attribution = notices.LICENSES / f"Qt-Third-Party-{notices.COMPAT_QT}.txt"
        text = attribution.read_text(encoding="utf-8")
        self.assertIn("QEventDispatcher on macOS", text)
        self.assertIn("Cocoa Platform Plugin", text)

    def test_reads_macos_deployment_target_instead_of_sdk_or_other_versions(self):
        self.assertEqual(build.deployment_target(MODERN), (13, 0, 0))
        self.assertEqual(build.deployment_target(MODERN.replace("MACOS", "1")), (13, 0, 0))
        legacy = "Load command 2\n cmd LC_VERSION_MIN_MACOSX\n version 10.13.4\n sdk 11.0"
        self.assertEqual(build.deployment_target(legacy), (10, 13, 4))

    def test_rejects_non_macos_or_incomplete_deployment_information(self):
        for commands in (
            MODERN.replace("MACOS", "IOS"), MODERN.replace("minos", "sdk"),
            "cmd LC_VERSION_MIN_IPHONEOS\n version 11.0", "no matching architecture",
        ):
            with self.subTest(commands=commands), self.assertRaises(ValueError):
                build.deployment_target(commands)

    def test_all_thin_and_fat_files_are_checked_for_the_requested_architecture(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Info.plist").write_bytes(b"bplist00")
            for idx, magic in enumerate(build.MACH_MAGICS):
                (root / str(idx)).write_bytes(magic)
            with patch.object(build.subprocess, "check_output", return_value=MODERN) as command:
                build.inspect_mach_files(root, "arm64")
            self.assertEqual(command.call_count, 8)
            for call in command.call_args_list:
                self.assertEqual(call.args[0][:4], ["otool", "-arch", "arm64", "-l"])

    def test_nested_extension_requiring_a_newer_macos_blocks_distribution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(RuntimeError, "no native binaries"):
                build.inspect_mach_files(root, "x86_64")
            extension = root / "Frameworks" / "package" / "_native.so"
            extension.parent.mkdir(parents=True)
            extension.write_bytes(bytes.fromhex("cffaedfe"))
            for commands, error in (
                (MODERN.replace("minos 13.0", "minos 13.0.1"), "requires macOS 13.0.1"),
                ("", "Cannot verify x86_64 slice"),
            ):
                with patch.object(build.subprocess, "check_output", return_value=commands):
                    with self.assertRaisesRegex(RuntimeError, error):
                        build.inspect_mach_files(root, "x86_64")


if __name__ == "__main__":
    unittest.main()
