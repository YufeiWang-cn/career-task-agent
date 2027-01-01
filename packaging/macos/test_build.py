"""Exercise deployment checks without macOS tools or a signing identity."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("macos_build", Path(__file__).with_name("build.py"))
assert spec is not None and spec.loader is not None
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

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


class DeploymentTests(unittest.TestCase):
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
