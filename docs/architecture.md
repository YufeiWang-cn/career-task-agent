# 职行助手 · CareerTask Agent 架构

[Windows 安装版](windows.md)和源码默认入口使用 PySide6 的 Qt Widgets 原生桌面应用。Qt、经典 Tk、浏览器和命令行共用 Agent 运行时及求职业务接口。各入口负责接收操作、展示进度和征求许可。运行时协调模型、工具和会话。求职模式将事实及其依赖保存在本机 SQLite 数据库（档案格式 v3）。见 [Python API](developers.md)、[工作台](workbench.md)、[求职助手](career.md)与[历史验证记录](history.md)。

源码的 `python main.py` 与安装后的 `career-task` 都由 `launcher.py` 选择入口。默认加载 `desktop.app`，指定 `classic`、`web`、`cli` 或 `eval` 则只加载相应模块。`--check` 单独报告解释器、源码与依赖。Windows 脚本 `scripts/start.cmd` 负责先选择解释器。

## 调用与依赖

```text
Qt → desktop/app.py → desktop/window.py ───┐
浏览器 → web/server.py → web/controller.py ─┤
CLI / 经典 Tk ─────────────────────────────┴─→ Agent → bootstrap.assemble_runtime
                                                │
                                          AgentRuntime
                                      ┌─────────┼──────────┐
                                   模型网关   计划与会话   ToolExecutor
                                                            │
界面直接查询 ─────────────────→ CareerApplication ←── 求职工具适配器
                                    │
                              CareerUseCases
                              │            │
                          领域规则    CareerRepository
                                           │
                                SqliteCareerRepository
```

## 模块职责

| 模块 | 职责 |
| --- | --- |
| `desktop/app.py`、`desktop_profile.py`、`desktop_secrets.py` | Qt 应用启动、工作区隔离、设置切换及 Windows 密钥保护 |
| `desktop/window.py`、`desktop/sidebar.py`、`desktop/transcript.py` | 主窗口、会话与项目导航、历史分页和流式消息展示 |
| `desktop/quick_actions.py` | 按可用宽度分配快捷按钮和“更多”菜单，复用同一操作与禁用状态 |
| `desktop/bridge.py`、`desktop/viewer.py` | 在线程间传递审批请求，在主线程展示参数和补丁差异 |
| `developer_config.py`、`desktop/settings.py`、`desktop/inspection.py` | 校验并应用开发选项，展示运行统计、工具状态和参数结构 |
| `presentation/inspector.py` | 为 Qt 与经典 Tk 创建只读快照，核对轮次所属会话，区分单轮调用和运行累计 |
| `desktop/career.py`、`ui/` | Qt 与经典 Tk 分别实现简历、事实和报告窗口 |
| `career/resume_selection.py`、`career/presentation.py` | 两种桌面界面共用的简历路径检查、确认复制、审阅状态和版本化证据展示 |
| `web/static/` | 界面布局、按帧合并流式文本、渲染计划和审批窗口 |
| `web/server.py` | 绑定回环地址，检查来源和临时凭据，分发静态资源、JSON 与 NDJSON |
| `web/controller.py` | 串行化会话操作，投影允许展示的事件字段，匹配一次性审批决定 |
| `agent.py` | 保留 `Agent(settings, ...)`、历史方法和异常导入路径；委托装配与运行 |
| `bootstrap.py` | 应用级依赖装配；选择具体模型、存储和业务扩展 |
| `runtime/engine.py` | 模型/工具循环、计划边界、中断记录和会话保存；不直接导入求职或界面模块 |
| `runtime/interruption.py` | 定位中断批次中未处理的工具请求，根据结构化状态生成会话摘要 |
| `runtime/contracts.py` | 不可变 `RunContext` 与业务上下文扩展协议 |
| `runtime/tool_feedback.py` | 根据本轮工具状态给出纠错提示，识别重复失败、拒绝及结果未知的请求 |
| `runtime/tool_history.py` | 核对已保留的工具记录，为 Qt、Web 和 Python 提供同一套分页状态 |
| `tools/discovery.py` | 在当前模式允许的目录中检索工具，控制每次请求需要携带的定义 |
| `career/commands.py` | UI 和工具共用的类型化命令与确认策略 |
| `career/application.py` | 业务命令分发、确认前置条件、用户输入来源检查、导出协调 |
| `career/use_cases.py` | 事实修订、报告校验、审阅和召回；通过事务协议操作数据 |
| `career/domain.py` | 纯校验与依赖规则；不包含 SQL、模型或界面对象 |
| `career/ports.py` | 事务、文档读取与报告导出协议 |
| `career/context.py` | 按问题相关度选择当前事实，按实际 JSON 长度分配档案、材料和索引空间 |
| `career/rendering.py` | 从已取得的数据快照生成 Markdown，不访问数据库 |
| `career/tool_adapters.py`、`career/tools.py` | 模型工具参数到业务命令的转换、schema 和白名单 |
| `career/service.py` | 本地求职扩展的兼容装配桥接、每轮上下文及缓存 |
| `infrastructure/sqlite_career.py` | SQLite v3 表结构、v1/v2 备份迁移、SQL、事务提交与回滚 |
| `infrastructure/local_reports.py` | 将工作区文件上限传给导出用例，写入时复核大小并排他创建文件 |
| `career/store.py` | 兼容 `CareerStore(path)`；新的业务代码依赖用例和存储协议 |

