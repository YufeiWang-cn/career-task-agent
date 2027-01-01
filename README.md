<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a> ｜
  <a href="#下载-v042"><strong>下载安装</strong></a> ·
  <a href="docs/desktop-zh.md#选择安装包">安装指南</a> ·
  <a href="#求职模式">界面展示</a> ·&nbsp;<a href="https://github.com/YufeiWang-cn/career-task-agent/issues">问题反馈</a>
</p>

[![职行助手的求职与通用工作台，可整理简历、分析岗位、审阅代码和制定计划，支持 Windows、macOS 和 Linux。](docs/images/hero-zh.png)](docs/images/hero-zh.png)

<p align="center">
  <a href="https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2"><strong>下载 v0.4.2（中英文）</strong></a> ·
  <a href="docs/desktop-packages.md">各系统安装指南</a> ·
  <a href="docs/career.md">求职指南</a> ·
  <a href="docs/workbench.md">通用工作台</a> ·
  <a href="docs/developers.md">开发者模式</a>
</p>

> [当前稳定版](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)提供 7 种安装包。按系统和处理器选择一份，再下载同名的 SHA-256 校验文件。

**职行助手是一款在本机运行、由 DeepSeek 驱动的双模式 AI 助手。** 求职时，用一段真实经历生成有出处的简历建议。处理日常项目时，让它查阅文件、拆解任务，在你确认后执行修改。

**双语桌面**　v0.4.2 默认使用 Qt 独立窗口，支持简体中文和 English。首次设置时在右上角切换，进入工作台后点右下角的 **English / 中文** 或 **简体中文**。下次启动会记住你的选择，简历、对话和代码保留原文。从源码启动的 Web 工作台可在顶部模型选择器旁切换。请等当前任务结束后再切换。回答会优先遵循你指定的语言，未指定时跟随提问语言。

