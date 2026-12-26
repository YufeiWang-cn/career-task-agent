# 选择职行助手桌面安装包

[Windows 安装与卸载](windows.md) · [源码启动](../README.md#给开发者) · [正式发布页](https://github.com/YufeiWang-cn/career-task-agent/releases)

正式发布页目前只提供 Windows 版。下表中的 Mac 和 Linux 文件由维护者单独构建。请按系统和处理器选择，安装包已含 Python 与 Qt。兼容范围以实际构建和目标机器为准。

| 系统 | 处理器 | 文件名 |
| --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD 64 位 | `CareerTask-Setup-版本.exe` |
| macOS 13 起 | Apple 芯片 | `CareerTask-版本-macos-arm64.dmg` |
| macOS 13 起 | Intel | `CareerTask-版本-macos-x86_64.dmg` |
| Ubuntu 24.04 桌面 | Intel / AMD 64 位 | `CareerTask-版本-linux-amd64.deb` |
| Ubuntu 24.04 桌面 | ARM 64 位 | `CareerTask-版本-linux-arm64.deb` |

- **Mac**　在“关于本机”查看芯片。打开 DMG，把 CareerTask 拖入“应用程序”。卸载时退出应用，将应用程序移到废纸篓。构建仅有本机临时签名，没有 Apple Developer ID 签名或公证，系统可能阻止运行。
- **Ubuntu**　在“设置 → 系统 → 关于”查看处理器。用系统软件安装器打开 DEB，按提示安装，从应用菜单启动。首次安装可能需要联网获取桌面依赖。卸载时在软件管理器中移除 `career-task-agent`。其他 Linux 发行版暂未验证。
- **升级与数据**　退出前保存未发送的内容。使用同一架构的新包覆盖安装。卸载程序后，[个人数据和工作区](architecture.md)仍在。Mac 和 Linux 启动时需要输入自己的 DeepSeek API Key，程序不会把密钥保存到设置文件。模型调用会将有关内容发给服务商，可能产生费用。

每个包都有同名的 `.sha256` 文件，可用于核对下载内容。摘要不能证明发布者身份。出现安全警告、校验不符或来源不明时，请停止安装，不要关闭系统保护。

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

Ubuntu 24.04 为 amd64 和 ARM64 提供 [libtiff6](https://packages.ubuntu.com/en/noble/libs/libtiff6)。在 0.2.2 的两份 DEB 中，[Qt 的可选 TIFF 插件](https://doc.qt.io/qt-6/qtimageformats-index.html)依赖不同。下表说明从当前源码重新构建时的处理方式。

| 处理器 | 原插件需要的库 | 新构建的处理 |
| --- | --- | --- |
| Intel / AMD 64 位 | `libtiff.so.5` | 跳过依赖旧版库的 TIFF 插件，无需另外安装旧版库。 |
| ARM 64 位 | `libtiff.so.6` | 保留兼容的 TIFF 插件，检查它依赖的库能否加载。 |

应用图标使用 ICO。构建脚本要求 ICO 插件存在，并逐个检查随包图像插件的架构和动态库。若日志显示 `not found`，先根据报错中的插件路径和库名核对目标系统的依赖。不要把不同主版本的动态库互相改名或创建替代链接。

在装好项目开发依赖的 Windows、macOS 或 Linux 环境中，可用以下命令离线检查打包规则。它使用模拟的依赖报告，不安装 DEB。真实的动态库解析和安装检查需要在对应架构的 Ubuntu 上完成。

```bash
python -I packaging/linux/test_build.py
```
