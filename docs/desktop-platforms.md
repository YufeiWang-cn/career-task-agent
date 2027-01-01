# macOS 与 Linux 安装包

[English](#macos-and-linux-packages) · [返回首页](../README.md) · [下载 v0.4.2](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2) · [发布说明](releases/v0.4.2.md)

## 先选对安装包

**下表列出 v0.4.2 的构建目标。** 下载[安装包和同名 SHA-256](../README.md#下载-v042)，在首次设置右上角或 Qt 工作台右下角“关于”旁切换简体中文和 English。[旧版 v0.3.0](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) 提供两款 Mac 磁盘映像和两款 Ubuntu 24.04 软件包。旧版 Linux 包都要求 glibc 2.39。Ubuntu 22.04 和 Debian 12 请使用 v0.4.2 的 `amd64` 或 `jammy-arm64` 包。即使版本号相同，也要按工作流的提交号和同批 SHA-256 区分新旧文件。

| 系统 | 处理器 | 文件名后缀 | 构建条件 |
|---|---|---|---|
| macOS 13 及以上 | Apple 芯片 | `-macos-arm64.dmg` | macOS 26 ARM64 原生构建，Qt 6.8.0 |
| macOS 13 及以上 | Intel | `-macos-x86_64.dmg` | macOS 15 Intel 原生构建，Qt 6.8.0 |
| Ubuntu 22.04、24.04 或 Debian 12、13 | Intel / AMD 64 位 | `-linux-amd64.deb` | glibc 2.35 及以上 |
| Ubuntu 24.04 或 Debian 13 | ARM64 | `-linux-arm64.deb` | glibc 2.39 及以上 |
| Ubuntu 22.04 或 Debian 12 | ARM64 | `-linux-jammy-arm64.deb` | glibc 2.35 及以上，单独使用 Qt 6.8.0 |

Mac 构建固定使用 PySide6 与 shiboken6 6.8.0.2。6.10.3 的官方安装文件标注 macOS 13，但其中部分原生库在 Intel 和 Apple 芯片上均要求 macOS 15。请勿据此表推断已发布 v0.3.0 在 macOS 13 或 14 上可用。

### 安装、升级和卸载

从 v0.4.1 或更早版本升级时，请先手动安装 v0.4.2。以后有新的正式版时，可在安装版中使用[检查更新 → 一键更新](desktop-zh.md#一键更新)。应用会下载并校验安装包。Mac 上仍需拖到“应用程序”并确认替换，Linux 上仍需在系统安装器确认并按提示授权。

- **Mac** 打开磁盘映像，将应用拖到“应用程序”。升级前退出并替换原应用。卸载时将应用移至废纸篓。配置、档案和会话保留在 `~/Library/Application Support/CareerTask`。本地临时签名未经 Apple 公证，首次打开可能遇到系统提示。
- **Linux** 用系统软件安装器打开 DEB。升级前请退出应用，安装同架构的新包。卸载时从系统软件管理器移除“职行助手”。设置、档案和会话默认保留在 `~/.local/share/career-task-agent`。使用绝对路径的 `XDG_DATA_HOME` 时，数据位于该目录下的 `career-task-agent`。
- 用户选择的工作区独立于程序目录。升级前请备份数据目录及工作区。换电脑或切换系统前请分别备份两处。

### 卸载时选择是否清除个人设置

以下选项适用于 v0.4.2 标准安装包，旧版 v0.3.0 尚未提供。直接通过 Finder 或系统软件管理器卸载会保留设置。

1. 关闭其他职行助手窗口。打开已安装的应用，在**启动设置**选择**卸载选项**，无需输入密钥。已在工作台时，等任务结束后打开**关于 → 卸载选项**。
2. **清除个人设置**默认不勾选。选择后，点击**退出并卸载**。若提示有未发送的草稿，请先确认是否退出。
3. Mac 会请求系统把当前应用移到废纸篓。请从系统或个人“应用程序”目录里的 `CareerTask.app` 启动，磁盘映像里的副本不显示此入口。Linux 会请求系统授权移除 `career-task-agent`，需要 `pkexec`、桌面授权服务和 `dpkg`。

只有勾选且系统卸载成功、原程序已移除时，才清除当前用户的 `settings.json` 和 `language.txt`，包括模式、工作区路径、开发者设置和语言偏好。源码版共用这些设置，Web 工作台的语言偏好也会重置。Mac 和 Linux 不保存 API 密钥。取消、拒绝授权、结果无法确认或直接升级都不会触发清理。若卸载时设置已被修改，应用会保留变更并提示核对。

会话、档案、用量记录、日志和工作区文件始终保留。重装后选择原工作区和模式即可继续查看原有会话。

### 如何验证

[手动构建工作流](../.github/workflows/desktop-packages.yml) 从 `master_wyf` 运行。`platform` 可选 `macos`、`linux` 或 `all`。仅当 `save_packages=true` 时，成功任务才将包和 SHA-256 保存到 Actions 一天。该操作不会更新 Releases。

- **Mac** 核对磁盘映像、签名完整性、中英文应用名称、安装说明和资源，逐个检查包内 Mach-O 的目标架构及最低系统版本，再从挂载的映像离屏启动。[v0.4.2 验收](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980)在两个架构的临时用户目录中分别从 v0.3.0 和 v0.4.1 升级，核对升级前后的示例数据。卸载检查覆盖取消、版本不符、系统废纸篓及按选择保留或清理设置。macOS 13 仍需在对应系统实机上核实首次启动、窗口和系统权限。
- **Linux** 在原生运行器安装、启动和卸载，再在匹配架构的 Ubuntu 与 Debian 容器里用临时用户检查升级、离屏启动、桌面插件依赖及卸载。升级和系统卸载后分别比对模拟设置、语言偏好、用量记录、会话、档案文件与简历的 SHA-256。另在 Ubuntu 原生运行器通过虚拟显示和临时账户检查图形授权，覆盖授权服务不可用、取消、保留或清除设置。流程使用示例数据，真实数据库迁移、不同桌面环境和联网服务仍需单独验证。
- **升级基线** v0.4.2 在上表的四个 Ubuntu 和 Debian 版本中都验证了 x64 与 ARM64 从同架构正式版 v0.4.1 升级。Ubuntu 24.04 与 Debian 13 还验证了从 v0.3.0 升级。旧包均核对 SHA-256。Ubuntu 22.04 与 Debian 12 不支持 v0.3.0，额外使用本次构建的测试副本模拟较低版本。模拟同版本升级时只调低副本的 Debian 版本字段。

### 在原生机器复现构建

使用与目标架构一致的 Python 3.12，在仓库根目录创建独立虚拟环境并激活。Linux 选 Ubuntu 22.04 构建 amd64 或 jammy-arm64，用 Ubuntu 24.04 构建标准 arm64。Linux 先用下方命令列出的包名准备系统依赖，按实际情况替换 `22.04`。

```bash
python -I packaging/linux/build.py --apt-packages --baseline 22.04
```

不同系统应分别创建虚拟环境。参见下方的[依赖与构建命令](#build-commands)。

## macOS and Linux packages

The table lists **v0.4.2 build targets**. [Download your installer and SHA-256 file](../README.en.md#download-v042). Switch languages at the top right of setup or next to About at the bottom right of the Qt workspace. See the [release notes](releases/v0.4.2.md) for the scope of testing. The older [v0.3.0 release](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) includes two Mac images and two Ubuntu 24.04 packages. Both older Linux packages require glibc 2.39. For Ubuntu 22.04 or Debian 12, choose the v0.4.2 `amd64` or `jammy-arm64` package. Check the workflow commit and matching SHA-256 even when filenames and versions match.

| Operating system | CPU | Filename suffix | Build target |
|---|---|---|---|
| macOS 13 or later | Apple silicon | `-macos-arm64.dmg` | Native macOS 26 ARM64 runner, Qt 6.8.0 |
| macOS 13 or later | Intel | `-macos-x86_64.dmg` | Native macOS 15 Intel runner, Qt 6.8.0 |
| Ubuntu 22.04 / 24.04 or Debian 12 / 13 | Intel / AMD x64 | `-linux-amd64.deb` | glibc 2.35 or later |
| Ubuntu 24.04 or Debian 13 | ARM64 | `-linux-arm64.deb` | glibc 2.39 or later |
| Ubuntu 22.04 or Debian 12 | ARM64 | `-linux-jammy-arm64.deb` | glibc 2.35 or later, dedicated Qt 6.8.0 build |

Mac builds pin PySide6 and shiboken6 to 6.8.0.2. The official 6.10.3 wheels advertise macOS 13, yet some native libraries require macOS 15 on both Intel and Apple silicon. The table does not establish that the published v0.3.0 packages work on macOS 13 or 14.

### Install, upgrade and remove

If you use v0.4.1 or earlier, install v0.4.2 manually once. For the next stable release, choose [Check for updates → Update now](desktop-en.md#update-now) in the installed app. CareerTask downloads and verifies the installer. On Mac, drag the app into Applications and confirm replacement. On Linux, confirm the upgrade in the software installer and authorize it when prompted.

- **Mac** Open the disk image and drag the app into Applications. Quit before replacing the app or moving it to the Trash. Settings, profiles and conversations remain in `~/Library/Application Support/CareerTask`. The app carries an ad-hoc signature and lacks Apple notarization. macOS may display a warning at first launch.
- **Linux** Open the DEB in the system software installer. Quit the app before upgrading with the new package for your architecture. Remove CareerTask Agent through the software manager. Your data stays in `~/.local/share/career-task-agent` or in `$XDG_DATA_HOME/career-task-agent` when the variable contains an absolute path.
- Back up that data folder and your separate workspace before an upgrade or a move to another device.

### Optional settings cleanup during uninstall

This option is available in the standard v0.4.2 packages. The published v0.3.0 packages do not include it. Removing the app directly in Finder or a software manager keeps your settings.

1. Close other CareerTask windows. Open **Uninstall options** on the startup screen without entering an API key. From the workspace, wait for the current task to finish and choose **About → Uninstall options**.
2. **Clear personal settings** is unchecked by default. Choose whether to clear them, then select **Quit and uninstall**. Review any unsent drafts before confirming that you want to quit.
3. On Mac, launch `CareerTask.app` from the system or your personal Applications folder. The app asks macOS to move that copy to the Trash. The option is unavailable on the disk image. Linux requests system authorization to remove `career-task-agent` using `pkexec`, a desktop authentication agent and `dpkg`.

If you opted in, the app removes only your `settings.json` and `language.txt` after the system reports success and the original program is gone. This resets the mode, workspace path, developer preferences and language. The source version shares these settings. The Web workspace shares the same language preference. Mac and Linux do not save API keys. Cancelling, denying authorization, an unverified result or an upgrade leaves settings intact. If settings change during removal, the app keeps them and asks you to check them.

Chats, profiles, usage history, logs and workspace files remain. After reinstalling, select your original workspace and mode to see your chats.

### Verification

Run the [manual workflow](../.github/workflows/desktop-packages.yml) on `master_wyf`. Select `macos`, `linux` or `all` for `platform`. With `save_packages=true`, passing jobs retain packages and checksums for one day in Actions. Releases stay unchanged.

- **Mac** The workflow checks the mounted image, signature integrity, localized names, bilingual instructions and resources. It checks every Mach-O deployment target and CPU slice for the requested architecture and launches an offscreen probe. The [v0.4.2 checks](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980) verified that sample data survived upgrades from both v0.3.0 and v0.4.1 on each architecture in a temporary home directory. Uninstall checks cover cancellation, version mismatch, the system Trash and both settings choices. First launch, windows and permissions on macOS 13 still require testing on that OS.
- **Linux** The native runner installs, launches and removes the package. Architecture-matched Ubuntu and Debian containers check upgrades, offscreen startup, desktop plugin dependencies and removal. The SHA-256 checks cover sample settings, language preferences, usage history, sessions, profiles and résumés after both an upgrade and package removal. A temporary account and virtual display on the Ubuntu runner exercise graphical authorization, including an unavailable service, cancellation and both settings choices. Actual database migration, other desktop environments and online services require separate checks.
- **Upgrade baselines** The v0.4.2 checks covered upgrades from the matching v0.4.1 release on both architectures for all four Ubuntu and Debian versions. Ubuntu 24.04 and Debian 13 also tested upgrades from v0.3.0. Each older package was verified against its SHA-256 checksum. Ubuntu 22.04 and Debian 12 cannot run the v0.3.0 build, so their additional checks used a copy of the current package with only its Debian version field lowered.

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
