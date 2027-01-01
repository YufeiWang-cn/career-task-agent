"""Build and verify a native macOS DMG with an ad-hoc signature.

Run on the matching macOS host with Python 3.12:
    python -m pip install . pyinstaller==6.22.3 pillow packaging
    python -m pip install --only-binary=:all: --require-hashes -r packaging/macos/macos13.txt
    python -I packaging/macos/build.py --arch arm64
Use --arch x86_64 on an Intel Mac. No Developer ID or notarization is provided.
"""

import argparse
import errno
import hashlib
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[2]
PACKAGING = ROOT / "packaging"
PACKAGE = ROOT / "src" / "deepseek_agent"
APP = "CareerTask.app"
BUNDLE_ID = "io.github.yufeiwang-cn.CareerTask"
NOTICES = "THIRD-PARTY-NOTICES.txt"
MINIMUM_OS = "13.0"
PYSIDE = "6.8.0.2"
DISPLAY_NAMES = {"en": "CareerTask Agent", "zh-Hans": "职行助手"}
INSTRUCTIONS = """CareerTask Agent · macOS {minimum}+

Drag CareerTask.app to Applications. To upgrade, quit CareerTask and replace
the app. Moving it to the Trash in Finder keeps your settings.
For optional cleanup, open the installed copy and choose Uninstall options
at startup or in About. Clear personal settings is unchecked by default.
If selected, removal of settings waits for a successful move to the Trash.
Profiles and conversations stay in ~/Library/Application Support/CareerTask.
This build has an ad-hoc signature and is not notarized by Apple.

职行助手 · macOS {minimum} 及以上

将 CareerTask.app 拖到“应用程序”。升级前请先退出，再替换原应用。
在 Finder 中将应用移至废纸篓会保留设置。如需清除设置，打开已安装的应用，
在启动设置或“关于”中选择“卸载选项”。“清除个人设置”默认不勾选。
勾选后仅在成功移至废纸篓后清除设置。档案和会话保留在
~/Library/Application Support/CareerTask。
本构建仅使用本地临时签名，未经 Apple 公证。
""".format(minimum=MINIMUM_OS)

# Thin 32/64-bit and universal Mach-O files, in either byte order.
MACH_MAGICS = {
    magic.to_bytes(4, byteorder)
    for magic in (0xFEEDFACE, 0xFEEDFACF, 0xCAFEBABE, 0xCAFEBABF)
    for byteorder in ("big", "little")
}


def localized_name(name: str) -> str:
    return f'"CFBundleName" = "{name}";\n"CFBundleDisplayName" = "{name}";\n'


def deployment_target(commands: str) -> tuple[int, int, int]:
    """Parse only deployment load commands, never the build SDK or a dylib version."""
    for block in re.split(r"(?m)^\s*Load command \d+\s*$", commands):
        if re.search(r"(?m)^\s*cmd LC_BUILD_VERSION\s*$", block):
            if not re.search(r"(?im)^\s*platform\s+(?:macos|1)\s*$", block):
                raise ValueError("Expected a macOS deployment target")
            field = "minos"
        elif re.search(r"(?m)^\s*cmd LC_VERSION_MIN_MACOSX\s*$", block):
            field = "version"
        else:
            continue
        match = re.search(rf"(?m)^\s*{field}\s+(\d+)\.(\d+)(?:\.(\d+))?\s*$", block)
        if match:
            return int(match[1]), int(match[2]), int(match[3] or 0)
    raise ValueError("Missing macOS deployment target")


def inspect_mach_files(contents: Path, arch: str) -> None:
    """Check all bundled native code including extension modules and Qt plugins."""
    minimum = tuple(map(int, MINIMUM_OS.split("."))) + (0,)
    targets: list[tuple[int, int, int]] = []
    for path in contents.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as binary:
            if binary.read(4) not in MACH_MAGICS:
                continue
        commands = subprocess.check_output(["otool", "-arch", arch, "-l", path], text=True)
        try:
            target = deployment_target(commands)
        except ValueError as exc:
            raise RuntimeError(f"Cannot verify {arch} slice of {path}: {exc}") from exc
        if target > minimum:
            found = ".".join(map(str, target))
            raise RuntimeError(f"{path} requires macOS {found}, expected <= {MINIMUM_OS}")
        targets.append(target)
    if not targets:
        raise RuntimeError("The bundle contains no native binaries")
    print(f"Verified {len(targets)} Mach-O {arch} slices. Highest minimum: {max(targets)}")


