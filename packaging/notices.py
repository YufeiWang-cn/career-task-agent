"""Generate offline notices with the same Python environment that built the onedir."""

import argparse
import platform
import re
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


LICENSES = Path(__file__).with_name("licenses")
QT = "6.10.3"
COMPAT_QT = "6.8.0"
COMPAT_PYSIDE = "6.8.0.2"
QT_DISTRIBUTIONS = ("PySide6-Essentials", "shiboken6")
QT_BASE = {
    "Core", "Gui", "Widgets", "Network", "OpenGL", "OpenGLWidgets", "PrintSupport",
    "Concurrent", "DBus", "Sql", "Test", "Xml",
    "XcbQpa", "EglFSDeviceIntegration", "EglFsKmsSupport", "EglFSKmsSupport", "KmsSupport",
    # Qt 6.10.3 builds these client modules in qtbase/src/plugins/platforms/wayland.
    "WaylandClient", "WlShellIntegration",
}
QT_SVG = {"Svg", "SvgWidgets"}
QT_IMAGES = {"qicns", "qtga", "qtiff", "qwbmp", "qwebp"}
QT_WAYLAND = {"WaylandEglClientHwIntegration"}


def _qt_inventory(root: Path) -> tuple[set[str], set[str]]:
    """Inspect actual packaged libraries on Windows, Linux and macOS."""
    modules: set[str] = set()
    plugins: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        match = re.fullmatch(r"Qt6(\w+)\.dll|libQt6(\w+)\.so\.6(?:\.\d+)*", path.name)
        if match:
            modules.add(match[1] or match[2])
        elif path.name.startswith("Qt") and f"{path.name}.framework" in path.parts:
            modules.add(path.name[2:])
        if path.suffix in (".dll", ".so", ".dylib"):
            plugins.add(path.stem.removeprefix("lib"))
    return modules, plugins


def _runtime_directory(stage: Path) -> Path:
    apps = list(stage.glob("*.app"))
    if apps:
        return apps[0] / "Contents"
    runtimes = [path for path in stage.glob("_runtime-*-py*") if path.is_dir()]
    if len(runtimes) > 1:
        raise ValueError("Multiple Windows runtime directories in the staged bundle")
    return runtimes[0] if runtimes else stage / "_internal"


def _qt_notices(
    stage: Path, check: bool, *, jammy_arm64: bool = False, macos13: bool = False,
) -> str:
    if jammy_arm64 and (sys.platform != "linux" or platform.machine() != "aarch64"):
        raise ValueError("The Jammy PySide6 build is restricted to ARM64 Linux")
    if macos13 and sys.platform != "darwin":
        raise ValueError("The macOS 13 PySide6 build is restricted to macOS")
    qt = COMPAT_QT if jammy_arm64 or macos13 else QT
    binding = COMPAT_PYSIDE if jammy_arm64 or macos13 else QT
    for package in QT_DISTRIBUTIONS:
        if metadata.version(package) != binding:
            raise ValueError(f"Review Qt notices before changing {package} from {binding}")

    sources = {"qtbase"}
    internal = _runtime_directory(stage)
    runtime = "Contents/Frameworks" if internal.name == "Contents" else internal.name
    if check or internal.exists() or (stage / "CareerTask.exe").exists():
        modules, plugins = _qt_inventory(internal)
        if not {"Core", "Gui", "Widgets"} <= modules:
            raise ValueError("Missing Qt6Core, Qt6Gui or Qt6Widgets in the onedir bundle")
        unknown = modules - QT_BASE - QT_SVG - QT_WAYLAND
        if unknown:
            raise ValueError("Review license and source for Qt modules: " + ", ".join(sorted(unknown)))
        if modules & QT_SVG:
            sources.add("qtsvg")
        # The 6.8 Wayland client still lives in qtwayland, not qtbase.
        if modules & QT_WAYLAND or (jammy_arm64 and "WaylandClient" in modules):
            sources.add("qtwayland")
        if plugins & QT_IMAGES:
            sources.add("qtimageformats")
        if any(internal.rglob("*.qm")):
            sources.add("qttranslations")
        inventory = "Qt 动态库 / Qt libraries  " + ", ".join(f"Qt6{name}" for name in sorted(modules))
        if "opengl32sw" in plugins:
            inventory += "\n软件 OpenGL  opengl32sw.dll（Mesa / LLVM）"
    else:
        # A standalone preview can be generated without running PyInstaller.
        inventory = "构建预览，尚未核对分发目录内的 Qt 动态库。"
        sources.update(("qtsvg", "qtimageformats", "qttranslations"))

    urls = [
        f"https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{binding}-src/"
        f"pyside-setup-everywhere-src-{qt}.tar.xz"
    ]
    for name in sorted(sources):
        urls.append(
            f"https://download.qt.io/archive/qt/{qt.rsplit('.', 1)[0]}/{qt}/submodules/"
            f"{name}-everywhere-src-{qt}.tar.xz"
        )
    return f"""Qt / Qt for Python
Copyright (C) The Qt Company Ltd. and other contributors.
PySide6-Essentials {binding}、shiboken6 {binding} 与 Qt {qt} 使用 GNU LGPL v3。
{inventory}

PySide6-Essentials, shiboken6 and Qt are dynamically linked under GNU LGPL v3.
You may modify and replace them with compatible builds and reverse engineer
the program to debug those modifications. Quit the app and preserve file names
and paths under {runtime}. Re-sign local
macOS copies after changes. Keep the same architecture and binary interface.
The LGPL v3 and GPL v3 texts follow. The links below provide the corresponding
sources, build scripts and third-party licenses.

程序通过独立的动态库加载这些组件。你可以修改这些库，用接口兼容的修改版替换它们，
并为调试这些修改对程序进行逆向工程。关闭程序后，在 {runtime} 下按原文件名
和目录结构替换动态库、扩展和插件。macOS 替换后需重新签名本地副本。
请保持架构及二进制接口兼容。
本文件收录 GNU LGPL v3 及其引用的 GNU GPL v3 全文。

对应版本的源代码、构建脚本及库内第三方许可可从下列 Qt 官方发布包获取。
复制链接到浏览器即可下载，查看本文无需联网。
""" + "\n".join(urls)


