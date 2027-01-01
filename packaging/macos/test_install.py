"""Exercise the actual DMGs and macOS Trash on disposable GitHub runners only."""

import argparse
import hashlib
import os
import platform
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from unittest.mock import patch

PREVIOUS = "0.3.0"
PREVIOUS_SHA256 = {
    "arm64": "b3771f0cdb0711fdc3e777628e0a7c39e6320adb68675ec9af99bf7da2208515",
    "x86_64": "d1c0f7a15352f2d39c9df36d3adadf4680e5602ce97869c5fd9f886e5a5d0f9b",
}
RELEASES = "https://github.com/YufeiWang-cn/career-task-agent/releases/download"
PREFERENCES = {"settings.json", "language.txt"}


def previous_image(home: Path, arch: str) -> Path:
    dmg = home / f"CareerTask-{PREVIOUS}-macos-{arch}.dmg"
    subprocess.run([
        "curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL", "--retry", "3",
        "--max-time", "180", f"{RELEASES}/v{PREVIOUS}/{dmg.name}", "-o", dmg,
    ], check=True)
    digest = hashlib.sha256()
    with dmg.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != PREVIOUS_SHA256[arch]:
        raise RuntimeError("Previous release checksum mismatch")
    return dmg


def upgrade_images(home: Path, arch: str, release: str) -> list[tuple[str, Path]]:
    """Keep the original upgrade path and optionally exercise the last stable DMG."""
    images = [(PREVIOUS, previous_image(home, arch))]
    # The rehearsal workflow verifies the published digest before passing this file.
    baseline = os.environ.get("CAREERTASK_BASELINE_041")
    if baseline:
        dmg = Path(baseline)
        if (not dmg.is_absolute() or dmg.is_symlink() or not dmg.is_file()
                or dmg.name != f"CareerTask-0.4.1-macos-{arch}.dmg"
                or tuple(map(int, release.split("."))) <= (0, 4, 1)):
            raise RuntimeError("Expected a matching 0.4.1 DMG and a newer candidate")
        images.append(("0.4.1", dmg))
    return images