def build_app(stage: Path, image: Path, release: str, arch: str) -> None:
    """Keep PyInstaller's work files and the unbundled onedir tree outside the image."""
    shutil.copyfile(PACKAGING / "windows/CareerTask.ico", stage / "icon.ico")
    (stage / "desktop-version.txt").write_text(release + "\n", encoding="ascii")
    metadata = stage / f"deepseek_agent-{release}.dist-info"
    metadata.mkdir()
    (metadata / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: deepseek-agent\nVersion: {release}\n", encoding="ascii"
    )
    command = [
        sys.executable, "-I", "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
        "--noupx", "--name", "CareerTask", "--target-arch", arch,
        "--osx-bundle-identifier", BUNDLE_ID, "--icon", "icon.ico",
        "--paths", str(ROOT / "src"),
        "--add-data", "icon.ico:deepseek_agent",
        "--add-data", "desktop-version.txt:deepseek_agent",
        "--add-data", f"{metadata.name}:{metadata.name}",
        "--add-data", f"{PACKAGE}/prompts/*.md:deepseek_agent/prompts",
        "--collect-submodules", "openai",
        "--recursive-copy-metadata", "openai",
    ]
    for package in ("pypdf", "python-dotenv"):
        command.extend(("--copy-metadata", package))
    for module in (
        "tkinter", "_tkinter", "deepseek_agent.ui", "deepseek_agent.web",
        "deepseek_agent.web_app", "deepseek_agent.gui_app",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    ):
        command.extend(("--exclude-module", module))
    subprocess.run(
        [*command, PACKAGING / "desktop.py"], cwd=stage, check=True,
        env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(stage / "cache")},
    )
    app = image / APP
    (stage / "dist" / APP).rename(app)
    subprocess.run(
        [sys.executable, "-I", PACKAGING / "notices.py", image, "--check-qt", "--macos13"],
        cwd=stage, check=True,
    )
    # Keep notices both on the image and inside the copy dragged into Applications.
    shutil.copyfile(image / NOTICES, app / "Contents/Resources" / NOTICES)
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(
        CFBundleVersion=release, CFBundleShortVersionString=release,
        CFBundleDisplayName="CareerTask", CFBundleDevelopmentRegion="en",
        CFBundleLocalizations=list(DISPLAY_NAMES), LSMinimumSystemVersion=MINIMUM_OS,
    )
    plist.write_bytes(plistlib.dumps(info))
    for locale, name in DISPLAY_NAMES.items():
        folder = app / "Contents/Resources" / f"{locale}.lproj"
        folder.mkdir(exist_ok=True)
        (folder / "InfoPlist.strings").write_text(localized_name(name), encoding="utf-16")
    (image / "Install.txt").write_text(INSTRUCTIONS, encoding="utf-8")
    for path in app.rglob("*"):
        if re.search(r"^\.env($|\.)|\.(sqlite3?|db|log)$", path.name, re.IGNORECASE):
            raise RuntimeError(f"Unexpected local configuration or data: {path.name}")
    # PyInstaller has already signed the nested binaries. Seal the updated resources.
    subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", app], check=True)
    (image / "Applications").symlink_to("/Applications", target_is_directory=True)


