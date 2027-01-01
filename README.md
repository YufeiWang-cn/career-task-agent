![职行助手 CareerTask Agent，求职建议有据可查，日常任务分步完成](docs/images/brand.svg)

<p align="center">
  <a href="https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0"><strong>下载 v0.3.0（中文）</strong></a>　·　
  <a href="docs/desktop-packages.md">各系统安装指南</a>　·　
  <a href="docs/desktop-en.md">English guide</a>　·　
  <a href="docs/career.md">求职指南</a>　·　
  <a href="docs/workbench.md">通用工作台</a>　·　
  <a href="docs/developers.md">开发者模式</a>
</p>

**职行助手是一款在本机运行、由 DeepSeek 驱动的双模式 AI 助手。** 求职时，用一段真实经历生成有出处的简历建议。处理日常项目时，让它查阅文件、拆解任务，在你确认后执行修改。

## 简体中文 / English

**当前源码支持中英文切换。** 首次设置看右上角，进入工作台后点右下角的 **English / 中文** 或 **简体中文**。下次打开会沿用你的选择，原始简历和聊天记录保持原文。

**Prefer English?** In the [current source build](docs/desktop-en.md#run-from-source), select **English / 中文** during first setup or at the bottom right of the workspace. CareerTask remembers your choice. The public v0.3.0 installers are Chinese only.

| 简体中文 · 求职工作台 | English · Career workspace |
| :---: | :---: |
| [![Qt 中文界面，图书检索项目的简历对话，右下角可切换到英文](docs/images/desktop-zh.png)](docs/images/desktop-zh.png) | [![Qt in English with the same Library API chat and the Chinese switch at bottom right](docs/images/desktop-en.png)](docs/images/desktop-en.png) |

同一个 Qt 窗口，切换前后保留了同一段虚构对话。示例用离线回复演示如何把图书检索经历写进英文简历。点击截图可放大。

**体验双语版**　[下载当前源码 ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) · [启动与切换指南](docs/desktop-zh.md) · [English setup](docs/desktop-en.md#run-from-source)

已发布的 **v0.3.0** 六个安装包还没有语言切换。经典 Tk 在顶部“查找”左侧切换，与 Qt 共享选择。Win7 实验性兼容版在左栏底部切换，独立记忆，仅支持文本对话等基础功能。

## 两种工作模式

| 求职模式 · Career | 通用模式 · Task |
| :--- | :--- |
| [![职行助手桌面求职窗口](docs/images/desktop-career.png)](docs/career.md) | [![职行助手桌面通用窗口](docs/images/desktop-general.png)](docs/developers.md) |
| 从 PDF、DOCX、文本简历或一段经历开始，匹配目标岗位、模拟面试，审阅并导出 Markdown 报告。 | 从指定文件夹开始，梳理代码结构、搜索和修改文件、审阅补丁。使用源码的 CLI、Web 或经典窗口时，还可配置联网检索和 Docker 命令隔离。 |
| **试试问**　“我做过选课系统。请先追问我的职责和技术细节，再对照后端实习岗位给出修改建议。” | **试试问**　“只读查看这个项目，列出程序入口和主要依赖。先给我修改计划，等我确认。” |

## 快速启动

### 下载 v0.3.0

选择与你的系统和处理器匹配的**一份**安装包。无需安装 Python，也不用打开终端。[查看全部附件与校验值](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)

| 系统 | 处理器 | 安装包 | 文件校验 |
| --- | --- | --- | --- |
| Windows 10 1809 起、Windows 11 | Intel / AMD 64 位 | [Windows x64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe.sha256) |
| macOS 15 起 | Apple 芯片 | [Apple 芯片 · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg.sha256) |
| macOS 15 起 | Intel | [Intel Mac · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg.sha256) |
| Ubuntu 24.04 桌面 | Intel / AMD 64 位 | [Ubuntu x64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb.sha256) |
| Ubuntu 24.04 桌面 | ARM64 | [Ubuntu ARM64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb.sha256) |
| Windows 7 SP1 起 · **实验性兼容版** | x86 / x64 | [兼容版 x86 / x64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Legacy-Setup-0.3.0.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Legacy-Setup-0.3.0.exe.sha256) |

> **Mac 兼容性更正**　已发布的 v0.3.0 使用 PySide6 6.10.3。核对 Intel 和 Apple 芯片对应的动态库后，发现最低系统要求为 macOS 15。请勿在 macOS 13、14 使用这两个旧安装包。

**不知道怎么选？** Mac 在“关于本机”查看芯片，Ubuntu 在“设置 → 系统 → 关于”查看处理器。两种 Windows 安装程序未签名，Mac 版未经 Apple 公证。请先核对 [安装要求与安全提示](docs/desktop-packages.md)。

> **Windows 7 实验性兼容版**需要 .NET Framework 4.8，尚未在 Win7 实机验证。仅提供求职和通用文本对话，不含文件工具、简历文件导入和档案管理。退出会清除密钥、对话和草稿。[查看兼容版说明](docs/desktop-packages.md#windows-7-实验性兼容版)

### 第一次使用标准版

1. Windows 双击 EXE 按向导安装，Mac 打开 DMG 后把 CareerTask 拖入“应用程序”，Ubuntu 用系统软件安装器打开 DEB。
2. 打开“职行助手”，填写自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)。Mac 和 Ubuntu 版每次启动都需要重新填写。
3. 在求职模式中“导入简历”或“从零整理经历”，核对消息后发送。处理文件和代码时，打开“模式与设置”选择通用模式。

已有旧版时，先保留未发送的草稿并退出应用，再用相同平台、架构和版本类型的安装包升级。详见[各系统安装、升级与卸载](docs/desktop-packages.md)。

## 标准版 v0.3.0 有哪些变化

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
> 会话和求职档案保存在本机。调用模型时，相关对话、材料和工具结果会发送给配置的模型服务商，可能产生费用。联网搜索需另行配置。请勿分享密钥、本机启动链接或个人档案。

## 一份简历建议，如何追溯到原始经历

可以先用[虚构学生简历](examples/career/student_resume.md)和[实习岗位](examples/career/agent_backend_internship.md)练习。粘贴材料后点击“岗位分析”，核对建议所依据的经历。

1. **确认事实**　核对你的具体职责和来源原话。岗位要求不会被写成个人经历。
2. **审阅建议**　涉及个人经历的分析和修改要引用已确认的事实。一般性建议独立展示，证据不足时可以继续追问。
3. **纠正与导出**　修改事实后，依赖旧版本的报告会标记过期。重新生成并审阅后再导出。重复导出会核对已有文件，避免覆盖你的修改。

在 Qt 源码版中，[切换求职报告](docs/career.md#核对当前报告的操作提示)会清除上一份的导出路径和审阅提示，方便区分同名报告。求职模式只开放与档案、报告、计划等任务相关的工具，不会自动投递简历。完整示例见[求职模式指南](docs/career.md)。

## 通用任务如何保持可控

写入文件前，你可以核对工具、路径和参数。**拒绝本次**会跳过当前操作，**停止本轮**还会中止后续步骤，已经完成的操作保留记录。使用本地命令时，进程拥有当前系统用户的权限，请只在可信目录中启用。

<details>
<summary>查看可选 Web 工作台的审批与窄屏布局</summary>

![工具审批示例，使用临时工作区和模拟数据](docs/images/approval.png)

[查看窄屏工作台](docs/images/narrow.png) · [遇到冲突时另存本地副本](docs/workbench.md#保留冲突中的本地对话) · [了解工作区与命令权限](docs/usage.md)

</details>

## 给开发者

[Python API 与离线示例](docs/developers.md) · [源码配置](docs/usage.md) · [评测方法](evals/career/README.md) · [Windows 构建](docs/windows.md#从源码构建) · [macOS 与 Ubuntu 构建](docs/desktop-packages.md#维护者构建)

开发者可以[仅读取会话列表信息](docs/developers.md#读取会话列表和修改标题)、[按页读取工具状态](docs/developers.md#按页读取工具状态)，并在[历史副本上隐藏敏感字段](docs/developers.md#在历史副本上隐藏敏感字段)。从源码启动的 [Web 工作台](docs/workbench.md#重试保存当前会话)也支持保存失败后单独重试。

如果工具或求职档案初始化失败，可在原会话中继续提问。开发者可用[离线示例](docs/developers.md#判断初始化是否失败)核对本轮结果，避免显示上一轮的工具输出。

接入流式界面时，如果连接在发送步数上限提示时断开，可[读取本轮状态和工具结果](docs/developers.md#上限提示发送失败时核对结果)，避免重复执行。

日常开发推荐使用 Python 3.10，最低要求也为 Python 3.10。双语桌面指南的示例使用 Python 3.12，与跨平台打包工作流一致。

所有 Mac 以及运行 Ubuntu 22.04 或 Debian 12 的 ARM64 设备请先看[分平台依赖](docs/desktop-zh.md#从源码启动)，这些环境需要单独安装 Qt，请勿安装下文中的 `desktop` 依赖组。其他环境可在仓库根目录执行以下命令。离线示例使用临时目录，无需模型密钥。

```powershell
python -m pip install -e ".[desktop]"
python examples/developers/offline_agent.py
python main.py
```

默认打开 **Qt Widgets** 独立窗口，无需本地端口或浏览器。源码启动的 Qt 版使用与安装版相同的个人目录。请避免同时打开同一工作区。其他界面是可选子命令，使用独立的[源码配置](docs/usage.md)。

**桌面源码版新增体验**（尚未包含在 v0.3.0 安装包中）

- Qt 和经典 Tk 都会核对中断的轮次和会话。已撤回的问题可回到输入框，工具可能已经生效时会提示先核对记录，避免重复执行。
- 在 Qt 的代码、工具结果或补丁确认窗口点[查找](docs/windows.md#在详情和审批窗口中查找)，可直接跳到要核对的函数、字段或文件名。
- 在 Qt 点“停止并退出”后，如果会话保存失败或发生冲突，返回工作台仍能[找回已撤回的问题](docs/windows.md#停止或断流时找回问题)。

| 入口 | 求职模式 | 通用模式 |
| --- | --- | --- |
| 原生桌面 | `python main.py` → 求职 | 同一窗口 → 模式与设置 → 通用 |
| [命令行](docs/usage.md#保存并退出命令行) | `python main.py cli --career` | `python main.py cli` |
| 经典 Tk | `python main.py classic --career` | `python main.py classic` |
| 可选 Web | `python main.py web --career` | `python main.py web` |

上表中的入口共用同一个运行时。窗口负责展示与交互，运行时协调模型、计划与工具，求职业务层管理证据依赖和存储。具体模块见[架构与设计取舍](docs/architecture.md)。

Windows 7 实验性兼容版是独立的 C# / WPF 应用。[查看兼容版源码](apps/windows-legacy/) · [离线自检与打包](docs/desktop-packages.md#构建-windows-7-实验性兼容版)

| 设计 | 实现与边界 |
| --- | --- |
| [原生桌面](src/deepseek_agent/desktop/window.py) | Qt 事件循环只负责交互。工作线程执行 Agent，按批次合并文本增量，首屏加载最近 60 条消息。每个工作区单独保存会话、计划与求职档案。 |
| [按需加载工具](src/deepseek_agent/tools/discovery.py) | 可选 `AGENT_TOOL_MODE=search`。关闭联网的通用模式下，首轮工具定义从 10 项减到 6 项，紧凑 UTF-8 JSON 从 6,291 字节降到 3,450 字节。检索可能增加模型往返，默认仍提供完整定义。 |
| [工具反馈](src/deepseek_agent/runtime/tool_feedback.py) | 按工具名和规范化参数识别重复调用。连续失败两次后拦截原样重试。已拒绝或结果未知的相同操作，本轮不再执行。 |
| [联网搜索与正文核验](docs/usage.md#联网搜索和正文核验) | 在源码的 CLI、Web 或经典桌面端配置 Tavily 后，可并行检索中英文来源，再批量核对正文。停止时无需等网络响应。提交前超时不占用自动额度，已提交的请求仍可能计费。 |
| [流式工作台](docs/workbench.md#工具审批) | 通过 NDJSON 分开展示文本、工具、计划和终态。首屏读取最近 60 条消息，按需向前翻页。中途停止后，可在历史中区分已完成、已拒绝、已跳过和结果待核对的操作。 |
| [长期档案](src/deepseek_agent/career/context.py) | 用 SQLite 保存事实版本和材料依赖。自动附带的档案 JSON 上限为 8,000 字符，保留相关事实，完整来源可另行查询。 |
| [离线评测](evals/career/README.md) | 14 个合成案例、30 轮交互，逐轮核对业务状态、工具轨迹和导出结果。真实模型质量需另外评测。 |

<details>
<summary>运行代码检查与离线用例</summary>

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

桌面自检使用临时工作区，通过真实 SDK 读取本地模拟的流式消息，让 Agent 调用计算器并回传结果。无需 API Key 或联网。需要 Docker 的集成用例在服务不可用时跳过。使用付费模型前，请先查看[评测预算与对照方式](evals/career/README.md)。

</details>

[配置手册](docs/usage.md) · [模块与设计参考](docs/architecture.md) · [迭代记录](docs/history.md) · [反馈问题](https://github.com/YufeiWang-cn/career-task-agent/issues)