def install(dmg: Path, bundle: Path, version: str, arch: str) -> None:
    from build import APP, BUNDLE_ID, mounted_image

    if bundle.exists() or bundle.is_symlink():
        raise RuntimeError("Refusing to merge with an existing application")
    with mounted_image(dmg) as mount:
        subprocess.run(["ditto", mount / APP, bundle], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", bundle], check=True)
    info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
    launcher = bundle / "Contents/MacOS/CareerTask"
    actual = subprocess.check_output(["lipo", "-archs", launcher], text=True).strip()
    if (actual != arch or info["CFBundleIdentifier"] != BUNDLE_ID
            or info["CFBundleShortVersionString"] != version):
        raise RuntimeError("Wrong application, architecture or installed version")
    subprocess.run([launcher, "--self-check"], cwd=bundle.parent, timeout=120, check=True)
    print(f"Installed and started {version} {arch} from {dmg.name}", flush=True)


def seed_data(profile: Path, workspace: Path) -> dict[Path, bytes]:
    from deepseek_agent.desktop_profile import DesktopProfile, save_profile
    from deepseek_agent.i18n import set_language

    workspace.mkdir()
    user = DesktopProfile(workspace, "career", "offline")
    save_profile(profile, user)
    set_language("en", profile)
    storage = user.settings(profile).storage_root / "data/career/default"
    files = {
        storage / "sessions/check.json": '{"text":"原文 Original conversation"}',
        storage / "profile.sqlite3": "Career evidence",
        profile / "usage.sqlite3": "Token counts",
        profile / "logs/agent.log": "Test log",
        workspace / "Resume.txt": "个人简历 / Résumé",
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return {p: p.read_bytes() for p in [*files, *(profile / name for name in PREFERENCES)]}


def verify_data(expected: dict[Path, bytes], *, cleared: bool = False) -> None:
    for path, original in expected.items():
        if cleared and path.name in PREFERENCES:
            if path.exists() or path.is_symlink():
                raise RuntimeError(f"Preference still present: {path.name}")
        elif path.read_bytes() != original:
            raise RuntimeError(f"Unintended change to {path.name}")


def check_removal(bundle: Path, profile: Path, release: str,
                  data: dict[Path, bytes], *, clear: bool) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QWidget
    from deepseek_agent.desktop import removal, uninstall

    # Only the frozen launcher identity is supplied by the test. The actual installed
    # app has already run. Use the same Qt worker and native Trash as the product.
    with (
        patch.object(sys, "frozen", True, create=True),
        patch.object(sys, "executable", str(bundle / "Contents/MacOS/CareerTask")),
    ):
        if removal.installed_target() != bundle or bundle.resolve(strict=True) != bundle:
            raise RuntimeError("Unexpected uninstall target")
        if not clear:
            cancelled = []

            def cancel():
                dialog = QApplication.activeModalWidget()
                cancelled.append(not dialog.choice.isChecked())
                dialog.choice.setChecked(True)
                dialog.reject()

            QTimer.singleShot(0, cancel)
            uninstall.request_uninstall(
                QWidget(), profile, release, lambda: cancelled.append(False) or False,
            )
            if cancelled != [True] or not bundle.exists():
                raise RuntimeError("Unexpected uninstall default or cancellation")
            verify_data(data)
            if removal.uninstall(profile, PREVIOUS, clear=True) is not removal.Removal.FAILED:
                raise RuntimeError("A stale uninstaller should have been rejected")
            if not bundle.is_dir():
                raise RuntimeError("Application missing after version mismatch")
            verify_data(data)
            print("Offscreen cancellation and stale version both preserved installation")
        results = SimpleQueue()
        worker = Thread(target=uninstall._run, args=(profile, release, clear, results), daemon=True)
        worker.start()
        worker.join(timeout=60)
        expected = removal.Removal.CLEARED if clear else removal.Removal.KEPT
        if worker.is_alive() or results.get_nowait() is not expected or bundle.exists():
            raise RuntimeError("Native macOS Trash or settings check failed")
        print(f"macOS Trash succeeded, preferences {expected.name}", flush=True)


def exercise(home: Path, arch: str, release: str, candidate: Path) -> None:
    from build import APP
    from PySide6.QtWidgets import QApplication
    from deepseek_agent.desktop_profile import data_directory, read_profile

    app = QApplication([])
    profile = data_directory()
    bundle = home / "Applications" / APP
    if (app.platformName() != "offscreen" or Path.home() != home
            or profile != home / "Library/Application Support/CareerTask"):
        raise RuntimeError("Unexpected home directory or Qt platform")
    bundle.parent.mkdir()
    workspace = home / "CareerTaskWorkspace"
    expected = None
    for version, image in upgrade_images(home, arch, release):
        install(image, bundle, version, arch)
        if expected is None:
            expected = seed_data(profile, workspace)
        else:
            verify_data(expected)
        # Finder upgrades replace the entire bundle instead of merging its contents.
        bundle.rename(home / f"previous-{version}.app")
        install(candidate, bundle, release, arch)
        verify_data(expected)
        if read_profile(profile).workspace != workspace:
            raise RuntimeError("Upgraded profile is unreadable")
        print(f"Upgrade {version} -> {release} retained settings, language, usage, chat, "
              "profile, logs and résumé", flush=True)
        check_removal(bundle, profile, release, expected, clear=False)
        verify_data(expected)
    if expected is None:
        raise RuntimeError("No previous DMG was tested")
    install(candidate, bundle, release, arch)
    verify_data(expected)
    check_removal(bundle, profile, release, expected, clear=True)
    verify_data(expected, cleared=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", required=True, choices=PREVIOUS_SHA256)
    arch = parser.parse_args().arch
    if (sys.platform != "darwin" or platform.machine() != arch
            or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
        parser.error("Use a matching disposable GitHub-hosted macOS runner")
    from build import ROOT, tomllib

    with (ROOT / "pyproject.toml").open("rb") as source:
        release = tomllib.load(source)["project"]["version"]
    candidate = ROOT / "dist" / f"CareerTask-{release}-macos-{arch}.dmg"
    if release == PREVIOUS or not candidate.is_file():
        parser.error("Missing new candidate DMG")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as folder:
        home = Path(folder).resolve(strict=True)
        with patch.dict(os.environ, HOME=str(home), QT_QPA_PLATFORM="offscreen"):
            exercise(home, arch, release, candidate)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
