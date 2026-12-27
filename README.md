![职行助手 CareerTask Agent，求职建议有据可查，日常任务分步完成](docs/images/brand.svg)

<p align="center">
  <a href="https://github.com/YufeiWang-cn/career-task-agent/releases/latest"><strong>下载 Windows 版</strong></a>　·　
  <a href="docs/windows.md">安装与更新</a>　·　
  <a href="docs/career.md">求职指南</a>　·　
  <a href="docs/workbench.md">通用工作台</a>　·　
  <a href="docs/developers.md">开发者模式</a>
</p>

**职行助手是一款在本机运行、由 DeepSeek 驱动的双模式 AI 助手。** 求职时，用一段真实经历生成有出处的简历建议。处理日常项目时，让它查阅文件、拆解任务，在你确认后执行修改。

| 求职模式 · Career | 通用模式 · Task |
| :--- | :--- |
| [![职行助手桌面求职窗口](docs/images/desktop-career.png)](docs/career.md) | [![职行助手桌面通用窗口](docs/images/desktop-general.png)](docs/developers.md) |
| 从 PDF、DOCX、文本简历或一段经历开始，匹配目标岗位、模拟面试，审阅并导出 Markdown 报告。 | 从指定文件夹开始，梳理代码结构、搜索和修改文件、审阅补丁。使用源码的 CLI、Web 或经典窗口时，还可配置联网检索和 Docker 命令隔离。 |
| **试试问**　“我做过选课系统。请先追问我的职责和技术细节，再对照后端实习岗位给出修改建议。” | **试试问**　“只读查看这个项目，列出程序入口和主要依赖。先给我修改计划，等我确认。” |

## 快速启动

**Windows 10（1809 起）/ 11 x64** 用户无需安装 Python、编辑配置文件或打开终端。

1. 在 [GitHub Releases](https://github.com/YufeiWang-cn/career-task-agent/releases/latest) 下载名称为 `CareerTask-Setup-版本号.exe` 的安装包，双击并按向导安装。当前版本未签名，请先阅读[下载与安全提示](docs/windows.md)。
2. 打开“职行助手”，粘贴自己的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)。首次默认选择求职模式，工作文件夹已预设。
3. 点击“导入简历”，或选“从零整理经历”，核对消息再发送。要处理普通文件或代码，打开“模式与设置”选择通用模式。

**继续编辑草稿**　从 v0.2.2 开始，切换会话后点输入框下方的“其他草稿”就能回到刚才的问题。草稿只保留在当前窗口，退出时会提示有多少个会话还留着草稿。

**中断后继续（桌面源码版）**　点“停止”后，状态栏会保留“正在停止”提示，直到本轮结束。即使最后一段文字已经显示，只要助手在保存回复前检测到停止信号，仍会按中断处理。撤回本轮消息后，原问题会回到输入框。已经写了下一条时，点“其他草稿”可单独找回原问题。

