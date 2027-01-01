# macOS 与 Linux 安装包

[English](#macos-and-linux-packages) · [返回首页](../README.md) · [已发布的 v0.3.0](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)

## 先选对安装包

**下表对应当前源码的构建目标。** 已发布的 v0.3.0 提供两款 Mac 磁盘映像和两款 Ubuntu 24.04 软件包。旧版 Linux 包都要求 glibc 2.39。Ubuntu 22.04、Debian 12 和新的 ARM64 兼容包取决于新构建。即使版本号相同，也要按工作流的提交号和同批 SHA-256 区分新旧文件。

| 系统 | 处理器 | 文件名后缀 | 构建条件 |
|---|---|---|---|
| macOS 13 及以上 | Apple 芯片 | `-macos-arm64.dmg` | macOS 26 ARM64 原生构建，Qt 6.8.0 |
| macOS 13 及以上 | Intel | `-macos-x86_64.dmg` | macOS 15 Intel 原生构建，Qt 6.8.0 |
| Ubuntu 22.04、24.04 或 Debian 12、13 | Intel / AMD 64 位 | `-linux-amd64.deb` | glibc 2.35 及以上 |
| Ubuntu 24.04 或 Debian 13 | ARM64 | `-linux-arm64.deb` | glibc 2.39 及以上 |
| Ubuntu 22.04 或 Debian 12 | ARM64 | `-linux-jammy-arm64.deb` | glibc 2.35 及以上，单独使用 Qt 6.8.0 |

Mac 构建固定使用 PySide6 与 shiboken6 6.8.0.2。6.10.3 的官方安装文件标注 macOS 13，但其中部分原生库在 Intel 和 Apple 芯片上均要求 macOS 15。请勿据此表推断已发布 v0.3.0 在 macOS 13 或 14 上可用。

### 安装、升级和卸载

- **Mac** 打开磁盘映像，将应用拖到“应用程序”。升级前退出并替换原应用。卸载时将应用移至废纸篓。配置、档案和会话保留在 `~/Library/Application Support/CareerTask`。本地临时签名未经 Apple 公证，首次打开可能遇到系统提示。
- **Linux** 用系统软件安装器打开 DEB。升级前请退出应用，安装同架构的新包。卸载时从系统软件管理器移除“职行助手”。设置、档案和会话默认保留在 `~/.local/share/career-task-agent`。使用绝对路径的 `XDG_DATA_HOME` 时，数据位于该目录下的 `career-task-agent`。
- 用户选择的工作区独立于程序目录。升级前请备份数据目录及工作区。换电脑或切换系统前请分别备份两处。

### 如何验证

[手动构建工作流](../.github/workflows/desktop-packages.yml) 从 `master_wyf` 运行。`platform` 可选 `macos`、`linux` 或 `all`。仅当 `save_packages=true` 时，成功任务才将包和 SHA-256 保存到 Actions 一天。该操作不会更新 Releases。

- **Mac** 核对磁盘映像、签名完整性、中英文应用名称、安装说明和资源，逐个检查包内 Mach-O 的目标架构及最低系统版本，再从挂载的映像离屏启动。macOS 13 仍需在对应系统实机上核实首次启动、窗口和系统权限。
- **Linux** 在原生运行器安装、启动和卸载，再在匹配架构的 Ubuntu 与 Debian 容器里用临时用户检查升级、离屏启动、桌面插件依赖及卸载。升级和卸载后分别比对模拟设置、会话、档案文件与简历的 SHA-256。该流程不会打开个人资料，也不验证真实数据库迁移、图形桌面或联网服务。
- **升级基线** Ubuntu 24.04 与 Debian 13 使用按 SHA-256 核验的 v0.3.0 软件包。若候选版本相同，仅调低测试副本的 Debian 版本字段以触发升级。Ubuntu 22.04 与 Debian 12 没有兼容的旧发行包，用本轮候选包生成低版本测试副本。

### 在原生机器复现构建

使用与目标架构一致的 Python 3.12，在仓库根目录创建独立虚拟环境并激活。Linux 选 Ubuntu 22.04 构建 amd64 或 jammy-arm64，用 Ubuntu 24.04 构建标准 arm64。Linux 先用下方命令列出的包名准备系统依赖，按实际情况替换 `22.04`。

```bash
python -I packaging/linux/build.py --apt-packages --baseline 22.04
```

不同系统应分别创建虚拟环境。参见下方的[依赖与构建命令](#build-commands)。

## macOS and Linux packages

The table below describes the **current source tree**. The public [v0.3.0 release](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) includes two Mac images and two Ubuntu 24.04 packages. Both published Linux packages require glibc 2.39. Ubuntu 22.04 and Debian 12 need a newer build. Check the workflow commit and matching SHA-256 even when filenames and versions match.

| Operating system | CPU | Filename suffix | Build target |
|---|---|---|---|
| macOS 13 or later | Apple silicon | `-macos-arm64.dmg` | Native macOS 26 ARM64 runner, Qt 6.8.0 |
| macOS 13 or later | Intel | `-macos-x86_64.dmg` | Native macOS 15 Intel runner, Qt 6.8.0 |
| Ubuntu 22.04 / 24.04 or Debian 12 / 13 | Intel / AMD x64 | `-linux-amd64.deb` | glibc 2.35 or later |
| Ubuntu 24.04 or Debian 13 | ARM64 | `-linux-arm64.deb` | glibc 2.39 or later |
| Ubuntu 22.04 or Debian 12 | ARM64 | `-linux-jammy-arm64.deb` | glibc 2.35 or later, dedicated Qt 6.8.0 build |

Mac builds pin PySide6 and shiboken6 to 6.8.0.2. The official 6.10.3 wheels advertise macOS 13, yet some native libraries require macOS 15 on both Intel and Apple silicon. The table does not establish that the published v0.3.0 packages work on macOS 13 or 14.

### Install, upgrade and remove

- **Mac** Open the disk image and drag the app into Applications. Quit before replacing the app or moving it to the Trash. Settings, profiles and conversations remain in `~/Library/Application Support/CareerTask`. The app carries an ad-hoc signature and lacks Apple notarization. macOS may display a warning at first launch.
- **Linux** Open the DEB in the system software installer. Quit the app before upgrading with the new package for your architecture. Remove CareerTask Agent through the software manager. Your data stays in `~/.local/share/career-task-agent` or in `$XDG_DATA_HOME/career-task-agent` when the variable contains an absolute path.
- Back up that data folder and your separate workspace before an upgrade or a move to another device.

### Verification

Run the [manual workflow](../.github/workflows/desktop-packages.yml) on `master_wyf`. Select `macos`, `linux` or `all` for `platform`. With `save_packages=true`, passing jobs retain packages and checksums for one day in Actions. Releases stay unchanged.

- **Mac** The workflow checks the mounted image, signature integrity, localized names, bilingual instructions and resources. It checks every Mach-O deployment target and CPU slice for the requested architecture and launches an offscreen probe. First launch, windows and permissions on macOS 13 still require testing on that OS.
- **Linux** The native runner installs, launches and removes the package. Architecture-matched Ubuntu and Debian containers check upgrades, offscreen startup, desktop plugin dependencies and removal. Synthetic settings, session, profile and resume files must retain their SHA-256 digests after upgrade and removal. Actual database migration, graphical sessions and online services require separate checks.
- Ubuntu 24.04 and Debian 13 use the published v0.3.0 binary after checksum verification. For a same-version rebuild, only the Debian version field of the test copy is lowered. Ubuntu 22.04 and Debian 12 use an earlier-version fixture generated from the candidate because no compatible release exists.

### Reproduce a native build

Activate a fresh Python 3.12 virtual environment at the repository root. Match the CPU to the requested target. For Linux, install the packages listed by `python -I packaging/linux/build.py --apt-packages --baseline 22.04`, substituting `24.04` for standard ARM64. Choose one set of dependencies and one build command below. Use separate virtual environments for standard and Jammy ARM64 builds.

### Build commands

**macOS 两种架构 / Both Mac architectures**

```bash
python -m pip install . 'pyinstaller==6.22.3' packaging pillow
python -m pip install --only-binary=:all: --require-hashes -r packaging/macos/macos13.txt
```

**标准 Linux 依赖 / Standard Linux dependencies**

```bash
python -m pip install '.[desktop]' 'pyinstaller==6.22.3' packaging pillow
```

**仅 Ubuntu 22.04 ARM64 / Ubuntu 22.04 ARM64 only**

```bash
python -m pip install . 'pyinstaller==6.22.3' packaging pillow
python -m pip install --only-binary=:all: --require-hashes -r packaging/linux/jammy-arm64.txt
```

**按系统选择一行 / Choose one command for the build host**

```bash
MACOSX_DEPLOYMENT_TARGET=13.0 python -I packaging/macos/build.py --arch arm64
MACOSX_DEPLOYMENT_TARGET=13.0 python -I packaging/macos/build.py --arch x86_64
python -I packaging/linux/build.py --arch amd64 --baseline 22.04
python -I packaging/linux/build.py --arch arm64 --baseline 24.04
python -I packaging/linux/build.py --arch arm64 --baseline 22.04
```

输出目录为 `dist/`。安装与卸载自动测试仅限 GitHub 托管运行器。

Packages and SHA-256 files appear under `dist/`. Automated installation and removal are restricted to GitHub-hosted runners.
