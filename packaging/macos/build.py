"""Build and verify a native macOS DMG with an ad-hoc signature.

Run on the matching macOS host with Python 3.12:
    python -m pip install '.[desktop]' pyinstaller==6.22.3 pillow packaging
    python -I packaging/macos/build.py --arch arm64
Use --arch x86_64 on an Intel Mac. No Developer ID or notarization is provided.
"""

import argparse
import hashlib
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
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
        [sys.executable, "-I", PACKAGING / "notices.py", image, "--check-qt"],
        cwd=stage, check=True,
    )
    # Keep notices both on the image and inside the copy dragged into Applications.
    shutil.copyfile(image / NOTICES, app / "Contents/Resources" / NOTICES)
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(
        CFBundleVersion=release, CFBundleShortVersionString=release,
        CFBundleDisplayName="职行助手 CareerTask", LSMinimumSystemVersion="13.0",
    )
    plist.write_bytes(plistlib.dumps(info))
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
        or (data / "desktop-version.txt").read_text(encoding="ascii").strip() != release
    ):
        raise RuntimeError("Bundle metadata does not match the release")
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
    subprocess.run(["codesign", "--verify", "--deep", "--strict", mount / APP], check=True)
    home = stage / "probe-home"
    home.mkdir()
    subprocess.run(
        [launcher, "--self-check"], cwd=home, timeout=120, check=True,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "HOME": str(home)},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", required=True, choices=("arm64", "x86_64"))
    arch = parser.parse_args().arch
    if sys.platform != "darwin" or platform.machine() != arch:
        parser.error(f"Run with a native {arch} Python on macOS")
    for name, expected in (("PyInstaller", "6.22.3"), ("PySide6-Essentials", "6.10.3")):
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
        # A failed detach must never leave a mounted volume under recursive cleanup.
        mount = Path(tempfile.mkdtemp(prefix="careertask-mount-"))
        try:
            subprocess.run(
                ["hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen",
                 "-mountpoint", mount, dmg], check=True,
            )
            if not mount.is_mount():
                raise RuntimeError("The DMG was not mounted at the requested location")
            verify_image(mount, release, arch, stage)
        finally:
            if mount.is_mount():
                subprocess.run(["hdiutil", "detach", mount], check=True)
            if mount.exists():
                mount.rmdir()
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
