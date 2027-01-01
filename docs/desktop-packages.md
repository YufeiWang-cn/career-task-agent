# 选择职行助手桌面安装包

[Windows 标准版](windows.md)　·　[源码启动](../README.md#给开发者)　·　[v0.3.0 发布说明](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)

**想切换简体中文和 English？** 请使用[双语源码版或预览构建](desktop-zh.md) · [English guide](desktop-en.md)。下方正式版没有语言切换。

## 按系统下载 v0.3.0

查看已发布中文版的窗口示例　[求职模式](images/desktop-career.png) · [通用模式](images/desktop-general.png)

只需下载与你的电脑匹配的安装包。标准版已包含 Python 和 Qt。

| 系统 | 处理器 | 文件名 |
| --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD 64 位 | [CareerTask-Setup-0.3.0.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) |
| macOS 15 起 | Apple 芯片 | [CareerTask-0.3.0-macos-arm64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) |
| macOS 15 起 | Intel | [CareerTask-0.3.0-macos-x86_64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) |
| Ubuntu 24.04 桌面 | Intel / AMD 64 位 | [CareerTask-0.3.0-linux-amd64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) |
| Ubuntu 24.04 桌面 | ARM64 | [CareerTask-0.3.0-linux-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) |

> **Mac 兼容性更正**　已发布的 v0.3.0 使用 PySide6 6.10.3。核对 Intel 和 Apple 芯片对应的动态库后，发现最低系统要求为 macOS 15。请勿在 macOS 13、14 使用这两个旧安装包。

### 下载与校验

1. 确认下载来源为 `YufeiWang-cn/career-task-agent` 的 [v0.3.0 发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)。每个安装包都有同名的 `.sha256` 文本文件。无需下载 GitHub 自动生成的源码压缩包。
2. 用文件校验工具计算安装包的 SHA-256，与发布说明或对应校验文件里的 64 位十六进制值逐字比对。摘要只能核对文件是否一致，不能确认发布者身份。
3. Windows 安装程序未进行代码签名，可能提示“未知发布者”。Mac 版使用本机临时签名，没有 Apple Developer ID 签名或公证，系统可能阻止运行。来源存疑、校验不符或组织策略禁止时请停止安装，不要关闭系统保护。

### 标准版安装与卸载

- **Windows**　在“设置 → 系统 → 关于”核对系统类型和版本。双击 EXE 跟随安装向导。卸载时可从“关于 → 管理安装”进入系统应用列表。详见 [Windows 使用指南](windows.md)。
- **Mac**　在“关于本机”查看芯片，Apple 芯片选 `arm64`，Intel 选 `x86_64`。打开 DMG，把 CareerTask 拖入“应用程序”。卸载时退出应用，将应用程序移到废纸篓。
- **Ubuntu**　在“设置 → 系统 → 关于”查看处理器。Intel 或 AMD 选 `amd64`，64 位 ARM 选 `arm64`。用软件安装器打开 DEB，安装后从应用菜单启动。首次安装可能需要联网获取依赖。在软件管理器中移除 `career-task-agent` 即可卸载。其他 Linux 发行版暂未验证。

**升级与数据**　点“检查更新”查看稳定版本。旧版识别不到对应安装包时，可从[官方发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)手动选择。保存未发送的内容并退出应用，使用相同平台和架构的新包覆盖安装。卸载标准版会保留[个人数据和工作区](architecture.md)。Mac 和 Ubuntu 版每次启动都需要填写自己的 DeepSeek API Key。使用模型会将有关内容发送给服务商，可能产生费用。

## 维护者构建

[桌面安装包工作流](../.github/workflows/desktop-packages.yml) 从默认分支手动启动。两款 Mac、三款 Linux 安装包分别在原生运行器上构建，在临时用户目录里以 Qt 离屏模式运行自检。Mac 会校验、挂载并检查 DMG 内的应用。Ubuntu 会解包、检查动态库，并在托管环境中实际安装和卸载。离屏检查不覆盖真实显示器、系统安全弹窗或联网模型效果。

默认选择 `all`，只构建和检查。单独选择 `macos` 或 `linux` 时只构建对应平台的安装包，适合在一个平台已经完成后单独修复另一个平台。需要取回文件时再勾选保存附件，GitHub Actions 会保留一天，公开仓库的登录用户也可能下载。工作流只有读取仓库的权限，不创建标签或发布版本。

本地构建请按[分平台依赖与命令](desktop-platforms.md#build-commands)操作。请使用独立的 Python 3.12 环境。Mac 需要 Xcode 命令行工具。两款 Mac 和旧系统适用的 Linux ARM64 安装包分别使用独立的 Qt 依赖清单。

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