[下载当前源码 ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) · [启动与切换指南](docs/desktop-zh.md) · [各平台构建说明](docs/desktop-platforms.md) · [从源码启动](docs/desktop-zh.md#从源码启动) · [English guide](docs/desktop-en.md) · [Run in English](docs/desktop-en.md#run-from-source) · [给开发者](#给开发者)

> [v0.4.2 发布说明](docs/releases/v0.4.2.md) · [按系统选择安装包](#下载-v042)。Web 工作台从源码启动，与 Qt 共享语言偏好。旧版 v0.3.0 安装包仅提供中文界面。

**余额与用量**　v0.4.2 的 Qt 标准版在主窗口显示 DeepSeek 余额。点击[用量](docs/desktop-zh.md#余额与-token-用量)按日、周、日期范围或模型查看本机 Token 统计。点击“账户 ↗”进入官方平台。截图中的金额和数据均为演示值。

<details>
<summary>查看余额明细和本机 Token 用量示例</summary>

[![按日期和模型筛选本机用量，查看输入、输出 Token 和每天的占比](docs/images/usage-zh.png)](docs/images/usage-zh.png)

默认显示近 30 天。按周统计从周一开始，只计入选定范围内的日期。点“刷新余额”可重新查询当前密钥对应的账户余额。用量只汇总这台设备上 Qt 收到的模型用量报告，包含各个工作区和密钥。账户账单请以 [DeepSeek 开放平台](https://platform.deepseek.com/) 为准。

</details>

## 求职模式

从 PDF、DOCX、Markdown、文本简历或一段经历开始。你可以对照岗位要求、模拟项目面试，逐条核对简历建议并导出 Markdown 报告。

新建求职对话后，已有简历就选 **导入简历**，第一次写简历可以选 **从零整理经历**。准备投递和面试时，分别选 **分析目标岗位** 和 **模拟项目面试**。

[![求职欢迎页上的导入简历、从零整理经历、分析目标岗位和模拟项目面试四个入口](docs/images/desktop-welcome-zh.png)](docs/images/desktop-welcome-zh.png)

**从项目经历到简历要点**　先描述你做过什么，再补充能确认的细节。

[![中文求职工作台，根据图书检索接口的项目经历撰写英文简历要点](docs/images/desktop-zh.png)](docs/images/desktop-zh.png)

这段离线示例用了虚构的图书馆项目。补充“5,000 条模拟记录”后，简历要点明确写出了测试规模。点击截图可放大。

**试试问**　“我做过选课系统。请先追问我的职责和技术细节，再对照后端实习岗位给出修改建议。”　[查看求职指南](docs/career.md)

**练习面试**　“请围绕一个项目面试我。每次只问一个问题，只使用我确认过的细节。”

在 **求职记忆** 核对事实和来源原话，在 **求职报告** 审阅每条建议的依据。

## 通用模式

选择一个工作区，先了解项目结构，再制定计划、审阅代码或整理文档。修改前可以查看路径、参数和补丁，代码与工具结果支持全屏阅读。你也可以在工作区内搜索和修改文件。在 Qt 中按 **F11** 切换全屏，按 **Ctrl+F** 查找文字。

[![中文通用工作台，提供了解工作区、制定执行计划、审阅代码和整理文档四个入口](docs/images/desktop-general-zh.png)](docs/images/desktop-general-zh.png)

**试试问**　“只读查看这个项目，列出程序入口和主要依赖。先给我修改计划，等我确认。”　[查看开发者模式](docs/developers.md)

使用源码的命令行或 Web 工作台时，还可配置联网检索和 Docker 命令隔离。

在 **模式与设置 → 开发者模式** 调整工具加载策略、预算和自定义指令，查看本轮运行记录。需要审批的操作仍会先征求同意。

## 快速启动

### 选择桌面客户端

| 客户端 | 切换语言 | 从哪里获取 |
| --- | --- | --- |
| 标准 Qt | 首次设置右上角，进入工作台后在右下角“关于”旁 | 安装 [v0.4.2](docs/desktop-zh.md#选择安装包) 或从源码启动。应用内更新仅列出正式版。使用[预览包](docs/desktop-zh.md#选择预览安装包)时请核对构建提交及 SHA-256。 |
| 可选 Web | 顶部模型选择器旁的 **English** 或 **简体中文** | 从源码单独启动。与 Qt 共用本地语言设置，重启工作台服务时读取。 |

### 下载 v0.4.2

选择与你的系统和处理器匹配的**一份**安装包，无需另装 Python 或打开终端。[查看全部附件与校验值](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2)

| 目标系统 | 处理器 | 安装包 | 文件校验 |
| --- | --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD x64 | [Windows x64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe.sha256) |
| Windows 11 | ARM64 原生 | [Windows ARM64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe.sha256) |
| macOS 13 起 | Apple 芯片 | [Mac ARM64 · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg.sha256) |
| macOS 13 起 | Intel | [Intel Mac · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg.sha256) |
| Ubuntu 22.04 / 24.04、Debian 12 / 13 | Intel / AMD x64 | [Linux amd64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb.sha256) |
| Ubuntu 24.04、Debian 13 | ARM64 | [Linux arm64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb.sha256) |
| Ubuntu 22.04、Debian 12 | ARM64 | [Linux jammy-arm64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb.sha256) |

Windows 原生 ARM64 包面向 Windows 11。Linux ARM64 设备在 Ubuntu 22.04 或 Debian 12 上选 `jammy-arm64`，在 Ubuntu 24.04 或 Debian 13 上选 `arm64`。两款 Mac 包均以 macOS 13 为最低目标。表中列出构建目标，各系统的实测范围见[发布说明](docs/releases/v0.4.2.md)和[平台说明](docs/desktop-platforms.md)。

<details>
<summary>旧版 v0.3.0 中文安装包与校验值</summary>

### 下载 v0.3.0

选择与你的系统和处理器匹配的**一份**安装包。无需安装 Python，也不用打开终端。[查看全部附件与校验值](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)

| 系统 | 处理器 | 安装包 | 文件校验 |
| --- | --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD 64 位 | [Windows x64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe.sha256) |
| macOS 15 起 | Apple 芯片 | [Apple 芯片 · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg.sha256) |
| macOS 15 起 | Intel | [Intel Mac · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg.sha256) |
| Ubuntu 24.04 桌面 | Intel / AMD 64 位 | [Ubuntu x64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb.sha256) |
| Ubuntu 24.04 桌面 | ARM64 | [Ubuntu ARM64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb.sha256) |

> **Mac 兼容性更正**　已发布的 v0.3.0 使用 PySide6 6.10.3。核对 Intel 和 Apple 芯片对应的动态库后，发现最低系统要求为 macOS 15。请勿在 macOS 13、14 使用这两个旧安装包。

</details>

**不知道怎么选？** Mac 在“关于本机”查看芯片，Ubuntu 在“设置 → 系统 → 关于”查看处理器。Windows 安装程序未签名，Mac 版未经 Apple 公证。请先核对 [安装要求与安全提示](docs/desktop-packages.md)。

### 第一次使用标准版

1. Windows 双击 EXE 按向导安装，Mac 打开 DMG 后把 CareerTask 拖入“应用程序”，Ubuntu 或 Debian 用系统软件安装器打开 DEB。Windows 安装向导可选择安装目录和是否创建桌面快捷方式。
2. 打开“职行助手”，在首次设置右上角选择语言，填写自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)。Mac 和 Linux 版每次启动都需要重新填写。为任务单独选择一个工作区，避开安装目录和个人数据目录。
3. 在求职模式中“导入简历”或“从零整理经历”，核对消息后发送。处理文件和代码时，打开“模式与设置”选择通用模式。

已有旧版时，先保存未发送的草稿，备份工作区和个人数据，退出应用后用匹配当前系统和处理器的安装包升级。v0.4.2 卸载时默认保留个人设置。Windows 在卸载向导中选择是否清除，Mac 和 Linux 可从“启动设置”或“关于”进入[卸载选项](docs/desktop-platforms.md#卸载时选择是否清除个人设置)。详见[各系统安装、升级与卸载](docs/desktop-packages.md)。另见[升级、卸载与备份](docs/desktop-zh.md#升级卸载与备份)。

**从 v0.4.1 或更早版本升级？** 请先手动[下载并安装 v0.4.2](#下载-v042)。从源码运行 Qt 时，只能检查版本并前往发布页。

## 标准版 v0.4.2 有哪些变化

**应用内一键更新。** 以后有新的稳定版时，在已安装的 Qt 客户端中选择[检查更新 → 一键更新](docs/desktop-zh.md#一键更新)。职行助手会按系统和处理器选择安装包，下载后核对 SHA-256。下载过程中可以取消，校验失败时不会启动安装程序。

- **Windows** 自动启动升级并显示进度。安装程序未签名，系统可能要求确认。
- **macOS** 打开磁盘映像。请把 CareerTask 拖入“应用程序”并确认替换。
- **Linux** 用系统安装器打开 DEB。请在安装器中确认升级。

删除会话前，职行助手会再次检查其他窗口是否修改了这段对话。本版还修复了多个会话同时记录 Token 用量时，写入过慢可能导致漏记的问题。[查看 v0.4.2 发布说明](docs/releases/v0.4.2.md)

## 标准版 v0.4.1 有哪些变化

现在可以切换界面语言、在主窗口查看余额和用量、在详情与审批窗口中[查找文字](docs/windows.md#在详情和审批窗口中查找)。切换求职报告时，上一份报告的导出和审阅提示会清除。卸载时可选择是否清除个人设置。[查看 v0.4.1 发布说明](docs/releases/v0.4.1.md) · [v0.4.1 安装包与校验值](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.1)

## 标准版 v0.3.0 有哪些变化

以下功能在 v0.4.2 中继续提供。

| 遇到的情况 | 现在可以怎么做 |
| --- | --- |
| 面试分析中断，又写了下一条问题 | 若本轮已撤回，原问题会回到输入框。已有新输入时，点[其他草稿](docs/windows.md#停止或断流时找回问题)来回切换。草稿只保留在当前窗口。 |
| 不确定哪些工具已执行 | 回到原对话[核对中断的任务](docs/windows.md#核对中断的任务)。看到“待核对”时先查看实际结果，避免重复执行。 |
| 回复已生成，但会话写入失败 | 点击[重试保存](docs/windows.md#会话尚未保存)，保存当前对话和计划，无需重发问题或重新执行工具。 |
| 两个窗口修改同一会话 | 助手会在发送、审批后和自动重试前检查变化。发现冲突时[核对两份内容](docs/windows.md#在两个窗口查看同一会话)，按提示保留本地副本。 |
| 并排阅读岗位要求和长代码 | 放不下的按钮收进[更多](docs/windows.md#小窗口中的快捷操作)。在代码、工具和补丁窗口按 [F11](docs/windows.md#切换全屏与返回) 切换全屏，返回时保留阅读位置。 |
| 需要逐字核对 JSON | 预览排版后仍可复制[助手回复](docs/windows.md#复制助手回复或代码)或[工具原文](docs/windows.md#查看和复制工具原文)，保留重复字段、数字写法和换行。 |

遇到[无法读取的会话文件](docs/windows.md#找不到某条会话时)，启动时会跳过它，其他可用会话仍可打开。开发者可在同一窗口开启[开发者模式](docs/developers.md)，调整模型预算和查看当前会话的运行记录。

> [!IMPORTANT]
> 会话和求职档案保存在本机。调用模型时，相关对话、材料和工具结果会发送给配置的模型服务商，可能产生费用。联网搜索需另行配置。请勿分享密钥、本机启动链接或个人档案。不要把密钥或私人材料放进共享工作区。

[![职行助手 CareerTask Agent，求职建议有据可查，日常任务分步完成](docs/images/brand.svg)](docs/images/brand.svg)

## 一份简历建议，如何追溯到原始经历

可以先用[虚构学生简历](examples/career/student_resume.md)和[实习岗位](examples/career/agent_backend_internship.md)练习。粘贴材料后点击“岗位分析”，核对建议所依据的经历。

1. **确认事实**　核对你的具体职责和来源原话。岗位要求不会被写成个人经历。
2. **审阅建议**　涉及个人经历的分析和修改要引用已确认的事实。一般性建议独立展示，证据不足时可以继续追问。
3. **纠正与导出**　修改事实后，依赖旧版本的报告会标记过期。重新生成并审阅后再导出。重复导出会核对已有文件，避免覆盖你的修改。

在 v0.4.2 的 Qt 工作台中，[切换求职报告](docs/career.md#核对当前报告的操作提示)会清除上一份的导出路径和审阅提示，方便区分同名报告。求职模式只开放与档案、报告、计划等任务相关的工具，不会自动投递简历。完整示例见[求职模式指南](docs/career.md)。

## 通用任务如何保持可控

写入文件前，你可以核对工具、路径和参数。**拒绝本次**会跳过当前操作，**停止本轮**还会中止后续步骤，已经完成的操作保留记录。使用本地命令时，进程拥有当前系统用户的权限，请只在可信目录中启用。

双击桌面图标或运行 `python main.py` 即可使用 Qt。下方的 [Web 工作台](docs/workbench.md) 是单独启动的本机浏览器界面。它与命令行共享同一模式下的会话，Qt 按工作区另存。v0.4.2 源码版可在空闲时切换 Web 语言。任务和审批结束后再切换，草稿会保留在输入框中，无需刷新页面。

<details>
<summary>查看可选 Web 工作台的审批与窄屏布局</summary>

**写入文件前**　检查 `write_text_file` 的目标 `hello.txt` 和拟写入的 `Hello`。该操作可能覆盖同名文件。核对完整参数后，可选“允许本次”“拒绝本次”或“停止本轮”。

[![中文网页工作台的工具审批窗口，使用临时工作区和模拟数据](docs/images/approval.png)](docs/images/approval.png)

**窄屏工作台**　新建会话后，可以选择“了解项目”“审查代码”或“制定计划”，也可以在底部直接输入问题。

[![窄屏浏览器中的新会话、三个快捷提问和底部输入框](docs/images/narrow.png)](docs/images/narrow.png)

[查看窄屏工作台](docs/images/narrow.png) · [遇到冲突时另存本地副本](docs/workbench.md#保留冲突中的本地对话) · [了解工作区与命令权限](docs/usage.md)

</details>

## 给开发者

[Python API 与离线示例](docs/developers.md) · [源码配置](docs/usage.md) · [评测方法](evals/career/README.md) · [Windows 构建](docs/windows.md#从源码构建) · [macOS 与 Ubuntu 构建](docs/desktop-packages.md#维护者构建)

开发者可以[仅读取会话列表信息](docs/developers.md#读取会话列表和修改标题)、[按页读取工具状态](docs/developers.md#按页读取工具状态)，并在[历史副本上隐藏敏感字段](docs/developers.md#在历史副本上隐藏敏感字段)。从源码启动的 [Web 工作台](docs/workbench.md#重试保存当前会话)也支持保存失败后单独重试。

如果工具或求职档案初始化失败，可在原会话中继续提问。开发者可用[离线示例](docs/developers.md#判断初始化是否失败)核对本轮结果，避免显示上一轮的工具输出。

接入流式界面时，如果连接在发送步数上限提示时断开，可[读取本轮状态和工具结果](docs/developers.md#上限提示发送失败时核对结果)，避免重复执行。

日常开发推荐使用 Python 3.10，最低要求也为 Python 3.10。双语桌面指南的示例使用 Python 3.12，与跨平台打包工作流一致。 [查看离线示例代码](examples/developers/offline_agent.py) · [查看持续集成流程](.github/workflows/tests.yml)

所有 Mac 以及运行 Ubuntu 22.04 或 Debian 12 的 ARM64 设备请先看[分平台依赖](docs/desktop-zh.md#从源码启动)，这些环境需要单独安装 Qt，请勿安装下文中的 `desktop` 依赖组。其他环境可在仓库根目录使用独立虚拟环境执行以下命令。离线示例使用临时目录，无需模型密钥。

```powershell
python -m pip install -e ".[desktop]"
python examples/developers/offline_agent.py
python main.py
```

默认打开 **Qt Widgets** 独立窗口，无需本地端口或浏览器。源码启动的 Qt 版使用与安装版相同的个人目录。请避免同时打开同一工作区。其他界面是可选子命令，使用独立的[源码配置](docs/usage.md)。实际调用模型时需要填写自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)。

**v0.4.1 桌面改进**

- Qt 会核对中断的轮次和会话。已撤回的问题可回到输入框，工具可能已经生效时会提示先核对记录，避免重复执行。
- 在 Qt 的代码、工具结果或补丁确认窗口点[查找](docs/windows.md#在详情和审批窗口中查找)，可直接跳到要核对的函数、字段或文件名。
- 在 Qt 点“停止并退出”后，如果会话保存失败或发生冲突，返回工作台仍能[找回已撤回的问题](docs/windows.md#停止或断流时找回问题)。

| 入口 | 求职模式 | 通用模式 |
| --- | --- | --- |
| 原生桌面 | `python main.py` → 求职 | 同一窗口 → 模式与设置 → 通用 |
| [命令行](docs/usage.md#保存并退出命令行) | `python main.py cli --career` | `python main.py cli` |
| 可选 Web | `python main.py web --career` | `python main.py web` |

上表中的入口共用同一个运行时。窗口负责展示与交互，运行时协调模型、计划与工具，求职业务层管理证据依赖和存储。具体模块见[架构与设计取舍](docs/architecture.md)。

| 设计 | 实现与边界 |
| --- | --- |
| [原生桌面](src/deepseek_agent/desktop/window.py) | Qt 事件循环只负责交互。工作线程执行 Agent，按批次合并文本增量，首屏加载最近 60 条消息。每个工作区单独保存会话、计划与求职档案。 |
| [按需加载工具](src/deepseek_agent/tools/discovery.py) | 可选 `AGENT_TOOL_MODE=search`。关闭联网的通用模式下，首轮工具定义从 10 项减到 6 项，紧凑 UTF-8 JSON 从 6,291 字节降到 3,450 字节。检索可能增加模型往返，默认仍提供完整定义。 |
| [工具反馈](src/deepseek_agent/runtime/tool_feedback.py) | 按工具名和规范化参数识别重复调用。连续失败两次后拦截原样重试。已拒绝或结果未知的相同操作，本轮不再执行。 |
| [联网搜索与正文核验](docs/usage.md#联网搜索和正文核验) | 在源码的 CLI 或 Web 工作台配置 Tavily 后，可并行检索中英文来源，再批量核对正文。停止时无需等网络响应。提交前超时不占用自动额度，已提交的请求仍可能计费。 |
| [流式工作台](docs/workbench.md#工具审批) | 通过 NDJSON 分开展示文本、工具、计划和终态。首屏读取最近 60 条消息，按需向前翻页。中途停止后，可在历史中区分已完成、已拒绝、已跳过和结果待核对的操作。 |
| [长期档案](src/deepseek_agent/career/context.py) | 用 SQLite 保存事实版本和材料依赖。自动附带的档案 JSON 上限为 8,000 字符，保留相关事实，完整来源可另行查询。 |
| [离线评测](evals/career/README.md) | 14 个合成案例、30 轮交互，逐轮核对业务状态、工具轨迹和导出结果。真实模型质量需另外评测。 |

<details>
<summary>运行代码检查与离线用例</summary>

所有 Mac 和运行 Ubuntu 22.04 或 Debian 12 的 ARM64 设备，请先按[分平台依赖](docs/desktop-zh.md#从源码启动)安装指定版本的 Qt，再将下方第一行换成 `python -m pip install -e ".[dev]"`，避免替换已安装的 Qt。

```powershell
python -m pip install -e ".[dev,desktop]"
python packaging/desktop.py --self-check
python -I packaging/linux/test_build.py
python -m ruff check src tests
python -m mypy
python -m coverage run tests/run_suite.py
python -m coverage report
python -m deepseek_agent.evaluation.career_cli --compare-controls --repeat 2
```

桌面自检使用临时工作区，通过真实 SDK 读取本地模拟的流式消息，让 Agent 调用计算器并回传结果。无需 API Key 或联网。使用付费模型前，请先查看[评测预算与对照方式](evals/career/README.md)。

本地缺少 Docker 服务或镜像时，容器集成用例会跳过。每次推送到 `master_wyf`，GitHub Actions 都会在 Ubuntu 上拉取 `python:3.10-slim`，单独运行 [Docker 集成与 POSIX 文件保护检查](.github/workflows/tests.yml)。这组检查中任何一项跳过都会导致任务失败。

</details>

[配置手册](docs/usage.md) · [模块与设计参考](docs/architecture.md) · [迭代记录](docs/history.md) · [反馈问题](https://github.com/YufeiWang-cn/career-task-agent/issues)
