"""Offline packaging checks. No system package manager or desktop process is invoked."""

import importlib.util
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, mock_open, patch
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


class QtPluginTests(unittest.TestCase):
    def test_hook_skips_only_the_tiff_plugin_linked_to_the_older_abi(self) -> None:
        hook = build.HERE / "hooks/hook-PySide6.QtGui.py"
        target = "PySide6/Qt/plugins/imageformats"
        ico = ("/qt/libqico.so", target)
        tiff = ("/qt/libqtiff.so", target)
        other = ("/other/libqtiff.so", "other")
        for soname in ("libtiff.so.5", "libtiff.so.6", "libtiff.so.50"):
            qt = Mock()
            qt.add_qt6_dependencies.return_value = (["QtCore"], [ico, tiff, other], ["data"])
            report = f" 0x1 (NEEDED) Shared library: [{soname}]\n"
            with (
                self.subTest(soname=soname),
                patch.dict(sys.modules, {"PyInstaller.utils.hooks.qt": qt}),
                patch.object(build.subprocess, "check_output", return_value=report) as readelf,
            ):
                collected = runpy.run_path(str(hook))
                readelf.assert_called_once()
                self.assertEqual(readelf.call_args.args[0][-1], tiff[0])
                expected = [ico, other] if soname == "libtiff.so.5" else [ico, tiff, other]
                self.assertEqual(collected["binaries"], expected)
                self.assertEqual(collected["hiddenimports"], ["QtCore"])
                self.assertEqual(collected["datas"], ["data"])

    def bundle(self, arch: str) -> Path:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        internal = root / "_internal"
        resources = internal / "deepseek_agent"
        (resources / "prompts").mkdir(parents=True)
        for path in (
            root / "THIRD-PARTY-NOTICES.txt", resources / "icon.ico",
            resources / "prompts/system.md", resources / "prompts/career.md",
            resources / "desktop-version.txt",
        ):
            path.write_text("1.0.0", encoding="ascii")
        (internal / "libpython3.12.so.1.0").touch()
        header = b"\x7fELF\x02\x01" + bytes(12) + build.ARCHES[arch][1].to_bytes(2, "little")
        (root / "CareerTask").write_bytes(header)
        plugins = internal / "PySide6/Qt/plugins"
        for name in (
            "platforms/libqoffscreen.so", "platforms/libqxcb.so", "platforms/libqwayland.so",
            "imageformats/libqico.so", "imageformats/libqwebp.so",
        ):
            (plugins / name).parent.mkdir(parents=True, exist_ok=True)
            (plugins / name).write_bytes(header)
        return root

    def test_platform_and_image_plugins_are_checked_on_both_architectures(self) -> None:
        for arch in build.ARCHES:
            root = self.bundle(arch)
            with self.subTest(arch=arch), patch.object(
                build.subprocess, "check_output", return_value="resolved"
            ) as ldd:
                build.inspect_bundle(root, "1.0.0", arch)
                checked = [item.args[0][1].name for item in ldd.call_args_list]
                self.assertCountEqual(checked, [
                    "libqoffscreen.so", "libqxcb.so", "libqwayland.so", "libqico.so", "libqwebp.so"
                ])

    def test_missing_image_dependency_stops_packaging(self) -> None:
        def report(args, **kwargs):
            return "libtiff.so.5 => not found" if args[1].name == "libqtiff.so" else "resolved"

        root = self.bundle("amd64")
        images = root / "_internal/PySide6/Qt/plugins/imageformats"
        (images / "libqtiff.so").write_bytes((images / "libqico.so").read_bytes())
        with patch.object(build.subprocess, "check_output", side_effect=report):
            with self.assertRaisesRegex(RuntimeError, r"libqtiff\.so.*\nlibtiff\.so\.5"):
                build.inspect_bundle(root, "1.0.0", "amd64")

    def test_icon_plugin_must_exist_and_match_architecture(self) -> None:
        root = self.bundle("arm64")
        icon = root / "_internal/PySide6/Qt/plugins/imageformats/libqico.so"
        with patch.object(build.subprocess, "check_output", return_value="resolved"):
            icon.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + (62).to_bytes(2, "little"))
            with self.assertRaisesRegex(RuntimeError, "arm64 ELF file.*libqico"):
                build.inspect_bundle(root, "1.0.0", "arm64")
            icon.unlink()
            with self.assertRaisesRegex(FileNotFoundError, "libqico"):
                build.inspect_bundle(root, "1.0.0", "arm64")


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
