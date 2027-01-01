# 选择职行助手桌面安装包

**简体中文** · [English](desktop-packages.en.md)

[Windows 标准版](windows.md)　·　[源码启动](../README.md#给开发者)　·　[v0.4.2 发布说明](releases/v0.4.2.md)

**v0.4.2 支持简体中文和 English。** 首次设置时在右上角切换，进入 Qt 工作台后在右下角“关于”旁切换。Web 工作台从源码启动。参见[双语使用指南](desktop-zh.md) · [English guide](desktop-en.md)。

## 按系统下载 v0.4.2

**从 v0.4.1 或更早版本升级，请先手动安装一次。** 保存草稿并退出旧版，核对下载文件后直接覆盖安装。以后有新正式版时，可在安装版中使用[一键更新](desktop-zh.md#一键更新)。[回看 v0.4.1 发布说明](releases/v0.4.1.md)。

选择一份与系统和处理器匹配的安装包及同名校验文件。标准版已包含 Python 和 Qt。下表列出构建目标。验收范围见 [Windows 构建说明](windows.md#从源码构建) 和 [Mac 与 Linux 平台说明](desktop-platforms.md#如何验证)。

| 目标系统 | 处理器 | 文件名 | 文件校验 |
| --- | --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD x64 | [CareerTask-Setup-0.4.2.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe.sha256) |
| Windows 11 | ARM64 原生 | [CareerTask-Setup-0.4.2-arm64.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe.sha256) |
| macOS 13 起 | Apple 芯片 | [CareerTask-0.4.2-macos-arm64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg.sha256) |
| macOS 13 起 | Intel | [CareerTask-0.4.2-macos-x86_64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg.sha256) |
| Ubuntu 22.04 / 24.04、Debian 12 / 13 | Intel / AMD x64 | [CareerTask-0.4.2-linux-amd64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb.sha256) |
| Ubuntu 24.04、Debian 13 | ARM64 | [CareerTask-0.4.2-linux-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb.sha256) |
| Ubuntu 22.04、Debian 12 | ARM64 | [CareerTask-0.4.2-linux-jammy-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb.sha256) |

两款 Mac 包均以 macOS 13 为最低目标。Windows 安装包未签名，Mac 版未经 Apple 公证。请先阅读[下载与校验](#下载与校验)。

<details>
<summary>旧版 v0.3.0 中文安装包与窗口示例</summary>

## 按系统下载 v0.3.0

[v0.3.0 发布说明](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) · 查看旧版中文窗口示例　[求职模式](images/desktop-career.png) · [通用模式](images/desktop-general.png)

只需下载与你的电脑匹配的安装包。标准版已包含 Python 和 Qt。

| 系统 | 处理器 | 文件名 |
| --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD 64 位 | [CareerTask-Setup-0.3.0.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) |
| macOS 15 起 | Apple 芯片 | [CareerTask-0.3.0-macos-arm64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) |
| macOS 15 起 | Intel | [CareerTask-0.3.0-macos-x86_64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) |
| Ubuntu 24.04 桌面 | Intel / AMD 64 位 | [CareerTask-0.3.0-linux-amd64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) |
| Ubuntu 24.04 桌面 | ARM64 | [CareerTask-0.3.0-linux-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) |

> **Mac 兼容性更正**　已发布的 v0.3.0 使用 PySide6 6.10.3。核对 Intel 和 Apple 芯片对应的动态库后，发现最低系统要求为 macOS 15。请勿在 macOS 13、14 使用这两个旧安装包。

</details>

### 下载与校验

1. 确认下载来源为 `YufeiWang-cn/career-task-agent` 的 [v0.4.2 发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2)。每个安装包都有同名的 `.sha256` 文本文件。无需下载 GitHub 自动生成的源码压缩包。
2. 用文件校验工具计算安装包的 SHA-256，与发布说明或对应校验文件里的 64 位十六进制值逐字比对。摘要只能核对文件是否一致，不能确认发布者身份。
3. Windows 安装程序未进行代码签名，可能提示“未知发布者”。Mac 版使用本机临时签名，没有 Apple Developer ID 签名或公证，系统可能阻止运行。来源存疑、校验不符或组织策略禁止时请停止安装，不要关闭系统保护。

### 标准版安装与卸载

- **Windows**　在“设置 → 系统 → 关于”核对系统类型和版本。双击 EXE 跟随安装向导选择语言、安装目录和桌面快捷方式。卸载时可从“关于 → 管理安装”进入系统应用列表，在卸载向导中选择是否清除个人设置。详见 [Windows 使用指南](windows.md)。
- **Mac**　在“关于本机”查看芯片，Apple 芯片选 `arm64`，Intel 选 `x86_64`。打开 DMG，把 CareerTask 拖入“应用程序”。卸载时退出应用，将应用程序移到废纸篓。
- **Ubuntu 和 Debian**　在系统信息中查看处理器和系统版本。Ubuntu 可打开“设置 → 系统 → 关于”。Intel 或 AMD 选 `amd64`。ARM64 设备在 Ubuntu 22.04、Debian 12 上选 `jammy-arm64`，在 Ubuntu 24.04、Debian 13 上选 `arm64`。用软件安装器打开 DEB，安装后从应用菜单启动。首次安装可能需要联网获取依赖。在软件管理器中移除 `career-task-agent` 即可卸载。其他 Linux 发行版暂未验证。

**升级与数据**　点“检查更新”查看稳定版本。旧版识别不到对应安装包时，可从[官方发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)手动选择。先保存未发送的内容，备份工作区和个人数据，退出应用后选择匹配当前系统和处理器的新包覆盖安装。卸载标准版默认保留[个人数据和工作区](architecture.md)。Mac 和 Linux 可从已安装应用的启动设置或“关于”打开[卸载选项](desktop-platforms.md#卸载时选择是否清除个人设置)。勾选“清除个人设置”后，应用在确认系统卸载成功时才会清理。直接从 Finder 或软件管理器移除应用会保留设置。Mac 和 Linux 版每次启动都需要填写自己的 DeepSeek API Key。使用模型会将有关内容发送给服务商，可能产生费用。

## 维护者构建

### 候选包验收

[候选安装包验收](../.github/workflows/preview-packages.yml)从 `master_wyf` 手动启动。修改打包脚本或上述构建工作流时，也可用 `ci: 验收候选安装包` 开头的提交触发。本次[七包验收](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980)只在托管运行器的临时检出目录中把版本从 `0.4.1` 改为 `0.4.2`。七个测试包和各自的 SHA-256 在 Actions 保留一天，登录 GitHub 的用户可能下载。该工作流只有读取仓库的权限，不创建标签或发布版本。

验收前先核对[各平台的旧包摘要](../packaging/preview.py)。每份候选包都需从同架构的正式版 `v0.4.1` 升级，核对启动、卸载与用户数据保留。版本变更后，维护者需先更新测试号、正式版基准和摘要。

正式版 `v0.4.1` 不含一键安装功能，首次升级仍需手动安装。Windows 另用当前源码的 Qt 客户端模拟低版本，读取真实安装登记，通过模拟发布信息和下载连接读取候选包。验收脚本核对下载文件、来源标记和启动参数，再用同一台运行器构建的同摘要安装包执行升级。此检查不覆盖系统信任提示。macOS 和 Linux 的应用内更新会将已校验的包交给系统，替换应用或安装 DEB 仍需用户确认。

### 正式版构建

准备正式版本时，默认分支以 `build: 准备发布 v` 开头的提交会触发[发布验收](../.github/workflows/tests.yml)，复用以下构建流程并保留一天附件。核对全部作业与摘要后再推送版本标签。

对于已经验收的候选包，使用以 `build: 发布已验收的 v` 开头的提交。流程会对照[本次验收清单](../packaging/accepted/0.4.2.json)，核实原始构建、程序与打包代码、版本以外的项目配置及全部 14 份附件的 SHA-256。发布前先确认默认分支的常规测试、Docker 集成和原包核对都成功。只有 `v0.4.2` 标签首次推送且指向通过上述检查的默认分支当前提交，才会触发本轮发布。上传草稿后会逐一比对七个安装包及七份 SHA-256 文件，全部匹配才公开。

[Windows 工作流](../.github/workflows/windows-packages.yml) 构建 x64 和 ARM64 两款 EXE，详见 [Windows 构建说明](windows.md#从源码构建)。默认分支修改该工作流、Windows 打包文件或版本检查、下载和安装模块时，也会在独立运行器上验证文件占用保护、覆盖升级、卸载和数据保留。普通推送不保留安装包，也不会发布版本。

[Mac 和 Linux 工作流](../.github/workflows/desktop-packages.yml) 可从默认分支手动启动。两款 Mac、三款 Linux 安装包分别在原生运行器上构建，在临时用户目录里以 Qt 离屏模式运行自检。Mac 会校验、挂载并检查 DMG 内的应用，在临时目录中验证升级和移入废纸篓。Linux 会检查动态库、在 Ubuntu 原生运行器验证安装与图形授权卸载，并在 Ubuntu 和 Debian 容器核对升级与数据保留。离屏检查不覆盖真实显示器、系统安全弹窗或联网模型效果。

默认选择 `all`，只构建和检查。单独选择 `macos` 或 `linux` 时只构建对应平台的安装包，适合在一个平台已经完成后单独修复另一个平台。需要取回文件时再勾选保存附件，GitHub Actions 会保留一天，公开仓库的登录用户也可能下载。工作流只有读取仓库的权限，不创建标签或发布版本。

本地构建请按[分平台依赖与命令](desktop-platforms.md#build-commands)操作。请使用独立的 Python 3.12 环境。Mac 需要 Xcode 命令行工具。两款 Mac 和旧系统适用的 Linux ARM64 安装包分别使用独立的 Qt 依赖清单。

产物位于仓库的 `dist` 目录。运行器和平台要求参见 [GitHub 托管运行器](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)、[Qt 6.10 平台支持表](https://doc.qt.io/qt-6.10/supported-platforms.html)和 [Qt Linux 运行库](https://doc.qt.io/qt-6.10/linux-requirements.html)。

构建前可运行 `python packaging/desktop.py --self-check`，构建后脚本会对包内程序再次执行同一检查。检查包括 SDK 的聊天补全接口、分片工具调用和用量统计，能发现只在首次对话时才加载的依赖缺失。模型响应来自内存，无法据此判断真实密钥、网络或模型服务是否可用。

### Ubuntu 图像插件

Ubuntu 24.04 为 amd64 和 ARM64 提供 [libtiff6](https://packages.ubuntu.com/en/noble/libs/libtiff6)。在 0.2.2 的两份 DEB 中，[Qt 的可选 TIFF 插件](https://doc.qt.io/qt-6/qtimageformats-index.html)依赖不同。以下记录 v0.3.0 在 Ubuntu 24.04 上的处理方式。v0.4.2 分别按平台构建，检查结果以对应的运行记录为准。

| 处理器 | 原插件需要的库 | 新构建的处理 |
| --- | --- | --- |
| Intel / AMD 64 位 | `libtiff.so.5` | 跳过依赖旧版库的 TIFF 插件，无需另外安装旧版库。 |
| ARM 64 位 | `libtiff.so.6` | 保留兼容的 TIFF 插件，检查它依赖的库能否加载。 |

应用图标使用 ICO。构建脚本要求 ICO 插件存在，并逐个检查随包图像插件的架构和动态库。若日志显示 `not found`，先根据报错中的插件路径和库名核对目标系统的依赖。不要把不同主版本的动态库互相改名或创建替代链接。

在装好项目开发依赖的 Windows、macOS 或 Linux 环境中，可用以下命令离线检查打包规则。它使用模拟的依赖报告，不安装 DEB。真实的动态库解析和安装检查需要在对应架构的 Ubuntu 上完成。

```bash
python -I packaging/linux/test_build.py
```
