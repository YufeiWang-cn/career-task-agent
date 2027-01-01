# 职行助手 · 双语桌面使用说明

[项目首页](../README.md) · [English](desktop-en.md) · [系统与构建矩阵](desktop-platforms.md) · [已发布版本安装指南](desktop-packages.md) · [正式版下载](https://github.com/YufeiWang-cn/career-task-agent/releases)

用职行助手整理求职经历、审阅简历，或在本地工作区分析项目、确认文件修改。**v0.4.2 的 Qt 安装版和源码版都支持简体中文和 English**。下次启动时会记住你的选择，原始资料、简历和会话保留原文。

[![中文求职工作台，按图书馆项目经历补充简历中的测试规模](images/desktop-zh.png)](images/desktop-zh.png)

点击截图可放大。图中是虚构的图书馆项目和离线示例回复，右下角是语言切换按钮。

## 在哪里切换语言

| 界面 | 空闲时切换 | 记忆方式 |
| --- | --- | --- |
| 标准 Qt | 首次设置页右上角，或工作台右下角“关于”旁。点 **English / 中文** 切至英文，点 **简体中文** 切回。 | 和 Web 工作台共享本机当前用户的选择。 |
| [可选 Web 工作台](workbench.md)（源码） | 顶部模型选择器旁的 **English** 或 **简体中文**。 | 和 Qt 共用本地偏好。等待任务和审批结束后切换。重启服务会沿用选择。 |

Windows 安装向导的语言用于安装和卸载，应用内可单独选择。系统文件对话框跟随操作系统。

## 余额与 Token 用量

**适用于 v0.4.2 的 Qt 标准版。** 进入工作台后，右上角显示当前 API Key 对应的 DeepSeek 余额。点 **余额 · 用量** 查看充值余额、赠金和上次更新时间。点 **账户 ↗** 用默认浏览器打开 [DeepSeek 开放平台](https://platform.deepseek.com/)。需要时在官网登录，应用不会把密钥放进链接。请核对浏览器登录的账号与密钥所属账号是否一致。

[![本机 Token 用量窗口，显示日期筛选、模型选择、输入输出和每日用量占比](images/usage-zh.png)](images/usage-zh.png)

图中的金额和用量均为演示数据。应用打开工作台、完成收到用量的对话后，会在后台查询[官方余额接口](https://api-docs.deepseek.com/zh-cn/api/get-user-balance/)。你也可以点 **刷新余额**。查询失败时显示上次成功的结果或“余额未获取”，不会将网络错误当成零余额。

- 默认看近 30 天。可选今天、本周、本月，或直接用日历选起止日期，首尾两天都计入。
- 选择 **按日**、**按周** 或 **按模型**。按周从周一开始，跨周时只合计所选日期。右上方可筛选请求的模型。
- 统计以模型实际返回的 [Token 用量](https://api-docs.deepseek.com/zh-cn/quick_start/token_usage/)为准。一次提问可能发起多次模型调用。只统计有用量报告的调用，流中断后缺失的用量不会用估算值补齐。
- 在本机按日期和请求模型汇总，跨工作区和密钥合并。仅在个人数据目录的 `usage.sqlite3` 保存这些汇总，不写入密钥或消息正文。此功能启用前的历史、其他客户端和其他设备的用量不包含在内。完整账单请以官网为准。

## 获取双语版

[下载 v0.4.2 安装包和 SHA-256](../README.md#下载-v042)，按[系统与处理器](#选择安装包)选一份。安装后直接使用 Qt，无需另装 Python。Web 工作台需[从源码启动](#从源码启动)。应用内“检查更新”仅显示正式发布。

两款 Mac 包均以 macOS 13 为最低目标。从 v0.4.1 起，另提供 Windows 11 原生 ARM64 包，以及适用于 Ubuntu 22.04、Debian 12 的 Linux ARM64 包。**旧版 v0.3.0 安装包不含语言切换。** 旧版 Mac 包要求 macOS 15，请勿在 macOS 13 或 14 使用。

## 从源码启动

[下载 master_wyf 源码 ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) 并解压。打开项目根目录，在独立的 Python 3.12 环境中选择对应方式安装依赖。

- **Windows 10/11 x64、Windows 11 ARM64 和常规 Linux 环境**可执行 `python -m pip install -e ".[desktop]"`。Windows ARM64 请使用原生 ARM64 Python。
- **下表中的系统**先执行 `python -m pip install -e .`，再执行对应的一行。这里使用特定版本的 Qt，请勿同时安装 `.[desktop]`。

| 系统 | Qt 依赖 |
| --- | --- |
| macOS 13+ (Intel / Apple Silicon) | `python -m pip install --only-binary=:all: --require-hashes -r packaging/macos/macos13.txt` |
| Ubuntu 22.04 / Debian 12 ARM64 | `python -m pip install --only-binary=:all: --require-hashes -r packaging/linux/jammy-arm64.txt` |

执行 `python main.py` 打开标准版。Qt 源码版和安装版共用个人目录，请先退出另一个版本。[Web 工作台](workbench.md)使用独立的[源码配置](usage.md)。运行 `python main.py web` 进入通用模式，运行 `python main.py web --career` 进入求职模式。

## 选择安装包

| 目标系统 | 安装包 |
| --- | --- |
| Windows 10（1809 起）/ 11 x64 | 标准 Setup EXE，按当前用户安装，可选安装目录和桌面快捷方式 |
| Windows 11 ARM64 | 名称以 `-arm64.exe` 结尾的 Setup EXE |
| macOS 13 起 | Intel 选 x86_64，Apple 芯片选 arm64，打开 DMG 后拖入“应用程序” |
| Ubuntu 22.04/24.04、Debian 12/13 x64 | amd64 DEB，用系统软件安装器打开 |
| Ubuntu 22.04、Debian 12 ARM64 | jammy-arm64 DEB，用系统软件安装器打开 |
| Ubuntu 24.04、Debian 13 ARM64 | arm64 DEB，用系统软件安装器打开 |

Windows 安装包未签名，Mac 版未经 Apple 公证。请先核对构建来源和同批 SHA-256。校验不符或不确定来源时停止安装。表中列出适配目标，实测范围见[发布说明](releases/v0.4.2.md)和[七包验收记录](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980)。

## 选择预览安装包

如需尝试维护者提供的预览包，请按[上表](#选择安装包)选择系统和架构。预览包可能与正式版同号，请核对构建提交和同批 SHA-256。

## 选择语言与模式

1. 在首次设置页选择界面语言。稍后也可以在工作台右下角切换。
2. 填写自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)，选择独立工作区。工作区与程序目录、个人数据目录应分开。标准版 Windows 用当前用户保护密钥，Mac 和 Linux 每次启动需重新填写。
3. 选择“求职”或“通用”，点击示例，核对输入后再发送。对话和相关材料会发送给 DeepSeek，可能产生费用。不要填写密码或访问令牌。模型会收到语言指引，优先使用你要求的输出语言，其次跟随提问语言。切换界面不会翻译原始简历、历史会话、引文或代码。

## 从简历到报告

用“导入简历”选择 PDF、DOCX、TXT 或 Markdown 文件。文件在工作区外时，先核对复制提示。发送预填消息后才开始分析。没有简历时可以试试“请围绕一个项目每次问我一个问题，只采用我确认的事实。”

在“求职记忆”中核对经历及原话。在“求职报告”中查看依据、接受或拒绝建议、导出 Markdown。接受建议只改变审阅状态。切换报告语言或更新依据后，请用新文件名导出。原导出文件保留，不会自动翻译或覆盖。

## 通用与开发者模式

可以先问“只读查看项目，列出入口与主要依赖，等我确认计划后再修改”。批准前检查工具参数、路径和差异。代码、工具结果与差异都可全屏查看。Qt 中按 F11 切换全屏，Ctrl+F 查找，Ctrl+L 回到输入框。

“模式与设置 → 开发者模式”可调节工具加载方式、预算和自定义指令，敏感操作仍需确认。安装版默认使用 Qt。其他源码入口见[开发者说明](developers.md)。

## 升级、卸载与备份

“检查更新”只检查 GitHub 正式发布，预览包不会出现在更新列表。遇到限流可手动查看发布页。保存未发送草稿，退出程序，备份工作区和个人数据后再安装相同类型的新版。Windows 使用安装向导，Mac 替换应用，Linux 用软件安装器升级对应的 DEB。

### 一键更新

**如果你用的是 v0.4.1 或更早版本，请先手动安装一次 [v0.4.2](../README.md#下载-v042)。** 从 v0.4.2 起，Qt 安装版发现新的正式版后，可直接在应用内下载并校验安装包。从源码运行 Qt 时，只能检查版本并打开发布页。

1. 结束当前任务，从启动设置、侧栏或“关于”选择 **检查更新**。检查本身不会下载安装包。
2. 发现新版后，点击 **一键更新** 才会开始下载与当前系统和处理器匹配的安装包。可以查看进度，下载期间可点 **取消下载**。应用会核对 SHA-256，校验不符时不会启动安装程序。
3. 如果有未发送的草稿或未保存的设置，按提示确认是否放弃。要保留这些内容，请取消退出，先复制草稿或保存设置。应用将安装包成功交给系统后退出。

| 系统 | 接下来怎么做 |
| --- | --- |
| Windows | 已在系统注册的安装版会显示进度并覆盖升级。安装程序未签名，Windows 可能提示“未知发布者”。请核对来源并按系统提示操作。 |
| macOS | 打开 DMG 后，将 CareerTask 拖到“应用程序”并确认替换。Mac 版未经 Apple 公证。 |
| Linux | 打开 DEB 后，在系统软件安装器中确认升级并按提示授权。 |

如果没有更新按钮，或下载、校验、打开安装包失败，可从[官方发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)手动下载匹配的安装包和同名 `.sha256` 文件，重新核对后安装。请勿运行校验失败的文件或关闭系统保护。

### 卸载与个人数据

v0.4.2 卸载时默认不勾选 **清除个人设置**。卸载会保留会话、求职档案、用量记录、日志和工作区文件。

- [Windows](windows.md#更新与卸载) 在“已安装的应用”中选择卸载。勾选后，卸载程序确认主程序已移除时，才会清除本机保存的密钥、模式、工作区路径、开发者设置和语言偏好。
- [Mac 和 Linux](desktop-platforms.md#卸载时选择是否清除个人设置) 在已安装应用的启动设置或“关于”中打开 **卸载选项**。只有勾选并确认系统卸载成功后才会清理设置。取消、授权失败、直接把应用移到废纸篓或从软件管理器移除软件包都会保留设置。

请将个人数据和工作区与程序目录分开，妥善保管备份。标准版数据位置如下。

| 系统 | 个人数据目录 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\CareerTask` |
| macOS | `~/Library/Application Support/CareerTask` |
| Linux | `$XDG_DATA_HOME/career-task-agent`，未配置时为 `~/.local/share/career-task-agent` |
