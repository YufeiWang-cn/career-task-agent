# 选择职行助手桌面安装包

[Windows 标准版](windows.md)　·　[源码启动](../README.md#给开发者)　·　[v0.3.0 发布说明](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)

## 按系统下载 v0.3.0

只需下载与你的电脑匹配的安装包。标准版已包含 Python 和 Qt。Windows 7 实验性兼容版独立安装，功能和数据保存方式见[兼容版说明](#windows-7-实验性兼容版)。

| 系统 | 处理器 | 文件名 |
| --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD 64 位 | [CareerTask-Setup-0.3.0.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) |
| macOS 15 起 | Apple 芯片 | [CareerTask-0.3.0-macos-arm64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) |
| macOS 15 起 | Intel | [CareerTask-0.3.0-macos-x86_64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) |
| Ubuntu 24.04 桌面 | Intel / AMD 64 位 | [CareerTask-0.3.0-linux-amd64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) |
| Ubuntu 24.04 桌面 | ARM64 | [CareerTask-0.3.0-linux-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) |
| Windows 7 SP1 起 · **实验性兼容版** | x86 / x64 | [CareerTask-Legacy-Setup-0.3.0.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Legacy-Setup-0.3.0.exe) |

> **Mac 兼容性更正**　已发布的 v0.3.0 使用 PySide6 6.10.3。核对 Intel 和 Apple 芯片对应的动态库后，发现最低系统要求为 macOS 15。请勿在 macOS 13、14 使用这两个旧安装包。

### 下载与校验

1. 确认下载来源为 `YufeiWang-cn/career-task-agent` 的 [v0.3.0 发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)。每个安装包都有同名的 `.sha256` 文本文件。无需下载 GitHub 自动生成的源码压缩包。
2. 用文件校验工具计算安装包的 SHA-256，与发布说明或对应校验文件里的 64 位十六进制值逐字比对。摘要只能核对文件是否一致，不能确认发布者身份。
3. 两个 Windows 安装程序均未进行代码签名，可能提示“未知发布者”。Mac 版使用本机临时签名，没有 Apple Developer ID 签名或公证，系统可能阻止运行。来源存疑、校验不符或组织策略禁止时请停止安装，不要关闭系统保护。

### 标准版安装与卸载

- **Windows**　在“设置 → 系统 → 关于”核对系统类型和版本。双击 EXE 跟随安装向导。卸载时可从“关于 → 管理安装”进入系统应用列表。详见 [Windows 使用指南](windows.md)。
- **Mac**　在“关于本机”查看芯片，Apple 芯片选 `arm64`，Intel 选 `x86_64`。打开 DMG，把 CareerTask 拖入“应用程序”。卸载时退出应用，将应用程序移到废纸篓。
- **Ubuntu**　在“设置 → 系统 → 关于”查看处理器。Intel 或 AMD 选 `amd64`，64 位 ARM 选 `arm64`。用软件安装器打开 DEB，安装后从应用菜单启动。首次安装可能需要联网获取依赖。在软件管理器中移除 `career-task-agent` 即可卸载。其他 Linux 发行版暂未验证。

**升级与数据**　点“检查更新”查看稳定版本。旧版识别不到对应安装包时，可从[官方发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)手动选择。保存未发送的内容并退出应用，使用相同平台和架构的新包覆盖安装。卸载标准版会保留[个人数据和工作区](architecture.md)。Mac 和 Ubuntu 版每次启动都需要填写自己的 DeepSeek API Key。使用模型会将有关内容发送给服务商，可能产生费用。

### Windows 7 实验性兼容版

目标为 Windows 7 SP1 及以上的 32 位和 64 位系统，需要 [Microsoft .NET Framework 4.8](https://dotnet.microsoft.com/en-us/download/dotnet-framework/net48)。安装、升级和卸载在 Windows 10 上验证，**未在 Windows 7 实机验证**。旧系统的网络协议、根证书或安全策略可能影响联网。请勿在不受信任的设备上输入密钥或敏感信息。

- 双击 `CareerTask-Legacy-Setup-0.3.0.exe` 安装，在开始菜单打开“职行助手兼容版 CareerTask Legacy”。只能用兼容版安装包升级，不能与标准版互相覆盖。
- 支持求职和通用文本对话。可粘贴脱敏后的简历文字和岗位要求。没有文件工具、PDF 或 DOCX 导入、求职档案和报告管理。
- 切换模式时，侧栏会标出另一种模式的草稿。按 F11 切换全屏阅读，按 Esc 返回。**退出将清除本次密钥、对话和草稿**，请先复制需要保留的内容。
- 从兼容版 v0.2.2 升级时，先退出旧版，再选择原安装目录安装。卸载时退出应用，进入“控制面板 → 程序和功能”，选择“职行助手兼容版 CareerTask Legacy”。卸载兼容版不会移除标准版。

## 构建 Windows 7 实验性兼容版

在 64 位 Windows 上使用 Windows PowerShell 5.1 和 .NET Framework 4.8。检出整个仓库即可构建，[兼容版源码](../apps/windows-legacy/)不依赖 Python、Qt、Visual Studio 或其他本机项目。

在仓库根目录运行以下命令，分别编译并检查 AnyCPU、x86 和 x64。

```powershell
.\packaging\windows-legacy\build.ps1 -CheckPlatforms
```

[离线自检](../apps/windows-legacy/Checks.cs)在内存中加载 WPF 控件，用模拟响应检查模式切换、草稿、全屏阅读、取消、异常和更新判断。无需 API Key，不启动实际工作窗口。每次构建会创建独立的 `build\windows-legacy-<标识>\` 目录，控制台会输出路径。直接运行其中的 `CareerTaskLegacy.exe` 可打开兼容版。单独检查通用程序可用 `-SelfCheck`，加 `-Snapshot` 可在构建目录生成示例截图。

制作安装包还需 Inno Setup 6。把下方编译器路径换成本机实际位置。

```powershell
.\packaging\windows-legacy\build.ps1 -CheckPlatforms -ISCC "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
```

[构建脚本](../packaging/windows-legacy/build.ps1)从 `pyproject.toml` 读取版本号，复用标准版图标。[安装脚本](../packaging/windows-legacy/installer.iss)只打包 AnyCPU 程序。安装包 `CareerTask-Legacy-Setup-<版本>.exe` 和同名 `.sha256` 文件在本次构建目录内，脚本不会安装、签名或发布它们。

[持续集成](../.github/workflows/tests.yml)在 Windows 运行器上执行三种目标的离线自检。它不运行安装向导，也不能代替 Windows 7 SP1 实机验收。

## 维护者构建

[桌面安装包工作流](../.github/workflows/desktop-packages.yml) 从默认分支手动启动。四个原生运行器分别打包，在临时用户目录里以 Qt 离屏模式运行自检。Mac 会校验、挂载并检查 DMG 内的应用。Ubuntu 会解包、检查动态库，并在托管环境中实际安装和卸载。离屏检查不覆盖真实显示器、系统安全弹窗或联网模型效果。

默认选择 `all`，只构建和检查。单独选择 `macos` 或 `linux` 时只运行该平台的两种架构，适合在一个平台已经完成后单独修复另一个平台。需要取回文件时再勾选保存附件，GitHub Actions 会保留一天，公开仓库的登录用户也可能下载。工作流只有读取仓库的权限，不创建标签或发布版本。

在目标机器本地构建时，使用 Python 3.12 独立环境，在仓库根目录安装依赖。

```bash
python -m pip install '.[desktop]' pyinstaller==6.22.3 pillow packaging
```

Mac 需要 Xcode 命令行工具。Apple 芯片运行下列命令，Intel 机器将 `arm64` 换为 `x86_64`。

```bash
python -I packaging/macos/build.py --arch arm64
```

Ubuntu 24.04 先查看并安装列出的系统依赖，再以普通用户构建。ARM64 机器将 `amd64` 换为 `arm64`。

```bash
python -I packaging/linux/build.py --apt-packages
python -I packaging/linux/build.py --arch amd64
```

产物位于仓库的 `dist` 目录。运行器和平台要求参见 [GitHub 托管运行器](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)、[Qt 6.10 平台支持表](https://doc.qt.io/qt-6.10/supported-platforms.html)和 [Qt Linux 运行库](https://doc.qt.io/qt-6.10/linux-requirements.html)。

构建前可运行 `python packaging/desktop.py --self-check`，构建后脚本会对包内程序再次执行同一检查。检查包括 SDK 的聊天补全接口、分片工具调用和用量统计，能发现只在首次对话时才加载的依赖缺失。模型响应来自内存，无法据此判断真实密钥、网络或模型服务是否可用。

### Ubuntu 图像插件

Ubuntu 24.04 为 amd64 和 ARM64 提供 [libtiff6](https://packages.ubuntu.com/en/noble/libs/libtiff6)。在 0.2.2 的两份 DEB 中，[Qt 的可选 TIFF 插件](https://doc.qt.io/qt-6/qtimageformats-index.html)依赖不同。v0.3.0 按下表处理。

| 处理器 | 原插件需要的库 | 新构建的处理 |
| --- | --- | --- |
| Intel / AMD 64 位 | `libtiff.so.5` | 跳过依赖旧版库的 TIFF 插件，无需另外安装旧版库。 |
| ARM 64 位 | `libtiff.so.6` | 保留兼容的 TIFF 插件，检查它依赖的库能否加载。 |

应用图标使用 ICO。构建脚本要求 ICO 插件存在，并逐个检查随包图像插件的架构和动态库。若日志显示 `not found`，先根据报错中的插件路径和库名核对目标系统的依赖。不要把不同主版本的动态库互相改名或创建替代链接。

在装好项目开发依赖的 Windows、macOS 或 Linux 环境中，可用以下命令离线检查打包规则。它使用模拟的依赖报告，不安装 DEB。真实的动态库解析和安装检查需要在对应架构的 Ubuntu 上完成。

```bash
python -I packaging/linux/test_build.py
```
