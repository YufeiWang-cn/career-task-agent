"""Build a native Linux deb and smoke-test its extracted application as a regular user."""

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PACKAGE = "career-task-agent"
APP = Path("opt") / PACKAGE
MENU = Path("usr/share/applications") / f"{PACKAGE}.desktop"
ICON = Path("usr/share/icons/hicolor/scalable/apps") / f"{PACKAGE}.svg"
# uname -m, ELF e_machine, GitHub runner architecture
ARCHES = {"amd64": ("x86_64", 62, "X64"), "arm64": ("aarch64", 183, "ARM64")}
BASELINES = {"22.04": "2.35", "24.04": "2.39"}
# Only the older ARM64 target needs a separate Qt build. Its newer official
# PySide6 wheels require glibc 2.39, even when pip runs on a 22.04 build host.
JAMMY_ARM = ("arm64", "22.04")

# PyInstaller ships Python and Qt. Platform plugins still link the host's display stack.
# https://doc.qt.io/qt-6.10/linux-requirements.html
RUNTIME = """
    libc6 libgcc-s1 libstdc++6 zlib1g libzstd1 libssl3t64 libglib2.0-0t64 libdbus-1-3
    libegl1 libgl1 libglx0 libopengl0 libdrm2 libgbm1 libfontconfig1 libfreetype6
    libx11-6 libx11-xcb1 libxext6 libxi6 libxfixes3 libxrender1 libxrandr2 libice6 libsm6
    libxcb1 libxcb-cursor0 libxcb-glx0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1
    libxcb-randr0 libxcb-render0 libxcb-render-util0 libxcb-shape0 libxcb-shm0
    libxcb-sync1 libxcb-util1 libxcb-xfixes0 libxcb-xkb1 libxcb-xinput0 libxcb-xinerama0
    libxkbcommon0 libxkbcommon-x11-0 libwayland-client0 libwayland-cursor0 libwayland-egl1
    libgtk-3-0t64 librsvg2-common
""".split()
RECOMMENDS = ["fonts-noto-cjk", "xdg-utils"]
TOOLS = ["binutils", "dpkg", "desktop-file-utils"]


def runtime_packages(baseline: str, *, control_file: bool = False) -> list[str]:
    """Resolve pre- and post-time64 package names without weakening the glibc floor."""
    packages = []
    for package in RUNTIME:
        if control_file and package == "libc6":
            package = f"libc6 (>= {BASELINES[baseline]})"
        elif baseline == "22.04" and package.endswith("t64"):
            old = package.removesuffix("t64")
            package = f"{old} | {package}" if control_file else old
        packages.append(package)
    return packages


def package_filename(release: str, arch: str, baseline: str) -> str:
    variant = "jammy-" if (arch, baseline) == JAMMY_ARM else ""
    return f"CareerTask-{release}-linux-{variant}{arch}.deb"