`CareerService.current_user` 保留为兼容属性，含义是“本轮用户原话”，并非身份。运行时现在显式绑定包含 profile/session/run/turn 标识与用户输入的 `RunContext`。每个 Agent 拥有自己的服务实例，不能作为多用户共享实例使用。

## Ubuntu 桌面包的依赖检查

[Linux 构建脚本](../packaging/linux/build.py)在打包时通过 [PyInstaller 钩子](https://pyinstaller.org/en/stable/hooks.html)收集 QtGui 依赖。[项目钩子](../packaging/linux/hooks/hook-PySide6.QtGui.py)沿用默认收集结果，仅对图像目录的 `libqtiff.so` 读取 ELF 动态段。只有 `DT_NEEDED` 明确列出 `libtiff.so.5` 时才跳过这个可选插件。筛选依据是插件的实际依赖，换用兼容版本后同一处理器也能保留 TIFF 支持。

`check_qt_plugins` 要求离屏、XCB 和 ICO 插件存在。它同时检查随包的 Wayland 平台插件和所有图像格式插件，先比对 ELF 目标架构，再以包内运行库目录为优先搜索路径调用 `ldd`。打包前、解包后以及托管运行器安装后共用这一步。运行器预装的系统库也能参与解析，因此仍需在目标系统上确认安装依赖是否齐全。详见[维护者构建指南](desktop-packages.md#ubuntu-图像插件)。

## 配置与存储

`workspace_root` 限定文件工具的工作区，`storage_root` 决定应用数据的位置。默认存储按下表选择。

| 入口 | 配置 | 数据根目录 |
| --- | --- | --- |
| Qt 安装版和源码 Qt（Windows） | `%LOCALAPPDATA%\CareerTask\settings.json`，不加载项目 `.env` | `%LOCALAPPDATA%\CareerTask\workspaces\<工作区标识>\data` |
| `web`、`cli`、`classic` | 进程环境变量和项目 `.env` | 项目下的 `data/`，不随 `AGENT_WORKSPACE` 改变 |

Qt 按规范化后的工作区绝对路径计算标识。切换工作区会分别加载会话和档案，密钥与开发者选项仍共用。个人数据目录在 macOS 为 `~/Library/Application Support/CareerTask`，Linux 使用 `$XDG_DATA_HOME/career-task-agent`，默认 `~/.local/share/career-task-agent`。只有 Windows 使用当前用户的 DPAPI 保存 API Key，其他平台需在启动时填写。工作区不能与个人数据目录重叠，安装版还会检查程序目录。

三种桌面构建共用 `packaging/desktop.py` 和 `packaging/notices.py`。各自的打包脚本在目标系统上运行，按实际动态库检查 Qt 模块与源码清单。更新检查按系统和处理器选择对应的 DMG 或 DEB，保留原有通用 DMG、AppImage 和 Windows EXE 的命名兼容性。GitHub Actions 的[手动构建](desktop-packages.md)不会修改 Releases。

桌面入口仅在 `--self-check` 时加载[离线聊天自检](../src/deepseek_agent/desktop/sdk_check.py)。自检给 `DeepSeekModel` 注入带内存传输的 SDK 客户端，分两次返回模拟的 SSE 数据。第一轮把计算参数拆成两片，Agent 执行唯一注册的计算器。第二轮核对调用 ID、工具结果、协议字段、可见文本和两次用量。传输不兼容时自检失败，不会回退到网络。普通启动仍在第一次请求时按需创建客户端。

通用模式在数据根目录保存 `sessions/`、`projects.json` 和 `runs/`。求职模式在 `career/<档案 ID>/` 下保存同名内容和 `profile.sqlite3`。简历副本及导出报告保存在用户工作区。

`JsonSessionStore` 接管刚从磁盘解码的 JSON，省去一次消息树复制。直接调用底层存储的 `list_sessions()` 会读到共享缓存，内部调用方只读这些对象。`SessionCoordinator` 在恢复最近的会话时先复制缓存项，加载指定会话时直接接管独占消息。向应用返回当前会话时，`Session.snapshot()` 复制嵌套消息，复用不可变字符串和任务计划。

Qt、经典 Tk、Web 和命令行通过 [`list_sessions(include_messages=False)`](developers.md#读取会话列表和修改标题) 刷新会话列表，避免复制所有历史正文。首次扫描或文件变化后，存储层仍需解析对应文件。运行时读取当前会话 ID、标题和计划时直接取单个字段。

会话列表缓存使用设备号、文件标识、长度、修改时间和 `ctime` 判断文件是否变化。命中时只查询文件状态。未命中时从同一文件句柄取得状态和正文，解析后再与路径指向的文件核对。这样可以识别[另一个实例](developers.md#多个实例读取同一会话目录)用相同长度和修改时间的新文件替换旧文件的情况。

遇到替换最多重读一次。连续变化时本次可能显示刚读到的版本，下次刷新会重新核对。无法取得文件标识时不缓存本次结果。缓存锁只保护字典，较慢的读取不会覆盖另一轮刷新已更新的条目。保存或删除成功后才让本实例的对应缓存失效。外部程序在原文件上直接改写且保留全部状态字段时，列表可能无法感知变化。

目录扫描和指定 ID 加载共用 `JsonSessionStore._read_session()`。读取时检查根对象、首条系统消息、工具调用字段、计划和文件名对应的 ID。消息列表内部的容器嵌套上限为 128 层，避免解码成功后在复制消息时超过递归限制。字符串里的 JSON 工具参数不计入容器深度。

扫描时只缓存通过校验的会话。单个文件异常时记录不含文件路径、正文或计划参数的警告，继续选择最近保存的有效会话。指定 ID 加载失败会抛出 `SessionStoreError`。协调器先检查目标文件，再保存当前对话中待写入的修改。重载当前 ID 时，若本次写入了本地修改，就保留刚保存的版本。否则用读到的磁盘版本恢复消息和计划，并重新核对工具状态。

`Conversation` 追加完整消息，回滚时移除末尾的消息。消息入列后不再原地修改。`SessionCoordinator` 在恢复或保存成功后记住消息数、末条消息对象和不可变计划。只读退出或失败轮次完整回滚后，三者都没变化，就跳过消息复制和文件写入。即使消息总数相同，末条换成新对象或计划单独变化仍会触发保存。

改名和移动会话会从磁盘读取最新内容，但不会替换正在使用的对话，因此不更新这三个判断依据。协调器保留上次真正载入或写入的会话作为比较依据，避免重命名掩盖其他窗口追加的消息。

### 多窗口会话冲突

`Agent.chat()` 在会话互斥区内先核对磁盘。此时发现冲突会抛出 `SessionConflictError`，不启动轮次，上轮结果保持不变。Qt 和 Web 根据 `during_turn` 区分发送前拒绝和运行中断，根据回滚后的 `pending` 决定是否提供另存入口。

进入轮次后，每次开始模型步骤、调度工具请求和写入 `tool_started` 日志之前都检查会话。最后一次检查在工具请求回调和审批返回后进行。发现冲突时，`ToolExecutionBlocked` 将原因和审批信息交回运行时，阻止本批后续请求。只有 `confirmation_requested` 的操作不会在重启时被误报为结果未知。

一个模型步骤可能包含多次请求。首次尝试由 `AgentRuntime` 检查会话，后续尝试通过 `RetryingChatModel.stream(before_retry=...)` 在退避后重新检查，即使等待时间为零也会执行。检查在单轮和共享额度扣减之前完成，检查前后均响应停止信号。重试层无需访问会话存储，也不会在每个文本分片上查询磁盘。

检查抛出的 `SessionConflictError` 直接交回运行时处理。原请求的用量保留，未发出的尝试不计入重试次数、额度拒绝或模型成功与失败次数。日志中的 `phase=scheduled` 只表示安排了重试，实际次数以 `RuntimeMetrics.retries` 为准。

自定义模型可用 `RetryableModelError` 表示临时故障。没有 HTTP 响应时，退避逻辑直接使用本地策略，无需为读取响应头加载 OpenAI SDK。遇到 SDK 的 `RateLimitError` 时，仍会读取 `Retry-After` 并遵守单次等待上限。

本轮还没有工具结果时，运行时撤回问题并恢复计划。已有结果时，保留原结果，用 `skipped` 补齐未完成的请求，并写入本地中断摘要。已获批准但被拦下的请求保留审批信息，`execution_started` 为 `False`。补齐的请求不计入 `tool_calls_completed`。运行时不会再次尝试写回冲突文件。尚未保存的副作用仍由日志提示核对。

存储层记住读取时的文件标识和时间等信息。保存时记录临时文件的版本，避免把发布后立刻被其他进程替换的文件认作自己的结果。版本相同时只查询文件状态，不读正文。无法取得标识或版本变化时，按完整 ID 重新读取，核对创建时间、消息和计划。只有标题、项目或更新时间改变时沿用磁盘上的新值。旧版无 ID 的计划按会话生成稳定标识，重复读取不会产生虚假冲突。

清空对话或写入本地修改前会再次检查，空闲退出不写入。检查与文件替换之间没有跨进程锁，不能保证同时写入互斥。已经开始的工具也无法自动撤销。经用户选择后，[`save_session_copy()`](developers.md#多个实例读取同一会话目录) 以新 ID 保存本地对话和计划，成功后切换到副本。原会话的运行记录和工具状态不会转移。

删除当前会话时，`SessionCoordinator` 先按已加载的完整 ID 核对会话，再确认短 ID 唯一指向它。即使原文件消失，也不能把同前缀的另一条记录当作删除目标。创建空白替代会话后、删除原文件前再次检查。删除失败时只尝试清理仍未变化的替代会话，保留已经被其他窗口使用或无法核对的文件。

Qt 侧栏只在删除成功后通知主窗口清理草稿。当前会话冲突时显示重新载入或另存入口，用户完成恢复后需要重新选择操作。

删除其他会话时，Qt 和经典侧栏保留打开菜单时的列表条目和当前会话 ID。列表刷新或切换会话会使旧操作失效。确认后通过 `expected_session` 传递原条目，存储层检查完整 ID 和文件版本。短 ID 必须仍然唯一指向原条目。检测到冲突时抛出 `SessionListChangedError`，界面只刷新列表，不能对正在编辑的会话执行重载或另存。

列表条目不复制消息。有文件标识时按文件元数据核对，无需重读正文。缺少文件标识时，读取会话时顺手计算文本摘要，仅在删除前重读目标文件核对。版本信息和摘要都不写入会话 JSON。最后一次核对与删除之间仍有时间差，不能保证跨进程原子删除。

Web 工作台在收到有本地修改的会话冲突时，为当前会话保留一个临时 `copy_id`。聊天通过 NDJSON 终态返回它，切换失败则通过 HTTP 409 返回它。只读查询 `state` 也能取回待处理的标识。发送前被拒绝时恢复草稿，工具记录已经保留时继续提示核对结果。

用户点击[另存本地副本](workbench.md#保留冲突中的本地对话)后，`Workbench` 在互斥区内核对来源会话的完整 ID 和 `copy_id`。另存成功后先让旧标识失效，再生成页面数据。即使响应丢失后切回原会话，重复请求也不能再建一份。写入失败时保留标识，用户可手动重试。成功切换会话或开始新轮次也会让旧标识失效。

### 开发者模式与工具范围

开发者模式可调整工具加载、模型调用和输出上限、执行步数及自定义指令，沿用当前模式的工具白名单与审批规则。求职模式无命令工具。安装版通用模式可执行允许的 Git 命令，本地 Python 命令会被拒绝，避免把指向应用自身的 `sys.executable` 当成解释器。源码 Qt 使用本地解释器。读取项目配置的入口还可选 Docker 隔离执行 Python。

## 确认边界

保存或删除事实、接受或拒绝报告、导出报告均需要确认。模型路径经过 `ToolExecutor` 确认后，工具适配器调用 `CareerApplication.execute(..., confirmed=True)`。桌面端的“求职记忆”在确认删除所选事实后复核版本，再执行删除。CLI 的 `/forget` 和桌面端的报告审阅、导出也在本地确认后调用业务命令，无需请求模型。

应用入口默认 `confirmed=False`。只有完成确认的本地调用方可声明 `confirmed=True`。浏览器只回传当前待审请求的 ID 和决定，服务端的 `ApprovalGate` 检查请求是否仍有效。等待超过 180 秒、取消或重复提交都不能授权执行。单用户本机服务没有跨进程审批恢复和多用户身份管理。

桌面端选择工作区内的简历时，只将验证过的相对路径填入提示词。选中工作区外的文件时，先征求复制许可，确认后创建改名副本。只有用户发送后，模型才能据此调用导入工具。`CareerStore` 与 `CareerUseCases` 属于内部业务层，不负责弹出确认窗口。

## 事务与数据兼容

- 事实当前值更新、修订历史追加及历史裁剪在同一个 SQLite 事务中进行。
- 事务提交成功后才更新当前存储实例的 `generation`。档案上下文在同一轮按该值和用户原话缓存，构建成功后才整体替换。新一轮清空缓存，以便读取其他实例已提交的更改。
- 数据库路径保持兼容；v1/v2→v3 迁移前备份、失败回滚，保留旧内容但不自动认证旧依赖或补造历史导出记录。
- 初稿和报告在保存事务中采集事实版本；报告依赖合并初稿、正文判断与逐条修改的引用。
- 新报告以 findings/general_advice/changes 为输入，由纯渲染层生成 Markdown；旧 markdown 入口只保留待核验存档能力。
- `CareerStore.connection()` 保留给既有本地诊断代码；新业务代码不得借它绕过存储协议。
- 数据库事务与文件导出仍是两个边界，没有新增跨系统原子事务承诺。

## 事件与入口兼容

Qt 与经典 Tk 共用 `presentation/chat_runner.py` 中的 `AgentChatRunner`。Qt 工作线程通过队列传回事件，主线程由 `QTimer` 驱动界面更新与审批。关闭审批或取消任务不会授权工具。Qt 启动无需初始化 Tk 或浏览器服务。

详情窗口和审批窗口共用 `desktop/viewer.py`。F11 切换时逐页记录横向与纵向的滚动位置。全屏扩大可见区域后，Qt 可能将原位置限制在新的滚动范围内。退出时，窗口根据滚动条的 `rangeChanged` 信号恢复受影响的位置，隐藏页签重新显示时也能恢复。用户主动滚动的方向保留新位置。窗口切换不改变审批决定或复制使用的原文。

`presentation/markdown.py` 在归一化换行前识别整条回复中的 JSON 对象或数组。自动生成的代码块用 `MarkdownBlock.text` 显示排版结果，用 `json_source` 引用完整回复。Qt 卡片只展示前几行，全屏和复制入口保留原文。Markdown 围栏里的 JSON 仍按普通代码段处理，复制时不会附带解释文字。经典 Tk 渲染器继续读取 `text`。

Qt 对话页的工具入口直接引用历史中的参数和结果字符串，打开详情时才尝试排版。翻页重建入口时释放旧引用。助手和工具共用 `presentation/json_preview.py`，校验语法后只调整字符串外的空白，保留重复键、数字写法和转义。输入超过 131,072 个字符、嵌套超过 64 层或排版结果超过 524,288 个字符时，详情只展示原文。两个页签的“复制原文”均使用同一份源字符串，避免文本控件归一化换行。审批窗口继续使用独立的参数和差异审阅流程。

Qt 主窗口根据当前任务和停止信号共同判断是否正在停止。等待期间仍处理队列中的工具记录、计划、审批和结束事件，工具进度不再改写状态栏。查找和复制的反馈与停止提示同时显示。收到结束事件并确认工作线程退出后，窗口显示运行时返回的结果。停止信号到下一轮才清除，空闲时不影响状态栏。

Qt 主窗口根据工作模式和开发者设置创建快捷按钮。“更早消息”和计划进度保留独立位置。快捷区按按钮实际宽度和间距决定可直接显示的数量，余下操作按原顺序放入菜单。选择菜单项会触发原按钮，仍由主窗口控制任务期间的锁定。调整分栏或字体后会重新计算布局。

Qt 主窗口将当前草稿留在输入框，其余草稿按会话 ID 暂存在内存中。退出与切换设置时都只统计含非空白内容的草稿。退出提示不展示原文，选择返回不会停止任务。确认退出后，若任务仍在运行，窗口会暂时锁定输入框，等待任务结束再保存会话。保存失败会恢复编辑，未发送的内容不会写入会话记录。

[草稿队列](../src/deepseek_agent/desktop/drafts.py)按会话 ID 区分输入。侧栏切回会话时取出最近编辑的一份，“其他草稿”则按暂存顺序轮换。列表可能跳过暂时无法读取的文件，窗口仅在收到侧栏的删除成功事件后清理该会话的草稿。打开失败时保留当前输入和筛选条件，把目标会话的草稿移到队尾，允许继续访问其他会话。

Qt 在单轮任务期间保留输入原文，结束时释放该引用。收到失败或停止事件后，结合运行时的 `history_preserved` 和工具记录判断是否已撤回问题。若已撤回，空输入框恢复原文，新的非空草稿保持不动，原问题单独进入队列。已保留工具记录的轮次不恢复为待发送内容。恢复不会触发请求。若退出确认期间新增草稿，窗口会再次确认丢弃范围。

`RetryingChatModel` 在转发分片前、回调返回后、收到用量信息和流结束时检查停止信号。已开始的同步读取需要等到返回或超时。停止后不再请求下一段内容或重试，已消耗的额度仍计入预算。已收到模型用量时按其记录，否则按收到的内容估算并标记用量不完整。`DeepSeekModel` 在结束迭代时显式关闭本次流式响应，客户端可用于下一轮。

`AgentRuntime` 在普通回答和单步收尾的文本回调结束后、追加助手消息前再次检查停止信号。最后一次工具回调要求停止时，本轮显示已停止，不再提示步数上限。界面根据运行时返回的终态处理草稿和工具记录，避免把已经保存的回复改判成已停止。

同一批工具按请求顺序串行处理。中断时如果本轮已有工具结果，运行时只检查最后一批请求和紧随其后的结果，依次为未处理的请求添加 `skipped` 记录及对应的 `tool` 消息。调用 ID 可跨批复用。补齐过程不会发起审批、调用工具或产生新的执行事件。若以后改为并发调度，须改用批次内的请求和结果配对，不能再按已返回的数量截取剩余请求。

中断摘要仅由固定提示和状态计数组成，随助手消息保存。单条工具状态由运行时在本轮结束时统一记录，包含没有实时事件的 `skipped`。运行时从历史末尾倒查到本轮起点，按顺序核对会话、工具名、调用 ID 和返回正文。仅在待缓存的记录全部匹配时写入，不修改会话文件和模型输入。

每个 Agent 实例合计保留最近 1,024 条工具状态。缓存键包含会话 ID 和不计系统消息的绝对位置。值仅包含状态与进程内核对消息用的散列值，不保留参数、结果原文或消息对象。重新加载会话时移除已截断或不匹配的记录，成功清空或删除会话后释放其全部标签。Qt 和 Web 通过 [`history_page_with_statuses()`](developers.md#按页读取工具状态) 读取当前页，无需按调用 ID 猜测历史归属。

`AgentRuntime.history()` 在返回给调用方之前复制可见消息，包括嵌套的工具调用列表和参数字典。`history_page()` 先切页再复制，长文本等不可变字符串可以复用。`history_page_with_statuses()` 使用同一份分页副本核对状态。调用方[改写副本](developers.md#在历史副本上隐藏敏感字段)不会改变后续模型输入或已记录的工具结果。内部保存流程直接读取 `Conversation`，无需再复制一份公开历史。

开发者检查器只读取当前 Agent 实例的最近一轮。轮次所属会话与当前会话一致时才展示单轮额度和工具状态。切换会话保留这一份结果，下一轮开始时释放它。成功清空或删除所属会话也会释放结果和临时工具记录，存储失败则保持原状。累计指标和共享批次额度仍属于原实例或批次。

同一实例对 `chat()`、`history_page_with_statuses()` 和会写入或替换会话的公开操作使用非阻塞互斥锁，包括会移动会话的项目删除。单次分页读取持锁到消息与标签匹配完成，避免中途切换会话。对话期间锁覆盖读取回滚检查点、执行工具和中断后保存记录的全过程。回调重入时立即返回错误，避免回调等待本轮自身结束。运行状态的读取使用独立的锁，执行工具初始化时不持有该锁。

各入口通过 `AgentEvent` 展示文本、工具调用、结果和计划。每个运行时事件附带 `run_id`、`turn_id` 和轮次内递增的 `sequence`。

`Agent.chat` 原有 `on_text`、`on_tool_call`、`on_tool_result` 回调仍保留供既有调用者使用；入口只订阅统一流，避免重复渲染。运行终态仍通过 `TurnOutcome` 或携带该结果的异常返回。

Web 将进程内事件转成 NDJSON。文本、计划、工具开始和结果分别推送，客户端按工具 ID 关联记录。运行结束由单独的 `done` 或 `error` 表示。历史分页排除系统提示、模型推理字段和调用参数，工具返回的正文仍可能含有私密信息。断线后需核对已保存的历史，当前没有断点续传。

客户端将停止状态绑定到当前请求。等待终态时，迟到的工具事件仍更新卡片，但不会覆盖“正在停止…”或重新开放审批。若停止请求发送失败，当前请求可以再次停止。

## 工具发现与失败反馈

项目配置中的 `AGENT_TOOL_MODE=all` 对应 Qt 开发者选项的“全部加载”，`search` 对应“按需检索”。按需检索时，装配层先建立通用或求职工具白名单，再生成可检索目录。初始请求保留计划、时间、计算器和模式常用的读取工具。未配置的联网工具及求职白名单外的写文件、命令工具都不会进入目录。外部注入的注册表由调用方管理，可在注册完成后显式调用 `enable_search(always)`。

例如模型可以用 `{"query":"写入文件"}` 检索。客户端按完整名称、工具名中的单词、中文相邻字和描述匹配，按得分降序、同分按名称排序。精确命中只开一项，关键词最多开三项。命中的定义在后续模型请求中可见，新轮次重置。加载定义不会执行工具，也不会绕开审批、工作区限制、调用额度或收尾范围。

通用模式关闭联网时，初始定义从 10 项减到 6 项。以 UTF-8 紧凑 JSON 计，工具列表从 6,291 字节降至 3,450 字节。这只衡量工具定义的传输体积。每个检索步骤都可能增加一次模型往返，尚未用真实模型比较整体成本或任务成功率。

运行时按工具名称及规范化 JSON 参数识别重复调用，忽略对象键顺序、缩进和调用 ID。原始错误与参数不会被复制到系统提示。

| 工具结果 | 下一步 |
| --- | --- |
| 第一次失败 | 提示检查参数和前置条件，允许换参数或方法 |
| 同一请求连续失败两次 | 跳过后续原样请求，返回配对结果，引导模型调整策略或说明阻碍 |
| 用户拒绝或结果未知 | 本轮拦截相同请求。结果未知时提示先只读核对 |
| 成功 | 清除普通失败计数。已拒绝或结果未知的请求仍受本轮保护 |

该策略在本轮结束时清空，不替代跨轮业务幂等。模型是否实际给出有效替代方案仍需评测。用 `python tests/run_suite.py --pattern test_tool_discovery.py` 和 `python tests/run_suite.py --pattern test_tool_feedback.py` 可离线复核。

## 联网搜索与正文读取的停止和额度

单路搜索、双路搜索和正文读取共用 [`WebRequestBatch`](../src/deepseek_agent/tools/web_requests.py)。工具执行线程在每次提交前检查停止信号和期限，提交成功后才登记额度与去重记录。线程池接受任务后才允许工作线程发起网络请求，避免启动线程失败时已入队的任务被其他线程取走并发出。

| 工具 | 网络请求 | 本轮自动额度 |
| --- | --- | --- |
| `web_search` | 单路提交一次，`balanced` 并行提交国内与国际两路 | 每提交一路计一次，两路共用一条去重记录。在两次提交之间停止只计一次。 |
| `read_web_page` | 同批网址合并为一次请求 | 按已提交的页面数计入额度，并登记规范化网址。提交前超时不登记。 |

同一进程为这两种工具共享 4 个并发名额，允许上一批双路搜索收尾时再提交一批。每批先预留全部所需名额，容量不足时释放已预留的名额，整批拒绝且不排队。中断后，已提交任务在完成或取消时归还名额。新轮次重置工具额度，仍在传输的请求继续占用并发名额。

收集结果时，`wait(..., return_when=FIRST_COMPLETED)` 在任意一路就绪后唤醒。存在停止信号源或期限时，每次等待最多 100 毫秒，且不超过剩余时间。这个间隔只限制单次等待，调度和结果处理也需要时间。没有取消或期限约束时直接等待完成事件。

双路搜索中，单路的普通错误写入 `errors`，保留另一路成功的结果并标记 `partial_failure`。停止与整批超时在单路异常处理之外生效。搜索或正文读取已经提交后检测到中断，工具执行器记录 `result_unknown`，提示核对服务用量。

退出时调用 `shutdown(wait=False, cancel_futures=True)` 取消尚未启动的任务。正在执行的同步 HTTP 请求会继续到返回或超时，解释器退出时仍可能等待这些线程。工作线程只返回响应，结果合并和额度记录都由工具执行线程负责，迟到的响应不会写入下一轮。

## 设计参考

| 资料 | 本项目采用的做法 |
| --- | --- |
| [腾讯 tRPC-Agent-Go 事件模型](https://trpc-group.github.io/trpc-agent-go/zh/event/) | 区分消息分片、工具结果与整轮完成。入口共享事件语义，各自决定展示形式。 |
| [Python 并发任务的等待与关闭](https://docs.python.org/zh-cn/3.10/library/concurrent.futures.html#concurrent.futures.wait)和[有界信号量](https://docs.python.org/zh-cn/3.10/library/threading.html#threading.BoundedSemaphore) | 联网工具按完成情况收集结果，限制跨轮次仍在传输的请求数。 |
| [腾讯 tRPC-Agent-Go 会话管理](https://trpc-group.github.io/trpc-agent-go/zh/session/) | 区分会话上下文和跨会话数据。在本地工作区和档案内，检查器按会话 ID 筛选最近一轮的工具记录。 |
| [字节 CloudWeGo Eino ToolSearch](https://www.cloudwego.io/zh/docs/eino/core_modules/eino_adk/eino_adk_chatmodelagentmiddleware/middleware_toolsearch/) 与 [Anthropic 工具检索](https://www.anthropic.com/engineering/advanced-tool-use) | 仅让模型看到常用工具和一份检索目录，按需增加定义。本项目采用本地关键词排序。 |
| [Google ADK 循环控制](https://adk.dev/agents/workflow-agents/loop-agents/) 与 [LangGraph 工作流](https://docs.langchain.com/oss/python/langgraph/workflows-agents) | 将执行、结果反馈和停止条件拆开。失败反馈复用下一次请求，步数和模型额度继续约束整个过程。 |
| [字节 CloudWeGo Eino 人工介入](https://www.cloudwego.io/zh/docs/eino/core_modules/eino_adk/agent_hitl/) 与 [OpenAI Agents SDK 审批流程](https://openai.github.io/openai-agents-python/human_in_the_loop/) | 服务端保存待审操作，批准与拒绝绑定单次调用，停止绑定当前轮次。这里只保留进程内状态。 |
| [DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/) | 区分流式中间片段、工具结束和用量统计。截断的工具批次不会执行。 |
| [OpenAI Agents SDK 流式结果](https://openai.github.io/openai-agents-python/results/#streaming-lifecycle-and-diagnostics) | 将最后一段可见文字与整轮完成分开处理。停止后等运行时完成清理，再根据终态更新界面。 |

## 如何添加能力

1. 在 `commands.py` 定义命令及确认策略。
2. 在应用入口接入命令；业务规则写入领域函数/用例。
3. 仅在需要新的外部访问时扩展具体端口和基础设施实现。
4. 若交给模型调用，增加 schema 及参数映射；不要复制业务规则。
5. 为业务不变量、事务失败和跨入口一致性添加测试。
