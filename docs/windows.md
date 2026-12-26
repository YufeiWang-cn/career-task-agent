# Windows 桌面版

[下载职行助手](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)　·　[求职入门](career.md)　·　[开发者模式](developers.md)

Windows 10（1809 起）/ 11 x64 用户下载一次安装包，后续从桌面或开始菜单直接打开应用。它使用 Qt Widgets 绘制本机窗口，不需要 Python、命令行、浏览器工作台或本地网页服务。模型对话需要联网。macOS 和 Linux 用户请查看[桌面安装包指南](desktop-packages.md)。

## 下载与安装

1. 在官方发布页展开 **Assets**，选择 `CareerTask-Setup-0.2.2.exe`。同名的 `.sha256` 文件是校验值。Source code 是开发者使用的源码压缩包。
2. 确认仓库为 `YufeiWang-cn/career-task-agent`。本版**未进行代码签名**，Windows 可能提示未知发布者或阻止运行。可用支持 SHA-256 的文件校验工具对比发布页上的完整摘要。摘要只能核对文件是否一致。来源存疑、校验不符或组织策略禁止时请停止安装，不要关闭系统保护。
3. 双击安装包，按向导选择安装位置和快捷方式。默认安装到当前用户的 `%LOCALAPPDATA%\Programs\CareerTask`。以后从开始菜单的 **职行助手 CareerTask Agent** 或桌面快捷方式启动，也可以双击安装目录的 `CareerTask.exe`。请保持整个程序目录完整。

## 第一次打开

![职行助手的启动设置，默认选择求职助手，开发者模式可选](images/desktop-setup.png)