def version() -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    value = project["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("A stable X.Y.Z version is required")
    return value


def output(*args: str | Path) -> str:
    return subprocess.check_output(args, text=True).strip()


def check_host(arch: str, baseline: str) -> None:
    if sys.platform != "linux" or platform.machine() != ARCHES[arch][0]:
        raise RuntimeError(f"Build on a native Linux {arch} runner")
    if os.geteuid() == 0 or output("dpkg", "--print-architecture") != arch:
        raise RuntimeError("Run as a regular user on the requested dpkg architecture")
    expected_glibc = BASELINES[baseline]
    if os.confstr("CS_GNU_LIBC_VERSION") != f"glibc {expected_glibc}":
        raise RuntimeError(f"Build this package on glibc {expected_glibc} ({baseline})")
    if metadata.version("pyinstaller") != "6.22.3":
        raise RuntimeError("PyInstaller 6.22.3 is required")
    expected = "6.8.0.2" if (arch, baseline) == JAMMY_ARM else "6.10.3"
    for package in ("PySide6-Essentials", "shiboken6"):
        if metadata.version(package) != expected:
            raise RuntimeError(f"Expected {package} {expected}")


def check_runner(arch: str) -> None:
    required = {
        "GITHUB_ACTIONS": "true",
        "RUNNER_ENVIRONMENT": "github-hosted",
        "RUNNER_OS": "Linux",
        "RUNNER_ARCH": ARCHES[arch][2],
    }
    if any(os.environ.get(key) != value for key, value in required.items()):
        raise RuntimeError("--test-install is restricted to GitHub-hosted Linux runners")


def check_elf(path: Path, arch: str) -> None:
    with path.open("rb") as stream:
        header = stream.read(20)
    if (
        header[:6] != b"\x7fELF\x02\x01"
        or int.from_bytes(header[18:20], "little") != ARCHES[arch][1]
    ):
        raise RuntimeError(f"Expected a 64-bit {arch} ELF file: {path}")


def freeze(stage: Path, bundle: Path, release: str, *, jammy_arm: bool) -> None:
    metadata_dir = stage / f"deepseek_agent-{release}.dist-info"
    metadata_dir.mkdir()
    (metadata_dir / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: deepseek-agent\nVersion: {release}\n", encoding="ascii"
    )
    (stage / "desktop-version.txt").write_text(release + "\n", encoding="ascii")
    shutil.copyfile(ROOT / "packaging/windows/CareerTask.ico", stage / "icon.ico")
    options = [
        sys.executable,
        "-I",
        "-m",
        "PyInstaller",
        "--onedir",
        "--windowed",
        "--noupx",
        "--name",
        "CareerTask",
        "--paths",
        str(ROOT / "src"),
        "--additional-hooks-dir",
        str(HERE / "hooks"),
        "--add-data",
        "icon.ico:deepseek_agent",
        "--add-data",
        "desktop-version.txt:deepseek_agent",
        "--add-data",
        f"{metadata_dir.name}:{metadata_dir.name}",
        "--add-data",
        f"{ROOT}/src/deepseek_agent/prompts/*.md:deepseek_agent/prompts",
        "--collect-submodules",
        "openai",
        "--recursive-copy-metadata",
        "openai",
    ]
    for module in (
        "tkinter",
        "_tkinter",
        "deepseek_agent.ui",
        "deepseek_agent.web",
        "deepseek_agent.web_app",
        "deepseek_agent.gui_app",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
    ):
        options.extend(["--exclude-module", module])
    for package in ("pypdf", "python-dotenv"):
        options.extend(["--copy-metadata", package])
    subprocess.run([*options, ROOT / "packaging/desktop.py"], cwd=stage, check=True)
    bundle.parent.mkdir(parents=True)
    (stage / "dist/CareerTask").rename(bundle)
    notices = [sys.executable, "-I", ROOT / "packaging/notices.py", bundle, "--check-qt"]
    if jammy_arm:
        notices.append("--jammy-arm64")
    subprocess.run(notices, check=True)


def inspect_bundle(bundle: Path, release: str, arch: str) -> None:
    internal = bundle / "_internal"
    resources = internal / "deepseek_agent"
    for entry in bundle.rglob("*"):
        if entry.is_symlink() and (
            entry.readlink().is_absolute() or not entry.resolve(strict=True).is_relative_to(bundle)
        ):
            raise RuntimeError(f"Non-relocatable bundle link: {entry}")
        if re.match(r"^\.env($|\.)|^_tkinter|^tkinter$|^web$|.*Qt6?WebEngine", entry.name, re.I):
            raise RuntimeError(f"Unexpected bundle entry: {entry}")
        if entry.suffix.lower() in {".sqlite", ".sqlite3", ".log", ".db"}:
            raise RuntimeError(f"Unexpected local data: {entry}")
    check_elf(bundle / "CareerTask", arch)
    if not list(internal.glob("libpython3*.so*")):
        raise RuntimeError("Missing embedded Python runtime")
    for path in (
        bundle / "THIRD-PARTY-NOTICES.txt",
        resources / "icon.ico",
        resources / "prompts/system.md",
        resources / "prompts/career.md",
    ):
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f"Missing package resource: {path}")
    if (resources / "desktop-version.txt").read_text(encoding="ascii").strip() != release:
        raise RuntimeError("Desktop version and package version differ")

    check_qt_plugins(internal, arch)


def check_qt_plugins(internal: Path, arch: str) -> None:
    """Offscreen startup alone misses desktop backends and lazy image decoders."""
    plugins = internal / "PySide6/Qt/plugins"
    platforms = plugins / "platforms"
    images = plugins / "imageformats"
    required = {
        platforms / "libqoffscreen.so",
        platforms / "libqxcb.so",
        images / "libqico.so",
    }
    for plugin in sorted(required.union(platforms.glob("libqwayland*.so"), images.glob("*.so"))):
        check_elf(plugin, arch)
        report = subprocess.check_output(
            ["/usr/bin/ldd", plugin],
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LD_LIBRARY_PATH": str(internal)},
            stderr=subprocess.STDOUT,
            text=True,
        )
        if "not found" in report:
            raise RuntimeError(f"Unresolved desktop plugin dependencies for {plugin}:\n{report}")


def self_check(bundle: Path) -> None:
    # No developer environment, real profile, display server, API key or Python path.
    with tempfile.TemporaryDirectory(prefix="careertask-check-") as home:
        env = {
            "HOME": home,
            "XDG_RUNTIME_DIR": home,
            "TMPDIR": home,
            "LANG": "C.UTF-8",
            "PATH": "/usr/bin:/bin",
            "QT_QPA_PLATFORM": "offscreen",
        }
        subprocess.run(
            [bundle / "CareerTask", "--self-check"], cwd=home, env=env, timeout=120, check=True
        )


