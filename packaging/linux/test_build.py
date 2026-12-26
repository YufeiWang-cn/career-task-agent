"""Offline packaging checks. No system package manager or desktop process is invoked."""

import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import call, mock_open, patch
from xml.etree import ElementTree

spec = importlib.util.spec_from_file_location("linux_build", Path(__file__).with_name("build.py"))
assert spec is not None and spec.loader is not None
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

RUNNER = {
    "GITHUB_ACTIONS": "true",
    "RUNNER_ENVIRONMENT": "github-hosted",
    "RUNNER_OS": "Linux",
    "RUNNER_ARCH": "X64",
}


class PackageTests(unittest.TestCase):
    def test_control_and_menu_match_the_payload(self) -> None:
        release = build.version()
        for arch in ("amd64", "arm64"):
            control = build.control(release, arch, 100)
            self.assertIn(f"Architecture: {arch}\n", control)
            self.assertIn(f"Version: {release}\n", control)
            depends = next(line for line in control.splitlines() if line.startswith("Depends:"))
            self.assertNotIn("python", depends)
            for package in ("libc6 (>= 2.39)", "libxcb-cursor0", "libxkbcommon-x11-0", "libgl1"):
                self.assertIn(package, depends)
        menu = (build.HERE / build.MENU.name).read_text(encoding="utf-8").splitlines()
        self.assertIn(f"Exec=/{build.APP.as_posix()}/CareerTask", menu)
        self.assertIn(f"Icon={build.ICON.stem}", menu)
        self.assertIn("Terminal=false", menu)
        icon = ElementTree.parse(build.HERE / build.ICON.name)
        self.assertEqual(icon.getroot().tag, "{http://www.w3.org/2000/svg}svg")

    def test_elf_arch_must_match_deb(self) -> None:
        for arch, machine, wrong in (("amd64", 62, "arm64"), ("arm64", 183, "amd64")):
            header = b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little")
            with patch.object(Path, "open", mock_open(read_data=header)):
                build.check_elf(Path("CareerTask"), arch)
                with self.assertRaises(RuntimeError):
                    build.check_elf(Path("CareerTask"), wrong)

    def test_self_check_has_isolated_environment(self) -> None:
        with (
            patch.object(build.tempfile, "TemporaryDirectory") as temporary,
            patch.object(build.subprocess, "run") as run,
        ):
            temporary.return_value.__enter__.return_value = "/isolated"
            build.self_check(build.APP)
        self.assertEqual(run.call_args.args[0], [build.APP / "CareerTask", "--self-check"])
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["HOME"], "/isolated")
        self.assertEqual(env["QT_QPA_PLATFORM"], "offscreen")
        self.assertFalse(
            {"DISPLAY", "WAYLAND_DISPLAY", "PYTHONPATH", "DEEPSEEK_API_KEY"} & env.keys()
        )


class InstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.deb = Path("test.deb")
        self.run = self.mock(build.subprocess, "run")
        self.state = self.mock(build, "installed")
        self.verify = self.mock(build, "verify_tree")
        self.exists = self.mock(os.path, "lexists")
        self.exists.return_value = False
        environment = patch.dict(os.environ, RUNNER)
        environment.start()
        self.addCleanup(environment.stop)

    def mock(self, module, name):
        stub = patch.object(module, name)
        self.addCleanup(stub.stop)
        return stub.start()

    def install(self) -> None:
        build.test_install(self.deb, "1.0.0", "amd64")

    def test_rejects_non_hosted_or_wrong_architecture(self) -> None:
        for key in RUNNER:
            with patch.dict(os.environ, {key: "unexpected"}), self.assertRaises(RuntimeError):
                self.install()
        self.run.assert_not_called()
        self.state.assert_not_called()

    def test_does_not_replace_an_existing_package_or_directory(self) -> None:
        self.state.return_value = "1.0.0 amd64 install ok installed"
        with self.assertRaises(RuntimeError):
            self.install()
        self.state.return_value = None
        self.exists.return_value = True
        with self.assertRaises(RuntimeError):
            self.install()
        self.run.assert_not_called()

    def test_verifies_install_and_removal(self) -> None:
        state = "1.0.0 amd64 install ok installed"
        self.state.side_effect = [None, state, state, None]
        self.install()
        self.verify.assert_called_once_with(Path("/"), "1.0.0", "amd64")
        self.assertEqual(
            self.run.call_args_list,
            [
                call(["sudo", "-n", "/usr/bin/dpkg", "--install", self.deb], check=True),
                call(["sudo", "-n", "/usr/bin/dpkg", "--purge", build.PACKAGE], check=True),
            ],
        )

    def test_removes_matching_install_only_on_failed_probe(self) -> None:
        state = "1.0.0 amd64 install ok installed"
        self.verify.side_effect = RuntimeError("offline check failed")
        self.state.side_effect = [None, state, state]
        with self.assertRaisesRegex(RuntimeError, "offline check failed"):
            self.install()
        self.assertIn("--purge", self.run.call_args.args[0])
        self.run.reset_mock()
        self.state.side_effect = [None, state, "2.0.0 amd64 install ok installed"]
        with self.assertRaisesRegex(RuntimeError, "different installation"):
            self.install()
        self.run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