- **密钥**　点“获取密钥”前往 [DeepSeek 开放平台](https://platform.deepseek.com/api_keys)，创建并粘贴自己的 API Key。模型服务可能收费，应用不提供共享密钥。填写后点“启动工作台”。以后修改设置时，密钥留空即可沿用。
- **工作区**　可以直接使用默认文件夹 `%USERPROFILE%\CareerTaskWorkspace`。处理已有项目时请选择专用文件夹。切换工作区会使用独立的会话、计划与档案，切回原路径可以继续之前的工作。
- **求职**　点“导入简历”，选择 PDF、DOCX、TXT 或 Markdown 文件，大小不超过 5 MB。选择工作区以外的文件时，先确认是否复制，原文件保持不变。核对消息、点击发送后才开始处理。没有简历时点“从零整理经历”。
- **通用**　点“模式与设置”，选择通用助手。可以先问“这个文件夹里有什么？只读查看，先不要修改。”写入前核对路径、参数或补丁，可拒绝当前操作或停止本轮。

> 对话、简历中涉及的内容和工具结果可能随请求发送给 DeepSeek。建议先去掉证件号码、私人联系方式等不需要的信息。桌面版没有内置可直接执行用户脚本的 Python 环境。开发者功能与文件权限相互独立。

## 阅读与操作

![桌面版中的工具参数、计算结果与代码块，使用示例数据](images/desktop-tools.png)

| 需要做什么 | 操作 |
| --- | --- |
| 看大段代码或工具信息 | 点对应的“全屏查看”或“复制”。参数和结果各有入口。按 F11 切换全屏，Esc 返回。 |
| 查找历史对话 | Ctrl+Shift+F 搜索会话。对话内 Ctrl+F 查找已载入的文字，F3 和 Shift+F3 跳转。更多历史可点“更早消息”。 |
| 发送或换行 | Enter 发送，Shift+Enter 换行。草稿按会话暂存在当前窗口，退出前请自行保存。 |
| 找回其他会话的草稿（v0.2.2 起） | 点输入框下方的“其他草稿”。数字只统计其他会话，连续点击可按离开会话的顺序轮换。切换成功后清除侧栏搜索，保留原会话的输入。任务进行时暂不可切换。 |
| 管理项目 | 点击“新建项目”，右键项目或会话可以重命名、移动会话或删除。 |
| 核对求职信息 | “求职记忆”按内容查看来源或删除事实。“求职报告”查看依据、审阅并导出。 |
| 调整模型调用 | 在“模式与设置”打开[开发者模式](developers.md)，设置工具加载方式、预算和自定义指令，保存后用“运行检查”查看调用信息。 |

### 继续编辑未发送的内容

在会话里写下一个问题，先不发送，点“新建对话”。再点“其他草稿”，就可以回到刚才的问题。下图中，当前会话和另外两个会话各有一份草稿。

![输入框中的示例文字与其他草稿入口](images/desktop-drafts.png)

## 更新与卸载

> 从 v0.2.0 或 v0.2.1 升级前，请先保存各会话的未发送消息。这两个版本不会提示丢弃草稿。v0.2.2 起，退出时会提示有多少个会话含草稿，默认选择“返回工作台”。确认退出会丢弃草稿，正在运行的任务也会停止。

![关于窗口左下角的“检查更新”和“管理安装”按钮，数据路径为示例](images/desktop-about.png)

从侧栏或“关于”点 **检查更新**，应用才会向 GitHub 查询稳定版本。发现更新后，点击打开官方发布页，核对并下载新版，保存工作并退出当前应用，再运行安装包。保留原安装目录即可覆盖升级，无需先卸载。检查过程不会自动下载或执行文件。

如果 GitHub 暂时限制了匿名请求，v0.2.1 起可点 **手动查看最新版** 对比版本号。v0.2.0 用户可以直接打开[官方最新发布页](https://github.com/YufeiWang-cn/career-task-agent/releases/latest)。“暂时无法检查”表示版本状态未知。

v0.2.1 起，安装版的 **关于 → 管理安装** 可打开 Windows 应用列表。先退出职行助手，在“设置 → 应用 → 已安装的应用”或“应用和功能”中找到 **职行助手 CareerTask Agent**，选择卸载。卸载会保留个人数据和工作区文件。可从“关于”核对数据位置。

| 位置 | 内容 |
| --- | --- |
| `%LOCALAPPDATA%\CareerTask\settings.json` | 模式、工作区、开发选项及当前 Windows 用户通过 DPAPI 保护的密钥。自定义指令以明文保存。 |
| `%LOCALAPPDATA%\CareerTask\workspaces` | 按工作区实际路径分开保存会话、项目、任务记录和求职档案。 |
| `%LOCALAPPDATA%\CareerTask\logs` | 本地运行日志。 |
| 自选工作区 | 用户文件、确认复制的简历副本及导出内容。删除档案不会移除这些文件。 |

如需彻底清除，退出应用并备份所需内容，再单独移除个人数据目录及不再需要的简历副本。不要直接删除包含其他项目文件的工作区。更换电脑后可能需要重新输入密钥。

## 从源码构建

安装版从固定位置的 `_internal\deepseek_agent\desktop-version.txt` 读取构建版本。覆盖升级时该文件随程序一起更新，即使安装目录保留了旧版 Python 包信息，“关于”和“检查更新”也会显示新版本。

在 Windows x64 安装 Python 3.10 和 Inno Setup 6。使用独立虚拟环境和 PowerShell，从仓库根目录执行。以下路径示例按本机安装位置调整。

```powershell
python -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -e ".[desktop]" "pyinstaller>=6,<7" packaging
& $python packaging/desktop.py --self-check
.\packaging\windows\build.ps1 -Python $python -ISCC "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
Get-FileHash .\dist\CareerTask-Setup-0.2.2.exe -Algorithm SHA256
```

[构建脚本](../packaging/windows/build.ps1) 使用 PyInstaller 的目录模式，检查提示词和图标，生成第三方许可说明，用临时档案执行离屏自检后编译安装包。版本号来自 [pyproject.toml](../pyproject.toml)。Qt、PySide6 与 Shiboken 采用动态链接，许可文本、对应版本源码获取地址及替换说明见安装目录的 `THIRD-PARTY-NOTICES.txt`。
