# 职行助手 · 双语桌面使用说明

[项目首页](../README.md) · [English guide](desktop-en.md) · [系统与构建矩阵](desktop-platforms.md) · [已发布版本安装指南](desktop-packages.md)

用职行助手整理求职经历、审阅简历，或在本地工作区分析项目、确认文件修改。**当前源码支持简体中文和 English**。下次启动时会记住你的选择，原始资料、简历和会话保留原文。

| 简体中文 · 求职工作台 | English · Career workspace |
| :---: | :---: |
| [![Qt 中文界面，图书检索项目的简历对话，右下角可切换到英文](images/desktop-zh.png)](images/desktop-zh.png) | [![Qt 英文界面，同一段图书检索对话，右下角可切回简体中文](images/desktop-en.png)](images/desktop-en.png) |

点击截图可放大。这是同一个 Qt 窗口切换前后的画面，使用虚构的图书馆经历和离线示例回复。

## 在哪里切换语言

| 界面 | 空闲时切换 | 记忆方式 |
| --- | --- | --- |
| 标准 Qt | 首次设置页右上角，或工作台右下角“关于”旁。点 **English / 中文** 切至英文，点 **简体中文** 切回。 | 和经典 Tk 共享本机当前用户的选择。 |
| 经典 Tk（源码） | 顶部“查找”左侧的 **English** 或 **中文**。 | 和 Qt 共享，重新打开另一个窗口时生效。 |
| Win7 兼容版（实验性） | 左栏底部“检查更新”上方的 **English** 或 **简体中文**。 | 独立保存语言。退出后密钥、草稿和聊天不会保留。 |

Windows 安装向导的语言用于安装和卸载，应用内可单独选择。系统文件对话框跟随操作系统。兼容版仅支持文本对话等基础功能，不含文件工具、简历导入和档案管理。

## 获取双语版

**已发布的 v0.3.0 六个安装包不含语言切换。** 可以[从源码启动](#从源码启动)，也可以使用维护者提供的预览包。预览包可能沿用相同版本号，请核对构建提交和同批 SHA-256。应用内“检查更新”仅显示正式发布。

已发布的 v0.3.0 Mac 版依赖的动态库要求 macOS 15，请勿在 macOS 13 或 14 使用旧版。Windows ARM64 和旧系统适用的 Linux ARM64 安装包也只在预览构建中提供。

## 从源码启动

[下载 master_wyf 源码 ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) 并解压。打开项目根目录，在独立的 Python 3.12 环境中选择对应方式安装依赖。

- **Windows 10/11 和常规 Linux 环境**可执行 `python -m pip install -e ".[desktop]"`。Windows ARM64 请使用原生 ARM64 Python。
- **下表中的系统**先执行 `python -m pip install -e .`，再执行对应的一行。这里使用特定版本的 Qt，请勿同时安装 `.[desktop]`。

| 系统 | Qt 依赖 |
| --- | --- |
| macOS 13+ (Intel / Apple Silicon) | `python -m pip install --only-binary=:all: --require-hashes -r packaging/macos/macos13.txt` |
| Ubuntu 22.04 / Debian 12 ARM64 | `python -m pip install --only-binary=:all: --require-hashes -r packaging/linux/jammy-arm64.txt` |

执行 `python main.py` 打开标准版。Qt 源码版和安装版共用个人目录，请先退出另一个版本。经典 Tk 另需 Tk 和[源码配置](usage.md)，用 `python main.py classic --career` 启动求职模式。Win7 版请按[独立 WPF 构建说明](desktop-packages.md#构建-windows-7-实验性兼容版)生成程序。

## 选择预览安装包

| 目标系统 | 安装包 |
| --- | --- |
| Windows 10/11 x64 | 标准 Setup EXE |
| Windows ARM64 | 名称以 `-arm64.exe` 结尾的 Setup EXE |
| Windows 7 SP1 x86/x64 | Legacy Setup EXE，实验性，需要 .NET Framework 4.8 |
| macOS 13 起 | Intel 选 x86_64，Apple 芯片选 arm64，打开 DMG 后拖入“应用程序” |
| Ubuntu 22.04/24.04、Debian 12/13 x64 | amd64 DEB |
| Ubuntu 22.04、Debian 12 ARM64 | jammy-arm64 DEB |
| Ubuntu 24.04、Debian 13 ARM64 | arm64 DEB |

Windows 安装包未签名，Mac 版未经 Apple 公证。请先核对构建来源和同批 SHA-256。校验不符或不确定来源时停止安装。表中列出适配目标，实测范围应以对应构建记录为准。

## 选择语言与模式

1. 在首次设置页选择界面语言。稍后也可以在工作台右下角切换。
2. 填写自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)，选择独立工作区。工作区与程序目录、个人数据目录应分开。标准版 Windows 用当前用户保护密钥，Mac 和 Linux 每次启动需重新填写。
3. 选择“求职”或“通用”，点击示例，核对输入后再发送。对话和相关材料会发送给 DeepSeek，可能产生费用。不要填写密码或访问令牌。模型会收到语言指引，优先使用你要求的输出语言，其次跟随提问语言。切换界面不会翻译原始简历、历史会话、引文或代码。

## 从简历到报告

用“导入简历”选择 PDF、DOCX、TXT 或 Markdown 文件。文件在工作区外时，先核对复制提示。发送预填消息后才开始分析。没有简历时可以试试“请围绕一个项目每次问我一个问题，只采用我确认的事实。”

在“求职记忆”中核对经历及原话。在“求职报告”中查看依据、接受或拒绝建议、导出 Markdown。接受建议只改变审阅状态。切换报告语言或更新依据后，请用新文件名导出。原导出文件保留，不会自动翻译或覆盖。

## 通用与开发者模式

可以先问“只读查看项目，列出入口与主要依赖，等我确认计划后再修改”。批准前检查工具参数、路径和差异。代码、工具结果与差异都可全屏查看。Qt 中按 F11 切换全屏，Ctrl+F 查找，Ctrl+L 回到输入框。

“模式与设置 → 开发者模式”可调节工具加载方式、预算和自定义指令，敏感操作仍需确认。安装版默认使用 Qt，经典 Tk 从源码运行，见[开发者说明](developers.md)。

## 升级、卸载与备份

“检查更新”只检查 GitHub 正式发布，预览包不会出现在更新列表。遇到限流可手动查看发布页。保存未发送草稿，退出程序，备份工作区和个人数据后再安装相同类型的新版。Windows 使用安装向导，Mac 替换应用，Linux 用软件安装器升级对应的 DEB。

卸载时，在 Windows“已安装的应用”中选择卸载，在 Mac 将应用移到废纸篓，在 Linux 软件管理器移除软件包。单独保留个人数据和工作区。标准版数据位置如下。

| 系统 | 个人数据目录 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\CareerTask` |
| macOS | `~/Library/Application Support/CareerTask` |
| Linux | `$XDG_DATA_HOME/career-task-agent`，未配置时为 `~/.local/share/career-task-agent` |

**Win7 实验性兼容版**提供双模式文本对话、模板、全屏阅读与更新检查，没有工作区工具、文件导入和标准版档案管理。关闭前请复制需要保留的内容，退出后密钥、草稿和聊天不会保留。旧系统若连接失败，请勿关闭证书校验。Win7 SP1 真机的安装、启动、联网、升级和卸载仍待验证。
