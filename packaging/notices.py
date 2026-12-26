"""Generate offline notices with the same Python environment that built the onedir."""

import argparse
import re
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


LICENSES = Path(__file__).with_name("licenses")
QT = "6.10.3"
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


def _qt_notices(stage: Path, check: bool) -> str:
    for package in QT_DISTRIBUTIONS:
        if metadata.version(package) != QT:
            raise ValueError(f"Review Qt notices before changing {package} from {QT}")

    sources = {"qtbase"}
    apps = list(stage.glob("*.app"))
    internal = apps[0] / "Contents" if apps else stage / "_internal"
    if check or internal.exists() or (stage / "CareerTask.exe").exists():
        modules, plugins = _qt_inventory(internal)
        if not {"Core", "Gui", "Widgets"} <= modules:
            raise ValueError("Missing Qt6Core, Qt6Gui or Qt6Widgets in the onedir bundle")
        unknown = modules - QT_BASE - QT_SVG - QT_WAYLAND
        if unknown:
            raise ValueError("Review license and source for Qt modules: " + ", ".join(sorted(unknown)))
        if modules & QT_SVG:
            sources.add("qtsvg")
        if modules & QT_WAYLAND:
            sources.add("qtwayland")
        if plugins & QT_IMAGES:
            sources.add("qtimageformats")
        if any(internal.rglob("*.qm")):
            sources.add("qttranslations")
        inventory = "Qt 动态库  " + "、".join(f"Qt6{name}" for name in sorted(modules))
        if "opengl32sw" in plugins:
            inventory += "\n软件 OpenGL  opengl32sw.dll（Mesa / LLVM）"
    else:
        # A standalone preview can be generated without running PyInstaller.
        inventory = "构建预览，尚未核对分发目录内的 Qt 动态库。"
        sources.update(("qtsvg", "qtimageformats", "qttranslations"))

    urls = [
        f"https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{QT}-src/"
        f"pyside-setup-everywhere-src-{QT}.tar.xz"
    ]
    for name in sorted(sources):
        urls.append(
            f"https://download.qt.io/archive/qt/6.10/{QT}/submodules/"
            f"{name}-everywhere-src-{QT}.tar.xz"
        )
    return f"""Qt / Qt for Python
Copyright (C) The Qt Company Ltd. and other contributors.
PySide6-Essentials {QT}、shiboken6 {QT} 与 Qt {QT} 使用 GNU LGPL v3。
{inventory}

程序通过独立的动态库加载这些组件。你可以修改这些库，用接口兼容的修改版替换它们，
并为调试这些修改对程序进行逆向工程。关闭程序后，在安装目录的 _internal 下按原文件名
和目录结构替换动态库、扩展和插件。macOS 使用应用包内的 Contents/Frameworks，
替换后需重新签名本地副本。请保持架构及二进制接口兼容。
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


def generate(stage: Path, *, check_qt: bool = False) -> None:
    python_version = ".".join(map(str, sys.version_info[:3]))
    license_path = Path(sys.base_prefix) / "LICENSE.txt"
    if not license_path.is_file():
        license_path = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    installer = {
        "win32": "安装程序使用 Inno Setup 制作。https://jrsoftware.org/",
        "darwin": "macOS 磁盘映像由 hdiutil 制作。",
        "linux": "Debian 软件包由 dpkg-deb 制作。",
    }[sys.platform]
    sections = [
        "职行助手 CareerTask Agent\n第三方组件与许可 / Third-party notices",
        _qt_notices(stage, check_qt),
        "Python " + python_version + "\nhttps://www.python.org/\n\n"
        + license_path.read_text(encoding="utf-8-sig"),
        "Python 依赖、可选组件和构建工具\n"
        "以下按发行包列出许可，包含 PyInstaller 引导程序及构建工具，"
        "部分工具仅在构建时使用。\n"
        + installer,
        *(_package_notices(dist) for dist in _packages()),
    ]
    for name in ("LGPL-3.0", "GPL-3.0", f"Qt-Third-Party-{QT}"):
        text = (LICENSES / f"{name}.txt").read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Missing license content in {name}")
        sections.append(text)
    document = ("\n\n" + "=" * 76 + "\n\n").join(sections)
    stage.mkdir(exist_ok=True, parents=True)
    (stage / "THIRD-PARTY-NOTICES.txt").write_text(document, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="PyInstaller onedir root")
    parser.add_argument("--check-qt", action="store_true", help="Require a staged Qt installation")
    args = parser.parse_args()
    generate(args.stage, check_qt=args.check_qt)