def control(release: str, arch: str, size_kib: int, baseline: str = "24.04") -> str:
    depends = runtime_packages(baseline, control_file=True)
    return f"""Package: {PACKAGE}
Version: {release}
Architecture: {arch}
Section: utils
Priority: optional
Maintainer: YufeiWang-cn <YufeiWang-cn@users.noreply.github.com>
Homepage: https://github.com/YufeiWang-cn/career-task-agent
Installed-Size: {size_kib}
Depends: {", ".join(depends)}
Recommends: {", ".join(RECOMMENDS)}, pkexec | policykit-1
Description: CareerTask Agent - career guidance and supervised desktop tasks
 Review resumes, prepare for interviews and run tasks in a selected workspace.
 Includes the Python runtime and Qt desktop interface. Requires a DeepSeek API key.
 .
 职行助手支持简历诊断、面试准备和工作区任务执行。
 内含 Python 和 Qt 桌面界面，需要 DeepSeek API 密钥。
 .
 Upgrades and direct package removal keep your personal settings.
 To clear settings only after successful removal, choose Uninstall options
 at startup or in About. Chats, profiles and workspace files are kept.
 升级和直接移除软件包会保留设置。可从启动设置或“关于”进入“卸载选项”，
 勾选后仅在卸载成功时清除设置。会话、档案和工作区文件始终保留。
"""


def build_deb(stage: Path, release: str, arch: str, baseline: str) -> Path:
    tree = stage / "root"
    freeze(stage, tree / APP, release, jammy_arm=(arch, baseline) == JAMMY_ARM)
    inspect_bundle(tree / APP, release, arch)
    for path in (MENU, ICON):
        (tree / path).parent.mkdir(parents=True)
        shutil.copyfile(HERE / path.name, tree / path)
    subprocess.run(["desktop-file-validate", tree / MENU], check=True)
    size_kib = int(output("du", "-sk", tree).split()[0])
    (tree / "DEBIAN").mkdir(mode=0o755)
    (tree / "DEBIAN/control").write_text(
        control(release, arch, size_kib, baseline), encoding="utf-8"
    )
    deb = stage / package_filename(release, arch, baseline)
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", tree, deb], check=True)
    for field, expected in (("Package", PACKAGE), ("Version", release), ("Architecture", arch)):
        if output("dpkg-deb", "--field", deb, field) != expected:
            raise RuntimeError(f"Unexpected {field} in {deb}")
    return deb


def verify_tree(root: Path, release: str, arch: str) -> None:
    for path in (MENU, ICON):
        if (root / path).read_bytes() != (HERE / path.name).read_bytes():
            raise RuntimeError(f"Invalid application menu resource: {path}")
    inspect_bundle(root / APP, release, arch)
    self_check(root / APP)


def installed() -> str | None:
    query = subprocess.run(
        ["dpkg-query", "-W", "-f=${Version} ${Architecture} ${Status}", PACKAGE],
        capture_output=True,
        text=True,
        env={**os.environ, "LC_ALL": "C"},
    )
    if query.returncode == 1 and "no packages found" in query.stderr:
        return None
    query.check_returncode()
    return query.stdout.strip()


def test_install(deb: Path, release: str, arch: str) -> None:
    check_runner(arch)
    root = Path("/")
    paths = [root / path for path in (APP, MENU, ICON)]
    if installed() is not None or any(os.path.lexists(path) for path in paths):
        raise RuntimeError("Refusing to overwrite an existing installation")
    expected = f"{release} {arch} "
    try:
        subprocess.run(["sudo", "-n", "/usr/bin/dpkg", "--install", deb], check=True)
        if installed() != expected + "install ok installed":
            raise RuntimeError("Unexpected dpkg version, architecture or status")
        verify_tree(root, release, arch)
    finally:
        state = installed()
        if state is not None:
            if not state.startswith(expected):
                raise RuntimeError("Refusing to purge a different installation")
            subprocess.run(["sudo", "-n", "/usr/bin/dpkg", "--purge", PACKAGE], check=True)
    if installed() is not None or any(os.path.lexists(path) for path in paths):
        raise RuntimeError("Package removal was incomplete")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apt-packages", action="store_true", help="Print runner prerequisites")
    mode.add_argument("--arch", choices=ARCHES)
    parser.add_argument("--baseline", choices=BASELINES, default="24.04")
    parser.add_argument("--test-install", action="store_true", help="GitHub-hosted runners only")
    args = parser.parse_args()
    if args.apt_packages:
        print(*TOOLS, *runtime_packages(args.baseline), *RECOMMENDS)
        return
    check_host(args.arch, args.baseline)
    if args.test_install:
        check_runner(args.arch)
    os.umask(0o022)
    release = version()
    destination = ROOT / "dist"
    destination.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="linux-", dir=destination) as folder:
        stage = Path(folder)
        deb = build_deb(stage, release, args.arch, args.baseline)
        extracted = stage / "extracted"
        subprocess.run(["dpkg-deb", "--extract", deb, extracted], check=True)
        verify_tree(extracted, release, args.arch)
        if args.test_install:
            test_install(deb, release, args.arch)
        digest = hashlib.sha256()
        with deb.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        checksum = stage / (deb.name + ".sha256")
        checksum.write_text(f"{digest.hexdigest()}  {deb.name}\n", encoding="ascii")
        deb.replace(destination / deb.name)
        checksum.replace(destination / checksum.name)
        print(f"PASS {deb.name} SHA256 {digest.hexdigest()}")


if __name__ == "__main__":
    main()