本轮已有工具记录时，助手会列出成功、失败、已拒绝、已跳过及待核对的项数。看到“待核对”，请先查看目标文件或操作结果，避免重复执行。应用不会自动重发原问题。[了解如何核对中断的任务](docs/windows.md#核对中断的任务)

已安装的用户可点“检查更新”，保存未发送的内容，退出应用后运行新版安装包即可升级。v0.2.1 起，还可从“关于 → 管理安装”进入 Windows 应用列表。详见[更新与卸载](docs/windows.md#更新与卸载)。

**一套应用，两种工作模式。** Windows 版直接打开本机窗口。代码、工具参数、结果和补丁都能[全屏查看](docs/windows.md#阅读与操作)。需要调整模型预算或排查工具调用时，在同一窗口开启[开发者模式](docs/developers.md)。

桌面源码版支持用 F11 [切换全屏并保留阅读位置](docs/windows.md#切换全屏与返回)。助手直接回复 JSON 时，可以从[代码卡片复制原文](docs/windows.md#复制助手回复或代码)，保留重复字段、数字写法和换行。[工具参数和结果](docs/windows.md#查看和复制工具原文)也支持预览和复制原文。

中途停止后，即使又聊了几轮，也能回到原对话[核对哪些操作已执行、哪些被跳过](docs/windows.md#核对中断的任务)。开发者可用 Python [按页读取工具状态](docs/developers.md#按页读取工具状态)，在[历史副本上隐藏敏感字段](docs/developers.md#在历史副本上隐藏敏感字段)，原对话保持不变。

**会话保存（源码版）**　回复已经生成，写入磁盘却失败了？[原生桌面](docs/windows.md#会话尚未保存)和[本地 Web 工作台](docs/workbench.md#重试保存当前会话)都会在输入框上方提示。点击 **重试保存** 即可写入当前对话和计划，无需重发问题或重新执行工具。

**多窗口保护（源码版）**　[两个窗口打开同一会话](docs/windows.md#在两个窗口查看同一会话)时，助手会在发送前、工具审批后和模型自动重试前检查会话。发现对话或计划已变化，就停止后续请求。被拦下的重试不占调用额度。首项操作被拦下时保留问题草稿，已有工具记录时可另存副本。[切换模式或工作区时遇到冲突](docs/windows.md#切换设置时看到设置未更改)，也可以先保留本地内容。

整理面试记录时，另一窗口可能刚写完点评。保存、清空、改名或移动会话时，助手会在写入前核对版本，发现新变化就停下操作。从侧栏删除会话也会核对版本。[删除项目](docs/windows.md#删除项目时会话去哪了)会把其中的会话移到“未分类”，失败时会尝试恢复原归属。

桌面源码版启动时会跳过[无法读取的会话文件](docs/windows.md#找不到某条会话时)。开发者可以[只读取会话列表信息](docs/developers.md#读取会话列表和修改标题)，选中后再载入完整对话。

**小窗口也能用（桌面源码版）**　并排查看岗位描述和助手时，放不下的快捷操作会收进[“更多”菜单](docs/windows.md#小窗口中的快捷操作)。拉宽窗口后，按钮会回到工具栏。

**使用 Mac 或 Linux？** 可从[源码启动](#给开发者)，也可按[桌面安装包指南](docs/desktop-packages.md)在对应系统制作 Apple 芯片或 Intel Mac 的 DMG、Ubuntu 24.04 的 x64 或 ARM64 安装包。GitHub Releases 当前只提供 Windows 安装程序。

> [!IMPORTANT]
> 会话和求职档案保存在本机。调用模型时，相关对话、材料和工具结果会发送给配置的模型服务商，可能产生费用。联网搜索需另行配置。请勿分享密钥、本机启动链接或个人档案。

## 一份简历建议，如何追溯到原始经历

可以先用[虚构学生简历](examples/career/student_resume.md)和[实习岗位](examples/career/agent_backend_internship.md)练习。粘贴材料后点击“岗位分析”，核对建议所依据的经历。

1. **确认事实**　核对你的具体职责和来源原话。岗位要求不会被写成个人经历。
2. **审阅建议**　涉及个人经历的分析和修改要引用已确认的事实。一般性建议独立展示，证据不足时可以继续追问。
3. **纠正与导出**　修改事实后，依赖旧版本的报告会标记过期。重新生成并审阅后再导出。重复导出会核对已有文件，避免覆盖你的修改。

求职模式只开放与档案、报告、计划等任务相关的工具。它不会自动投递简历。完整示例见[求职模式指南](docs/career.md)。

## 通用任务如何保持可控

写入文件前，你可以核对工具、路径和参数。**拒绝本次**会跳过当前操作，**停止本轮**还会中止后续步骤，已经完成的操作保留记录。使用本地命令时，进程拥有当前系统用户的权限，请只在可信目录中启用。

<details>
<summary>查看可选 Web 工作台的审批与窄屏布局</summary>

![工具审批示例，使用临时工作区和模拟数据](docs/images/approval.png)

[查看窄屏工作台](docs/images/narrow.png) · [遇到冲突时另存本地副本](docs/workbench.md#保留冲突中的本地对话) · [了解工作区与命令权限](docs/usage.md)

</details>

## 给开发者

[Python API 与离线示例](docs/developers.md) · [源码配置](docs/usage.md) · [评测方法](evals/career/README.md) · [Windows 构建](docs/windows.md#从源码构建) · [macOS 与 Ubuntu 构建](docs/desktop-packages.md#维护者构建)

推荐使用 Python 3.10，最低要求也为 Python 3.10。在仓库根目录执行以下 PowerShell 命令。离线示例使用临时目录，无需模型密钥。

```powershell
python -m pip install -e ".[desktop]"
python examples/developers/offline_agent.py
python main.py
```

默认打开 **Qt Widgets** 独立窗口，无需本地端口或浏览器。源码启动的 Qt 版使用与安装版相同的个人目录。请避免同时打开同一工作区。其他界面是可选子命令，使用独立的[源码配置](docs/usage.md)。

| 入口 | 求职模式 | 通用模式 |
| --- | --- | --- |
| 原生桌面 | `python main.py` → 求职 | 同一窗口 → 模式与设置 → 通用 |
| [命令行](docs/usage.md#保存并退出命令行) | `python main.py cli --career` | `python main.py cli` |
| 经典 Tk | `python main.py classic --career` | `python main.py classic` |
| 可选 Web | `python main.py web --career` | `python main.py web` |

所有界面共用同一个运行时。窗口负责展示与交互，运行时协调模型、计划与工具，求职业务层管理证据依赖和存储。具体模块见[架构与设计取舍](docs/architecture.md)。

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