def _packages() -> list[metadata.Distribution]:
    # Follow activated dependency markers, including Windows-specific requirements.
    # Do not publish a dump of unrelated packages from the build machine.
    pending = ["openai", "python-dotenv", "pypdf", "pyinstaller", *QT_DISTRIBUTIONS]
    for optional in ("pillow", "tomli"):
        try:
            metadata.version(optional)
        except metadata.PackageNotFoundError:
            continue
        pending.append(optional)
    found: dict[str, metadata.Distribution] = {}
    while pending:
        name = canonicalize_name(pending.pop())
        if name in found:
            continue
        dist = metadata.distribution(name)
        found[name] = dist
        for raw in dist.requires or ():
            requirement = Requirement(raw)
            if requirement.marker is None or requirement.marker.evaluate():
                pending.append(requirement.name)
    # The Qt wheels contain only a commercial license reference; use LGPL texts instead.
    for package in QT_DISTRIBUTIONS:
        found.pop(canonicalize_name(package))
    return [found[key] for key in sorted(found)]


def _package_notices(dist: metadata.Distribution) -> str:
    sections = [f"{dist.metadata['Name']} {dist.version}"]
    for path in sorted(dist.files or ()):
        if not path.parts[0].endswith(".dist-info") or ".." in path.parts:
            continue
        if "licenses" in path.parts or re.match(r"(?i)licen[cs]e|notice|copying|copyright", path.name):
            text = path.read_text(encoding="utf-8-sig")
            if text.strip():
                sections.append(f"[{path.name}]\n{text}")
    if len(sections) == 1:
        raise ValueError(f"Missing local license text for {sections[0]}")
    return "\n\n".join(sections)


def generate(
    stage: Path, *, check_qt: bool = False, jammy_arm64: bool = False, macos13: bool = False,
) -> None:
    python_version = ".".join(map(str, sys.version_info[:3]))
    license_path = Path(sys.base_prefix) / "LICENSE.txt"
    if not license_path.is_file():
        license_path = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    installer = {
        "win32": "安装程序使用 Inno Setup 制作。Installer built with Inno Setup. https://jrsoftware.org/",
        "darwin": "macOS 磁盘映像由 hdiutil 制作。Disk image created with hdiutil.",
        "linux": "Debian 软件包由 dpkg-deb 制作。Debian package built with dpkg-deb.",
    }[sys.platform]
    sections = [
        "职行助手 CareerTask Agent\n第三方组件与许可 / Third-party notices",
        _qt_notices(stage, check_qt, jammy_arm64=jammy_arm64, macos13=macos13),
        "Python " + python_version + "\nhttps://www.python.org/\n\n"
        + license_path.read_text(encoding="utf-8-sig"),
        "Python 依赖、可选组件和构建工具\n"
        "以下按发行包列出许可，包含 PyInstaller 引导程序及构建工具，"
        "部分工具仅在构建时使用。\n"
        "Python dependencies, optional components, PyInstaller bootloader and build tools.\n"
        "Some tools are used only during the build.\n"
        + installer,
        *(_package_notices(dist) for dist in _packages()),
    ]
    qt_version = COMPAT_QT if jammy_arm64 or macos13 else QT
    qt_license = LICENSES / f"Qt-Third-Party-{qt_version}.txt"
    for path in (LICENSES / "LGPL-3.0.txt", LICENSES / "GPL-3.0.txt", qt_license):
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Missing license content in {path.name}")
        sections.append(text)
    document = ("\n\n" + "=" * 76 + "\n\n").join(sections)
    stage.mkdir(exist_ok=True, parents=True)
    (stage / "THIRD-PARTY-NOTICES.txt").write_text(document, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="PyInstaller onedir root")
    parser.add_argument("--check-qt", action="store_true", help="Require a staged Qt installation")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--jammy-arm64", action="store_true", help="Linux ARM64 with Qt 6.8.0")
    target.add_argument("--macos13", action="store_true", help="macOS 13 with Qt 6.8.0")
    args = parser.parse_args()
    generate(args.stage, check_qt=args.check_qt, jammy_arm64=args.jammy_arm64, macos13=args.macos13)