def verify_image(mount: Path, release: str, arch: str, stage: Path) -> None:
    """Validate the mounted app and run its offline probe without opening Finder."""
    contents = mount / APP / "Contents"
    launcher = contents / "MacOS/CareerTask"
    resources = contents / "Resources"
    data = resources / "deepseek_agent"
    if (mount / "Applications").readlink() != Path("/Applications"):
        raise RuntimeError("Missing Applications shortcut")
    notices = (mount / NOTICES).read_bytes()
    if not notices.strip() or notices != (resources / NOTICES).read_bytes():
        raise RuntimeError("Missing or inconsistent third-party notices")
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    if (
        info["CFBundleIdentifier"] != BUNDLE_ID
        or info["CFBundleExecutable"] != launcher.name
        or info["CFBundleShortVersionString"] != release
        or info["CFBundleVersion"] != release
        or info["LSMinimumSystemVersion"] != MINIMUM_OS
        or info["CFBundleLocalizations"] != list(DISPLAY_NAMES)
        or (data / "desktop-version.txt").read_text(encoding="ascii").strip() != release
    ):
        raise RuntimeError("Bundle metadata does not match the release")
    for locale, name in DISPLAY_NAMES.items():
        strings = resources / f"{locale}.lproj/InfoPlist.strings"
        if strings.read_text(encoding="utf-16") != localized_name(name):
            raise RuntimeError(f"Missing localized bundle name: {locale}")
    if (mount / "Install.txt").read_text(encoding="utf-8") != INSTRUCTIONS:
        raise RuntimeError("Missing bilingual installation instructions")
    for path in (
        resources / info["CFBundleIconFile"], data / "icon.ico",
        data / "prompts/system.md", data / "prompts/career.md",
    ):
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f"Missing resource: {path.name}")
    actual = subprocess.check_output(["lipo", "-archs", launcher], text=True).strip()
    if actual != arch:
        raise RuntimeError(f"Expected {arch} launcher, found {actual}")
    frameworks = contents / "Frameworks"
    for name in ("QtCore", "QtGui", "QtWidgets", "libqcocoa.dylib"):
        binary = next((p for p in frameworks.rglob(name) if p.is_file()), None)
        if binary is None:
            raise RuntimeError(f"Missing native Qt component: {name}")
        slices = subprocess.check_output(["lipo", "-archs", binary], text=True).split()
        if arch not in slices:
            raise RuntimeError(f"No {arch} slice in {name}")
    inspect_mach_files(contents, arch)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", mount / APP], check=True)
    home = stage / "probe-home"
    home.mkdir()
    subprocess.run(
        [launcher, "--self-check"], cwd=home, timeout=120, check=True,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "HOME": str(home)},
    )


def detach_image(mount: Path) -> None:
    # The system may still have the just-launched application open. Never force
    # unmount or remove the mount point after a failed detach.
    for attempt in range(4):
        try:
            subprocess.run(["hdiutil", "detach", mount], check=True)
            return
        except subprocess.CalledProcessError as error:
            if error.returncode != errno.EBUSY or attempt == 3:
                raise
            delay = 2 ** attempt
            print(f"DMG still busy after verification, retrying detach in {delay}s", flush=True)
            time.sleep(delay)


@contextmanager
def mounted_image(dmg: Path) -> Iterator[Path]:
    # A failed detach must never leave a mounted volume under recursive cleanup.
    mount = Path(tempfile.mkdtemp(prefix="careertask-mount-"))
    try:
        subprocess.run(
            ["hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen",
             "-mountpoint", mount, dmg], check=True,
        )
        if not mount.is_mount():
            raise RuntimeError("The DMG was not mounted at the requested location")
        yield mount
    finally:
        if mount.is_mount():
            detach_image(mount)
        if mount.exists():
            mount.rmdir()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", required=True, choices=("arm64", "x86_64"))
    arch = parser.parse_args().arch
    if sys.platform != "darwin" or platform.machine() != arch:
        parser.error(f"Run with a native {arch} Python on macOS")
    for name, expected in (
        ("PyInstaller", "6.22.3"), ("PySide6-Essentials", PYSIDE), ("shiboken6", PYSIDE),
    ):
        if version(name) != expected:
            parser.error(f"Install {name}=={expected}")
    with (ROOT / "pyproject.toml").open("rb") as source:
        release = tomllib.load(source)["project"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", release):
        parser.error("Expected a stable X.Y.Z project version")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".macos-", dir=dist) as temp:
        stage = Path(temp)
        image = stage / "image"
        image.mkdir()
        build_app(stage, image, release, arch)
        dmg = stage / f"CareerTask-{release}-macos-{arch}.dmg"
        subprocess.run(
            ["hdiutil", "create", "-volname", "CareerTask", "-srcfolder", image,
             "-fs", "HFS+", "-format", "UDZO", dmg], check=True,
        )
        subprocess.run(["hdiutil", "verify", dmg], check=True)
        with mounted_image(dmg) as mount:
            verify_image(mount, release, arch, stage)
        digest = hashlib.sha256()
        with dmg.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        line = f"{digest.hexdigest()}  {dmg.name}"
        checksum = dmg.with_suffix(".dmg.sha256")
        checksum.write_text(line + "\n", encoding="ascii")
        dmg.replace(dist / dmg.name)
        checksum.replace(dist / checksum.name)
        print("Verified ad-hoc build. No Developer ID signature or Apple notarization.")
        print(line)


if __name__ == "__main__":
    main()
