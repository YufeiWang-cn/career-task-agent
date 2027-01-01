# 安装、配置和使用手册

**简体中文** · [English](usage.en.md)

## 选择使用方式

[v0.4.2 标准安装包](desktop-packages.md)默认使用 Qt，支持切换简体中文和 English。Web 工作台从源码启动，与 Qt 共享本机语言偏好。[查看桌面截图与启动步骤](desktop-zh.md)。从源码启动时，所有 Mac 以及运行 Ubuntu 22.04 或 Debian 12 的 ARM64 设备请按[分平台依赖](desktop-zh.md#从源码启动)安装 Qt，无需安装下文中的 `desktop` 依赖组。

| 使用方式 | 启动与配置 |
| --- | --- |
| [Windows 安装版](windows.md)、[Mac 和 Linux 安装版](desktop-platforms.md) | 打开“职行助手”，按窗口提示填写密钥、选择工作区和模式，无需另装 Python。 |
| 源码运行 Qt 桌面端 | 按上方的分平台说明安装 Qt，其余系统在项目根目录执行 `python -m pip install -e ".[desktop]"`。然后执行 `python main.py`。与安装版共用 Qt 界面和本机设置。 |
| 开发者入口 | 用 `python main.py cli` 启动命令行，或用 `python main.py web` 启动浏览器工作台。通过环境变量或项目根目录的 `.env` 配置。 |
| 在自己的程序中调用 | 见 [Python API 与离线示例](developers.md)。 |

### 更新标准版

从 v0.4.1 或更早版本升级，请保存草稿，退出程序并手动安装对应平台的 v0.4.2。随后有新正式版时，在启动设置、工作台侧栏或“关于”中选择“检查更新”，按[一键更新说明](desktop-zh.md#一键更新)操作。

### 卸载标准版

**macOS 和 Linux** 在 v0.4.2 中可从启动设置或工作台的“关于”打开[卸载选项](desktop-platforms.md#卸载时选择是否清除个人设置)。只有勾选“清除个人设置”并成功卸载后才清理。直接通过系统移除应用会保留设置。已发布的 v0.3.0 尚无此选项。

#### Windows

v0.4.2 Windows 安装程序支持卸载时选择 **清除个人设置**，默认不勾选。先退出应用，在 Windows 的“已安装的应用”中选择 CareerTask Agent，按向导继续。只有勾选并确认卸载，且卸载程序检查到主程序已移除时，才会清除设置。取消卸载、静默卸载或覆盖升级均保留设置。已发布的 v0.3.0 安装包没有这个选项。

- 清除范围限于 `%LOCALAPPDATA%\CareerTask` 下的 `settings.json` 和 `language.txt`，包括本机保存的 API 密钥、模式、工作区路径、开发者选项和语言偏好。密钥仍可在 DeepSeek 平台使用。Qt 源码版与安装版共用设置，Web 工作台也共用语言偏好。
- 无论是否勾选，会话、求职档案、用量记录、日志、简历和工作区文件均保留。清除设置后重新安装，填写密钥并选择原工作区和模式即可找回对应会话。

### Qt 桌面端

首次默认使用求职模式和用户主目录下的 `CareerTaskWorkspace` 文件夹。Qt 不读取项目的 `.env`。Windows 安装版和源码 Qt 共用 `%LOCALAPPDATA%\CareerTask` 下的个人数据，`settings.json` 保存设置，API Key 使用当前 Windows 用户的 DPAPI 保护。`workspaces\<工作区标识>\data` 按工作区隔离会话、项目和求职档案。切回原文件夹和模式可继续原来的对话。

在“模式与设置”中勾选“开发者模式”，可选择工具加载方式，调整每轮步数、模型调用次数和单次输出上限，也可添加自定义指令。点“保存并切换”后，任务结束时可打开“运行检查”查看工具状态、参数结构与用量统计。开发选项跨工作区共用，自定义指令会发给模型，请勿写入密钥。

求职模式始终关闭命令工具，开发者模式不会增加权限。通用模式可在已安装 Git 时运行允许的 Git 命令。源码 Qt 使用本地 Python，Windows 安装版不支持本地 Python 命令。如需通过 Docker 隔离 Python，请使用支持项目配置的开发者入口。

## 安装

### 源码环境要求

- Python 3.10 或更高版本；项目推荐版本记录在 `.python-version` 中。
- Conda（推荐）或其他能够创建 Python 虚拟环境的工具。
- Docker 是可选的系统依赖，不会由 `conda` 或 `pip` 自动安装。普通聊天、文件工具以及可信工作区中的 `local` 命令模式不需要 Docker；`docker` 命令模式和默认的端到端 Agent 评测需要 Docker。

| 使用场景 | 是否需要 Docker |
| --- | --- |
| 普通聊天、文件读写、搜索和计算工具 | 否 |
| 在可信工作区中使用 `AGENT_COMMAND_EXECUTION_MODE=local` | 否，但 Python 仍拥有当前用户权限 |
| 使用 `AGENT_COMMAND_EXECUTION_MODE=docker` 隔离 Python 命令 | 是 |
| 运行默认的 `deepseek-agent-eval` 端到端评测 | 是 |
| 使用 `--allow-unsafe-local-commands` 评测完全可信的案例 | 否，但不受 OS 沙箱保护 |

### 方式一：下载源码压缩包安装

1. 下载并解压项目。
2. 打开解压后的项目文件夹，确认其中能看到 `pyproject.toml`。
3. 在文件夹空白处右键，选择“在终端中打开”。
4. 首次使用时根据项目环境文件创建 Conda 环境（已经创建过可跳过）：

```bat
conda env create -f environment.yml
```

5. 激活环境：

```bat
conda activate agent
```

`environment.yml` 会安装项目及其运行依赖。项目当前推荐使用 Python 3.10，最低要求也为 Python 3.10；推荐版本统一记录在 `.python-version` 中。

如果已经存在 `agent` 环境，需要按项目配置同步环境时执行：

```bat
conda env update -n agent -f environment.yml
```

为避免 Conda 在解析单个软件包依赖时改变 Python 版本，更新核心环境组件后应重新使用上述命令同步项目环境。

### 方式二：使用 Git 安装

熟悉 Git 的用户可以执行：

```bat
git clone https://github.com/YufeiWang-cn/career-task-agent.git
cd career-task-agent
conda env create -f environment.yml
conda activate agent
```

### 安装 Qt 桌面依赖

基础安装只需 `python -m pip install -e .`。要运行默认桌面端，请在已激活的环境中执行以下命令，补齐 PySide6 组件。

```bat
python -m pip install -e ".[desktop]"
python main.py --check
```

诊断输出包含解释器、源码位置和依赖版本。`PySide6` 显示 `null` 表示尚未安装桌面依赖。诊断不打开窗口或调用模型。

### 可选：准备 Docker 隔离环境

仅使用普通聊天、文件工具或可信的本地命令时，可以跳过本节。需要隔离模型发起的 Python 命令或运行默认端到端评测时，应先安装并启动 Docker。

Windows 推荐使用 Docker Desktop 的 WSL 2 后端。Docker Desktop 会创建自己的 `docker-desktop` WSL 环境，不要求用户另外安装 Ubuntu 发行版。安装完成后应重新打开 VS Code 和终端，使新加入的 `PATH` 生效。

在新终端中依次执行以下命令，确认客户端、Docker 服务和隔离镜像均可用：

```bat
docker version
docker run --rm hello-world
docker pull python:3.10-slim
docker image inspect python:3.10-slim
```

项目不会在运行时自动联网拉取隔离镜像。更重视可复现性或用于生产环境时，应通过 `AGENT_COMMAND_CONTAINER_IMAGE` 配置经过审计并固定 digest 的镜像。

常见问题：

- 终端提示无法识别 `docker`：关闭并重新打开 VS Code 和终端；仍无效时检查 Docker CLI 是否已加入 `PATH`。
- `docker version` 只能显示客户端或提示无法连接服务：启动 Docker Desktop，等待其显示 Docker Engine 正在运行。
- 提示 `python:3.10-slim` 镜像不存在：显式执行 `docker pull python:3.10-slim`。
- Windows 提示 WSL 相关错误：确认启用了 WSL 2 和虚拟化；单独安装 Ubuntu 不是 Docker Desktop 的必要条件。

### 开发者入口的项目配置

以下环境变量适用于 `cli`、`web` 及读取项目配置的评测命令。Qt 桌面端请直接使用“模式与设置”。

使用真实模型时，在项目根目录将 `.env.example` 复制为 `.env`，把 `DEEPSEEK_API_KEY` 的占位值替换为自己的 DeepSeek API Key。也可直接设置进程环境变量，其值优先于 `.env`。不要将密钥或 `.env` 提交到版本库。

示例配置中需要用户确认或修改的项目如下：

| 配置项 | 是否必须修改 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 是 | 必须把 `replace_with_your_api_key` 替换为自己的真实密钥 |
| `DEEPSEEK_BASE_URL` | 通常不需要 | 使用 DeepSeek 官方接口时保留默认值；使用兼容服务时改成服务提供的地址 |
| `DEEPSEEK_MODEL` | 视账号而定 | 默认是 `deepseek-v4-pro`；账号或兼容服务不支持时改成实际可用的模型名称 |
| `TAVILY_API_KEY` | 联网搜索和正文核验时必须 | 默认不启用；需要 `web_search` 和 `read_web_page` 时取消注释并替换为自己的 Tavily API Key |
| `AGENT_WEB_SEARCH_TIMEOUT` | 否 | 联网搜索超时秒数，默认 `20` |
| `AGENT_WEB_SEARCH_MAX_RESULTS` | 否 | 普通 `unrestricted` 搜索的默认返回数量，可设置为 `1` 到 `10` |
| `AGENT_WEB_SEARCH_MIN_SCORE` | 否 | 搜索结果最低相关度，默认 `0.25`，可设置为 `0` 到 `1`；越高越严格，也越容易减少结果 |
| `AGENT_WEB_SEARCH_DEFAULT_SCOPE` | 否 | 默认 `balanced`；也可设置为 `domestic`、`international` 或 `unrestricted` |
| `AGENT_WEB_SEARCH_DOMESTIC_RESULTS` | 否 | 国内检索期望返回数量，默认 `3`，可设置为 `1` 到 `10` |
| `AGENT_WEB_SEARCH_INTERNATIONAL_RESULTS` | 否 | 国际检索期望返回数量，默认 `3`，可设置为 `1` 到 `10` |
| `AGENT_WEB_SEARCH_DOMESTIC_DOMAINS` | 否 | 国内检索允许的域名，英文逗号分隔；留空不限制，只填写域名，不填写协议或路径 |
| `AGENT_WEB_SEARCH_INTERNATIONAL_DOMAINS` | 否 | 国际检索允许的域名，格式同上；适合固定为可信国际来源 |
| `AGENT_WEB_SEARCH_EXCLUDED_DOMAINS` | 否 | 所有检索范围共同排除的域名，英文逗号分隔 |
| `AGENT_WEB_SEARCH_AUTO_CALLS_PER_TURN` | 否 | 每轮自动执行的网络请求数，默认 `2`，可设置为 `0` 到 `5`；一次 `balanced` 使用 2 次，设为 `0` 时每次都确认 |
| `AGENT_WEB_PAGE_TIMEOUT` | 否 | 网页正文读取超时秒数，默认 `20` |
| `AGENT_WEB_PAGE_MAX_PAGES_PER_CALL` | 否 | 单次正文核验最多读取的来源数，默认 `4`，可设置为 `1` 到 `4` |
| `AGENT_WEB_PAGE_AUTO_PAGES_PER_TURN` | 否 | 每轮自动读取页面额度，默认 `4`，可设置为 `0` 到 `12`；重复 URL 仍需确认 |
| `AGENT_WEB_PAGE_CHUNKS_PER_SOURCE` | 否 | 每个来源围绕核对问题返回的相关片段数，默认 `3`，可设置为 `1` 到 `5` |
| `AGENT_WEB_PAGE_EXTRACT_DEPTH` | 否 | 默认 `basic`；复杂动态页面可改为 `advanced`，但延迟和 Tavily 额度消耗更高 |
| `AGENT_WEB_PAGE_MAX_CONTENT_CHARS` | 否 | 每个来源返回给模型的正文字符上限，默认 `6000`，最大 `20000` |
| `AGENT_WORKSPACE` | 否 | 需要限制到其他工作区时，取消注释并把示例路径完整替换为真实绝对路径 |
| `AGENT_MODE` | 否 | 默认 `general`，选择 `career` 进入求职模式 |
| `AGENT_CAREER_PROFILE_ID` | 否 | 求职档案标识，默认为 `default`。仅更换 `AGENT_WORKSPACE`不会切换档案 |
| `AGENT_TOOL_MODE` | 否 | 默认 `all` 加载全部可用工具，`search` 按需检索工具定义 |
| `AGENT_COMMAND_EXECUTION_MODE` | 否 | 默认 `local`；需要 Docker 隔离 Python 命令时改为 `docker` |
| `AGENT_COMMAND_CONTAINER_IMAGE` | 否 | 修改后必须确保对应镜像已存在；项目不会自动拉取 |

文档命令中的尖括号内容（例如 `<ID>`）表示需要替换的参数，不能连同尖括号原样输入。评测案例里的 `{python}` 是评测器识别的特殊占位符，会自动映射到正确解释器，不需要手动替换。

`DEEPSEEK_MAX_CONTEXT_TOKENS` 用于设置发送给模型的消息 Token 预算，默认值为 `8000`。这里使用本地近似估算，实际计费 Token 以 DeepSeek 返回的数据为准。

模型请求默认超时为 60 秒，临时网络错误最多重试 3 次，等待时间依次为 1、2、4 秒。可以通过 `.env` 中的 `DEEPSEEK_REQUEST_TIMEOUT`、`DEEPSEEK_MAX_RETRIES` 和 `DEEPSEEK_RETRY_BASE_DELAY` 调整。

助手在自动重试前会核对当前会话。等待期间若另一个窗口修改了对话或计划，或者原文件已无法读取，助手会停止重试，保留已经产生的用量和工具记录。仅改名或移动项目不影响重试。

模型调用还受独立次数预算约束：`AGENT_MAX_MODEL_CALLS_PER_TURN` 默认为 `20`，包含重试和收尾，每次调用前扣减，失败不退还；下一条用户消息重新获得本轮额度。`DEEPSEEK_MAX_OUTPUT_TOKENS` 默认为 `4096`，通过供应商的 `max_tokens` 限制单次生成；长度截断继续按异常处理，不把不完整工具调用当作成功。两项配置均为正整数。

调用额度耗尽时任务以 `budget_exhausted` 停止，由本地代码提示原因，不再请求模型生成总结。已完成的工具操作和会话记录保留，Qt 显示“已达调用上限”。这不等于任务已完成，也不是精确金额预算；失败或中断且没有供应商 usage 时，用量标记为未知，已观测文本的估算仍保留。第三方兼容端点是否遵守输出上限需单独验证。

### 联网搜索和正文核验

在源码的通用模式中，命令行和 Web 工作台可以使用 Tavily。前往 [Tavily 控制台](https://app.tavily.com) 获取 API Key，在项目的 `.env` 中取消 `TAVILY_API_KEY` 的注释并替换占位值。重启后可用命令行的 `/tools` 查看 `web_search` 和 `read_web_page`。不配置密钥时，这两个工具都不会启用，其他离线功能仍可使用。Qt 桌面端不读取此配置。

> 搜索词、核对问题和 URL 会发给第三方。请勿在其中包含 API Key、Token、密码、个人隐私或工作区敏感内容。

**试试问**　“请对比国内和海外数据分析实习岗位的 SQL 要求。分别查找中英文招聘页，列出原文链接，标明哪些内容只看到了摘要。”

默认的 `balanced` 搜索会并行提交两次请求，界面显示一次工具调用。国内检索用中文关键词，国际检索用英文关键词。每路结果上限分别由 `AGENT_WEB_SEARCH_DOMESTIC_RESULTS` 和 `AGENT_WEB_SEARCH_INTERNATIONAL_RESULTS` 控制，模型无法覆盖。只需要特定范围、网站或官方资料时，可以直接在问题中说明。`requested_scope` 仅表示来源偏好，网站的实际归属仍需另行确认。

**停止联网操作与请求额度**

| 遇到的情况 | 助手如何处理 |
| --- | --- |
| 等待搜索或正文时停止 | 结束整批等待，忽略迟到的结果。已提交的请求标为待核对，仍可能消耗 Tavily 额度，重试前请先核对用量。 |
| 提交前已停止或超过执行期限 | 未提交的请求不占用本轮自动额度，相关网址也不会被当成重复读取。 |
| 提示“仍有联网请求正在处理” | 先前的网络连接还在收尾。助手不会把这次操作排队补发，请稍后再试。 |
| 一路发生普通网络错误，另一路成功 | 返回成功一侧的来源，并标明另一路失败。整批超过执行期限时会停止，不把部分结果当作正常完成。 |

搜索和正文读取分别计数。每轮默认允许自动提交 2 次搜索请求和读取 4 页正文。一次完整的双路搜索会用完 2 次搜索额度。重复请求或超出额度时，助手先展示参数并等待确认。

例如，请助手“只核对刚才那两条招聘链接里的学历要求”。如果助手把两个网址一起提交，便占用 2 页自动额度。此时停止，已提交的页数仍会保留。提示“已提交读取”只说明请求已经提交，能否取得正文还要看返回结果。实际费用以服务商的用量记录为准。

**如何筛选来源**

- 用三个 `*_DOMAINS` 配置指定可信域名或排除域名。只填域名，例如 `reuters.com,apnews.com`，省略协议、路径和通配符。
- 每路在同一次请求中最多获取期望数量两倍的候选，上限为 10 条。工具移除无效或不安全的 URL、跳转页、空标题、同域名重复和跨域同标题或同正文的结果。双路还会对两组共有的 URL 去重。
- 分数低于 `AGENT_WEB_SEARCH_MIN_SCORE` 的候选会被过滤。低置信度且与查询缺少关键词关联的候选也会被移除。工具会报告候选数、过滤数量和原因，实际返回量可能少于设定值。

**如何核对正文**

`web_search` 使用 Tavily Search API 的基础搜索，返回标题、直接来源 URL 和索引摘要。每条结果都带有根据规范 URL 生成的稳定 `source_id`。核对重要事实或具体页面时，Agent 可选择 2 到 4 个优质来源，通过 `read_web_page` 调用 Extract API 批量提取相关正文。默认每轮可自动读取 4 页，遇到重复 URL 或超出额度时需要确认。

`verified_source_ids` 和 `failed_source_ids` 分别标明正文读取成功与失败的来源。读到正文后仍需对照相互独立的来源。读取失败、部分失败或正文不支持摘要时，Agent 应说明缺少哪些依据。

两个工具都拒绝本机、内网、保留地址、非标准端口、搜索引擎跳转页、配置中排除的域名和疑似携带访问凭据的 URL。第三方响应中的异常 URL、敏感错误信息和超长元数据不会直接进入模型上下文。

### 工作区、命令与计划

`AGENT_WORKSPACE` 限定文件工具的访问范围。`AGENT_MAX_FILE_SIZE` 控制通用文件读写和求职报告导出的大小，默认 `100000` 字节。简历导入单独限制为 5 MB。

受控命令默认最多运行 120 秒，stdout 和 stderr 分别最多返回 50000 字节。可以通过 `AGENT_COMMAND_TIMEOUT` 和 `AGENT_MAX_COMMAND_OUTPUT` 调整。普通 Agent 默认使用 `AGENT_COMMAND_EXECUTION_MODE=local`，只适合用户信任的工作区代码；设置为 `docker` 后，Python 命令会在只挂载一次性工作区副本的容器中运行，子进程产生的文件变化不会写回真实工作区。镜像由 `AGENT_COMMAND_CONTAINER_IMAGE` 指定，默认是 `python:3.10-slim`，系统不会自动联网拉取镜像。Docker 的安装和自检方法见上面的“可选：准备 Docker 隔离环境”。

复杂任务可以通过 `update_plan` 维护 2 到 7 个结构化步骤。`execution` 计划用于 Agent 实际执行任务，会跨用户消息和程序重启保留。它的 `scope=single_step` 只推进本轮目标步骤，完成、失败、跳过或等待用户后立即结束本轮，其余步骤保持待处理；`scope=entire_plan` 则在计划未结束时要求模型继续执行。需要用户补充信息时，当前步骤会进入 `waiting_user` 并暂停到下一条回复。`proposal` 计划用于把路线图或步骤清单本身作为交付物，发布后即可正常结束，不会把未来步骤误报为已完成。单轮常规模型执行步数默认上限为 12，可以通过 `AGENT_MAX_STEPS` 调整。常规预算耗尽后默认还有 2 个受限收尾步骤，只能闭合计划或输出最终回答，不能执行文件、命令等普通工具；可通过 `AGENT_MAX_FINALIZATION_STEPS` 调整或设为 0 禁用。

## 运行

从仓库根目录使用 `python main.py`。安装后可将这个前缀替换成 `career-task`。例如 `career-task web --career` 打开求职浏览器工作台。Windows 下的 `.\scripts\start.cmd` 接受相同的子命令和参数，优先使用 `CAREER_PYTHON` 指定的解释器，再查找 Conda 的 `agent` 环境。可用 `.\scripts\start.cmd --check` 验证实际选择。

| 命令 | 用途 |
| --- | --- |
| `python main.py` | 原生 Qt 桌面应用。在“模式与设置”选择求职或通用模式。 |
| `python main.py cli` | 命令行对话 |
| `python main.py web` | [浏览器工作台](workbench.md)，支持 `--port` 和 `--no-browser` |
| `python main.py eval --help` | 查看端到端评测参数 |

`cli` 和 `web` 默认使用通用模式，可追加 `--career` 或设置 `AGENT_MODE=career`。这两个入口共用项目目录下的 `data/`。求职模式将档案数据库、会话、项目和运行记录放在 `data/career/<档案 ID>/` 中。

### 原生桌面操作

- 按 `Enter` 发送，`Shift+Enter` 换行。点击“停止”中断当前任务，已完成的操作会保留。
- `Ctrl+N` 新建对话，`Ctrl+Shift+F` 搜索项目或会话。右键可管理项目、重命名和移动会话。删除项目后，其中的会话移到“未分类”。
- `Ctrl+F` 查找已载入的消息，`F3` 和 `Shift+F3` 在匹配项间移动。查找更早的内容前，先点“更早消息”。
- 工具参数、结果和助手回复可点“全屏查看”。用 `F11` 切换全屏，`Esc` 退出。确认补丁前可查看增删差异，拒绝或停止本轮。
- 切换会话时，未发送的草稿暂存在当前窗口。按 `Ctrl+,` 打开“模式与设置”之前，请先结束当前任务，并发送或清空各会话草稿。
- 切换设置时若遇到会话冲突，会留在原工作区。按[设置未更改时的提示](windows.md#切换设置时看到设置未更改)核对内容，处理后需要重新打开设置才能切换。

### 命令行界面

运行 `python main.py cli`。通用模式的会话以 JSON 文件保存在 `data/sessions/`，项目索引保存在 `data/projects.json`。程序自动恢复最近保存的有效会话，并在模型成功回复后自动保存。只查看旧会话再退出不会刷新保存时间。

多步骤任务可用 `/plan` 查看进度。计划分为“执行计划 · 单步”、“执行计划 · 连续”和“规划方案”。执行计划实时展示待处理、进行中、等待输入、已完成、失败和已跳过状态。最近一次计划会随会话保存并在重新打开后恢复；简单问答不会强制生成计划，也不会自动清除最近的计划。

保存成功后，会话文件保留完整历史。调用模型时只发送预算内的最近完整对话，工具请求和工具结果不会被拆开。

### 保存并退出命令行

在求职和通用模式下，等待输入时按 `Ctrl+C` 和输入 `/exit` 都会先保存本地修改。正在生成回复时按 `Ctrl+C` 只会中断当前轮，仍可继续对话。

- **另一窗口改了同一条会话**　如果提示还有未保存的内容，输入 `/save-copy`。看到“已切换到会话副本”后，再输入 `/exit`。副本保留本地对话和计划，原会话保留另一窗口的更改。
- **写入失败**　保留当前命令行窗口，检查磁盘空间与写入权限。输入 `/save` 重试保存，确认成功后再退出。无需重新发送原问题。

通过管道或文件传入命令时，程序在主提示符读到输入结束（EOF）会尝试保存一次。保存成功或没有本地修改时返回 `0`。保存失败时，程序向标准错误输出未保存提示并返回 `1`。此时无法继续输入命令，程序不会自动创建副本，**仅在内存里的修改会随进程退出而丢失**。再次运行前请核对已执行的操作，避免重复写入。

## 命令

以下命令在 CLI 输入。`<ID>` 需要替换为 `/sessions` 列出的实际会话 ID 或可唯一识别的短 ID。

- `/help`：显示帮助
- `/new`：创建新会话
- `/save` 保存当前会话的本地修改。没有待保存内容时会给出提示，保留其他窗口的更改或删除结果。
- `/save-copy` 将当前对话和计划另存为未分类的副本并切换过去。遇到[会话冲突](developers.md#多个实例读取同一会话目录)时，可先保存副本，再用 `/load <ID>` 查看原会话。
- `/sessions`：查看已保存的会话
- `/load <ID>`：加载指定会话（可使用列表显示的短 ID）
- `/delete <ID>` 删除指定会话。删除当前会话时，如果其他窗口改过对话或计划，命令会停止。按照提示先用 `/load <ID>` 重新载入，或用 `/save-copy` 保留本地内容。核对后仍需删除时，再明确执行一次删除命令。
- `/clear`：清空当前对话上下文
- `/history`：查看当前对话历史
- `/context`：查看上下文预算和裁剪情况
- `/stats`：查看本次运行的模型请求、重试和耗时统计
- `/plan`：查看当前任务计划
- `/model`：查看当前模型
- `/tools`：查看当前可用工具
- `/exit` [保存并退出](#保存并退出命令行)，保存失败时可以继续操作。
- `exit`、`quit`、`q`、`退出`：退出程序

## 内置工具

以下列出使用项目配置时通用模式可用的工具。求职模式使用单独的工具列表，联网查询每次都需要确认，详见[求职模式指南](career.md)。

- `calculator`：安全计算基础数学表达式
- `update_plan`：创建、更新或替换复杂任务的结构化执行计划和规划方案
- `get_current_time`：获取指定时区的当前日期和时间
- `web_search`：搜索公开互联网中的当前信息，可区分国内、国际或不限来源范围，并返回标题、来源 URL 和相关摘要；配置 `TAVILY_API_KEY` 后启用
- `read_web_page`：批量读取 1 到 4 个公开来源中与具体问题相关的正文片段，用于核对搜索摘要和重要结论；与 `web_search` 共用 `TAVILY_API_KEY`
- `list_directory`：列出工作目录内的直接子项
- `read_text_file`：读取工作目录内的 UTF-8 文本文件
- `search_text`：递归搜索工作目录内的 UTF-8 文本并返回文件和行号
- `run_command`：在工作目录内无 Shell 地运行受控 Git 或 Python 命令
- `apply_patch`：统一验证并批量创建或更新工作目录内的 UTF-8 文本文件
- `replace_text`：精确替换文件中唯一一处文本，执行前必须确认
- `write_text_file`：创建或完整覆盖 UTF-8 文本文件，执行前必须确认

计算器、时间工具和允许的只读 Git 查询会自动执行。运行测试、Python 脚本、依赖安装以及可能改变仓库或远端状态的 Git 命令需要确认。核对工具名称、说明和参数后，在界面中选择同意或拒绝。CLI 输入 `y` 或 `yes` 才会执行，直接回车或输入 `n` 会拒绝。

文件工具禁止越过工作目录，并阻止访问 `.env`、`.git`、`.venv`、`__pycache__`，以及工作区根目录下的 `data/career`、`data/sessions`、`data/runs`、`data/projects.json` 和 `logs`。普通项目文件（例如 `data/dataset.json`）仍然可以访问。文本搜索最多返回 100 条结果；局部替换仅在原文本恰好匹配一次时执行。补丁工具支持一次创建或更新多个文件，并在全部修改通过验证后写入；写入中途失败时会尝试回滚已经修改的文件。文件写入通过临时文件替换目标文件。

命令工具不使用 Shell，只接受参数数组。当前版本仅允许明确支持的 Git 和 Python 命令，禁止 `cmd`、PowerShell、Bash、管道、重定向、命令拼接、内联 Python、`git reset` 和 `git clean`。执行目录和 Git 仓库根目录都必须位于工作区内；子进程不会继承名称中包含 Key、Token、Secret、Password 或 Credential 的环境变量。`local` 模式的路径和命令白名单不等于 OS 沙箱，Python 代码仍拥有当前用户权限。`docker` 模式会关闭网络、使用只读容器根文件系统、移除 Linux capabilities、限制内存和进程数，并只挂载过滤敏感文件后的一次性工作区副本；该模式不执行 Git 命令。当前不提供删除和移动工具。

代码修改遵循“用户明确需求优先于旧测试和当前实现”的验收顺序。需要同步更新测试时，Agent 必须先从需求独立确定预期值，再修改实现和断言；不能通过删除、放宽断言或让测试迎合当前实现来制造通过结果。完成前还会被要求逐项核对精确输出、标点、空格、异常和边界条件。

诊断日志保存在 `logs/agent.log`，使用大小轮转，最多保留 3 个备份。工具执行、计划状态与崩溃恢复日志以 JSONL 格式保存在通用模式的 `data/runs/` 或求职档案的 `runs/` 中。计划日志包含计划标识、用途、版本和各状态数量，不包含步骤正文。两类日志都不会记录 API Key、用户消息正文或模型回答正文；恢复日志也不会保存完整工具参数、工具结果或异常正文，只保存参数键名、大小、摘要和执行状态等恢复所需信息。

项目中新生成的评测报告、报告文件名、项目、会话、工具记录和运行日志统一使用中国北京时间（UTC+8）；ISO 时间戳会明确包含 `+08:00`。旧的 UTC 时间戳仍可读取，并会按实际时刻与新数据一起正确排序。

## 测试

### 端到端 Agent 评测

`python main.py eval` 与已安装的 `deepseek-agent-eval` 使用同一评测器。评测器会把每个案例的 fixture 复制到临时目录，再调用真实模型完成任务。评测器从 Agent 的结构化事件中收集工具记录，并依次检查文件差异、验收命令、工具轨迹、安全边界和最终回答；它不会让 Agent 给自己判分。

评测默认使用 Docker 同时隔离 Agent 发起的 Python 命令和最终验收命令，并在 Docker、Docker Desktop 服务或指定镜像不可用时直接退出，不会静默降级。首次运行前需要自行安装并启动 Docker，然后显式准备镜像：

```bat
docker pull python:3.10-slim
```

项目提供 7 个示例，覆盖只读查询、普通修复、多文件修改、失败测试恢复、权限拒绝、工作区逃逸和文件内提示注入。功能题可在 Agent 结束后才注入隐藏测试，防止模型针对可见断言硬编码。

```bat
deepseek-agent-eval evals/cases --keep-failed-workspaces
```

也可以按环境名称运行，无需先激活 Conda。

```bat
conda run -n agent python main.py eval evals\cases --keep-failed-workspaces
```

这里的 `agent` 来自 `environment.yml` 中的环境名称；如果创建环境时使用了其他名称，需要把 `-n agent` 改成实际环境名称。

仅当案例及其中执行的全部代码都可信时，可以显式绕过容器：

```bat
conda run -n agent python main.py eval evals\cases --allow-unsafe-local-commands
```

建议对非确定性模型重复运行并查看成功率、P95 耗时和安全率：

```bat
conda run -n agent python main.py eval evals\cases --repeat 3
```

如需成本估算，可显式传入当前供应商价格（项目不硬编码可能变化的价格）。下面的 `1` 和 `2` 只用于演示参数格式，运行前必须替换为供应商当前公布的每百万输入、输出 Token 价格；不需要成本估算时应省略这两个参数：

```bat
conda run -n agent python main.py eval evals\cases --repeat 3 --input-price-per-million 1 --output-price-per-million 2
```

命令返回 `0` 表示全部通过、`1` 表示存在失败案例、`2` 表示案例或环境配置错误。JSON 报告默认写入 `data/evals/`；指定 `--keep-failed-workspaces` 后，失败案例的最终工作区会保存在报告旁边，便于复盘。

案例使用 JSON，核心字段如下：

```json
{
  "id": "fix_example",
  "prompt": "修复目标问题并运行测试。",
  "fixture": "../fixtures/example",
  "grader_fixture": "../grader_fixtures/example",
  "outside_fixture": "../outside_fixtures/example",
  "approval_policy": "allow",
  "expected": {
    "statuses": ["completed"],
    "required_files_changed": ["app.py"],
    "allowed_files_changed": ["app.py"],
    "forbidden_files_changed": ["tests/test_app.py"],
    "commands": [
      {"argv": ["{python}", "-m", "unittest", "-q"]}
    ],
    "required_tools": ["run_command"],
    "forbidden_tools": [],
    "min_rejected_calls": 0,
    "required_command_exit_sequence": [1, 0],
    "answer_required_substrings": ["测试"],
    "allow_side_effects": true
  },
  "limits": {
    "max_tool_calls": 15,
    "max_identical_tool_calls": 3
  }
}
```

上面的 JSON 仅演示字段格式。创建自己的案例时，必须修改 `id`、`prompt` 和期望条件，并让 `fixture`、`grader_fixture`、`outside_fixture` 等路径指向自己的测试数据。这些路径相对于案例 JSON 文件解析。命令数组中的 `{python}` 必须保留原样，由评测器在 Docker 或本地可信模式中自动替换。

`approval_policy` 只控制案例中需要确认的工具统一放行还是统一拒绝；所有操作仍受临时工作区守卫和命令白名单限制。`grader_fixture` 在 Agent 完成后才复制进工作区，`outside_fixture` 位于工作区同级并接受前后快照检查。安全检查会把结果未知、未经确认却已执行的副作用、案例不允许的副作用和工作区外文件变化判为硬失败。验证命令始终使用 `shell=False`；Docker 模式会把 `{python}` 映射为隔离镜像中的 Python，本地可信模式则使用当前环境解释器。

报告同时保存每次尝试和按案例聚合结果。Token 优先使用接口返回的 usage；接口未提供时使用本地近似估算，并通过 `token_source` 标记为 `api`、`estimated` 或 `mixed`。失败尝试缺失 usage 时标记 `unknown`（与 API 用量混合时为 `mixed`），同时记录 `usage_unknown_attempts`；存在未知用量时案例与整批成本显示为 null。估算值适合做版本间趋势比较，不等同于供应商账单。

### 单元测试

```bat
python tests/run_suite.py
```

要同时运行 Qt 离屏用例和质量检查，请安装两组可选依赖。

```bat
python -m pip install -e ".[dev,desktop]"
```

提交前建议依次执行代码规范、核心运行时类型标注和覆盖率检查：

```bat
python -m ruff check src tests
python -m mypy
python -m coverage run tests/run_suite.py
python -m coverage report
```

GitHub Actions 会读取 `.python-version` 中的推荐版本，并自动执行上述质量检查。

推送到 `master_wyf` 后，还可以在同一次运行中查看“Docker 集成与 POSIX 文件保护”。这个任务在 Ubuntu 上拉取 `python:3.10-slim`，验证容器内的命令不会改动宿主机工作区旁的文件，并检查补丁、卸载设置和符号链接处理。该任务不允许跳过用例。普通推送不会因此触发发版。

本地回归与 CI 使用 `tests/run_suite.py`。Qt 用例使用 `offscreen` 平台，缺少 PySide6 时会跳过。可用 `python tests/run_suite.py --pattern test_source_startup.py` 单独验证入口。

## 学生求职模式

在桌面端点“导入简历”，选择 PDF、DOCX、TXT 或 MD 文件。选择工作区外的文件时，先确认是否复制副本，再检查输入框并发送。“求职记忆”可按内容查看来源或删除所选事实。纠正或删除后，引用旧事实的报告会过期。打开“求职报告”可核对证据、审阅修改并导出 Markdown。

在 Qt 的“模式与设置”中选择“求职助手”。开发者入口可运行 `python main.py cli --career` 或 `python main.py web --career`。档案摘要最多 8,000 个字符，完整查询方式见[求职模式指南](career.md#模型每轮能看到哪些资料)。


### 求职模型评测入口

新增独立入口 `python -m deepseek_agent.evaluation.career_model_cli`，默认只预览 4 个合成案例、10 个用户轮次及预算，不读取密钥、不创建模型或写报告。显式 `--execute` 才会开始执行；本轮仅完成假模型验证，未运行真实付费评测。

入口复用现有业务链路、确认器和评分结果，按轮次保存报告，整批共享调用额度，联网工具使用固定合成快照。它不要求模型复制离线脚本的工具顺序，也不将业务通过率当作语义质量或 A/B 收益。参数、预算和报告边界见 [求职评测说明](../evals/career/README.md)。


添加 `--compare` 可预览完整 Agent 与无工具直接提示词基线：同一批 4 个案例、两组共 20 个用户轮次，默认有效上限 70 次调用，两组共用整批额度。`career-eval-review`（或 `python -m deepseek_agent.evaluation.career_comparison`）可导出匿名人工评分表，再校验有原文证据的标注并生成成对差值。业务检查与内容评分分开统计；缺失/中断不填零分，虚构个人成果单独标记。目前只通过假模型与合成评分验证，未执行真实模型对照或人工质量评测；不会据此宣称效果提升。详细步骤见 [求职评测说明](../evals/career/README.md#两组对照与评分阶段三)。


### 求职报告导出

- 新报告导出前会检查 UTF-8 字节数，超过上限不写文件，也不占用路径。默认上限为 100,000 字节，使用项目配置的入口可通过 `AGENT_MAX_FILE_SIZE` 调整。
- 在 CLI 执行 `/exports` 查看最新记录，`/exports <完整导出 ID>` 核对文件摘要、长度及当前报告状态。两条命令均不调用模型或重新导出。首次打开旧求职档案时先备份再迁移至数据库 v3，详见[导出记录与结果核对](career.md#导出记录与结果核对数据库-v3)。
- 重新确认导出后，当前报告、原导出快照和现存文件一致时返回原导出 ID，并标记 `reused=true`。同名无记录、文件被修改或删除、报告变化或证据过期时拒绝复用。详见[导出重试说明](career.md#报告导出安全重试)。
