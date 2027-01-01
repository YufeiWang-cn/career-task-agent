# 职行助手开发者模式

**简体中文** · [English](developers.en.md)

在桌面窗口打开 **模式与设置**，勾选 **开发者模式**，保存后即可在当前应用中使用。求职和通用模式都支持。普通用户可以直接查看代码、工具和补丁，也能复制和全屏阅读。

| 选项 | 建议从哪里开始 |
| --- | --- |
| 工具加载 | 默认全部提供。工具多时可选“按需检索”，先提供常用工具和检索入口，可能多一次模型往返。 |
| 每轮步数 | 默认 12，可选 1 至 100。需要分阶段检查时可以调小。 |
| 每轮模型调用 | 默认 20，可选 1 至 100。重试也会消耗额度，提高上限可能增加费用。 |
| 输出上限 | 默认 4096 Token，每次可选 256 至 8192。 |
| 自定义指令 | 比如“解释代码时给出文件名和行号，先提出最小修改方案”。最多 2000 个字符。 |

选项在同一系统用户的各个桌面工作区之间共用。自定义指令以明文保存在本机设置中，随模型请求发送，切勿填写密钥或敏感资料。关闭并保存后恢复默认值，不再附加指令。已有对话和模型回复会保留。工作区限制、文件审批和求职档案权限始终有效。

## 如何读懂运行检查

任务结束后点击 **运行检查**。助手在窄窗口中会把放不下的按钮收进[“更多”菜单](windows.md#小窗口中的快捷操作)。检查器只展示状态、计数和工具参数结构。要查看具体参数和结果，请回到该条对话，点击对应的“全屏查看”。

排查工具输入输出时，使用对话记录或全屏详情中的[复制原文](windows.md#查看和复制工具原文)。例如 `2.5000`、`1e+20` 和 `\u4e2d` 会保留原始写法。参数可能包含文件路径或个人信息，分享前请先核对。

| 区域 | 统计范围 |
| --- | --- |
| 当前会话上一轮 | 本次运行最近结束的一轮属于当前会话时，显示状态、步数、单轮调用额度及工具记录。 |
| 本次运行累计 | 同一 Agent 实例在各会话中的请求、调用尝试、重试和失败次数。 |
| 累计 Token | 同一实例的输入和输出用量，标注模型返回、本地估算或用量不完整。 |
| 已注册工具 | 当前模式下可供查阅的工具名和参数结构。没有轮次记录也能搜索、复制或全屏查看。 |

例如，在会话甲里调用计算器后，新建会话乙。乙只显示累计用量和工具定义。直接切回甲，还能看到计算器记录。如果在乙里又发了问题，最近一轮就属于乙。想查看甲更早的工具详情，请回到甲的对话记录。

从 v0.3.0 起，运行检查按会话隔离。v0.2.2 可能在切换会话后仍显示之前的轮次，请结合对话记录核对。

## 用 Python 接入同一个运行时

`Agent.chat()` 同步执行一轮对话。你可以通过回调接收进度，结束后读取 `TurnOutcome`。使用 Python 3.10 或更高版本，在已激活的虚拟环境中运行以下命令。

```sh
git clone https://github.com/YufeiWang-cn/career-task-agent.git
cd career-task-agent
python -m pip install -e .
python examples/developers/offline_agent.py
```

已有源码时，从安装依赖这一步开始。安装依赖后，[离线示例](../examples/developers/offline_agent.py) 可以直接运行，无需 API Key、`.env` 或桌面应用。

```text
调用 calculator
工具状态 succeeded
共需准备 42 份材料。
本轮状态 completed，完成 1 次工具调用。
```

示例向 `Agent` 传入一个脚本模型和一个只包含计算器的 `ToolRegistry`。第一次调用时，模型发出 `ToolCallRequest`。运行时执行计算器，把结果写入对话。第二次调用时，模型读取这条工具消息，分两段返回答案。临时工作区和会话目录在示例结束时一起清理。

## 在应用中接收事件

在仓库根目录可以直接导入示例中的 `run_demo`。

```python
from examples.developers.offline_agent import run_demo

events = []
result = run_demo(
    on_event=events.append,
    on_text=lambda chunk: print(chunk, end="", flush=True),
)
print()
print(result.status.value, result.final_text)
for record in result.tool_records:
    print(record.tool_name, record.status.value)
```

- `on_event` 接收 `AgentEvent`，可按 `turn_id` 和 `sequence` 排序。它也包含文本增量，同时订阅 `on_text` 时只渲染一次。
- `result.succeeded` 表示本轮已完成。需要判断某次工具是否成功时，读取对应的 `record.status.succeeded`。遇到 `result_unknown` 时先核对外部结果，避免重复执行写操作。
- `should_cancel` 接收无参数函数，例如 `threading.Event().is_set`。取消会抛出 `AgentCancelledError`，已执行的操作可能保留。模型或存储异常也可能直接抛给调用方。

### 核对助手返回的 JSON

在[桌面卡片](windows.md#复制助手回复或代码)上点“复制原文”，或直接读取 `Agent.chat()` 返回的 `result.final_text`。如果要取出同名字段和数字的原始写法，可以先在 Python 中运行这个离线示例。

```python
import json

reply = '{"匹配度":0.9500,"技能":"Python","技能":"SQL"}\r\n'
fields = json.loads(reply, object_pairs_hook=list, parse_int=str, parse_float=str)
print(fields)  # [('匹配度', '0.9500'), ('技能', 'Python'), ('技能', 'SQL')]
```

逐字符对比时请保留 `reply` 本身。解析后的字段无法还原原始空白和转义。

### 核对工具原文

在仓库根目录运行这个离线示例，查看桌面工具记录中“参数”和“结果”对应的文本。需要逐字符比较时，可以用 `repr()` 检查换行和转义。

```python
from examples.developers.offline_agent import run_demo

record = run_demo().tool_records[0]
print(repr(record.raw_arguments))
print(repr(record.model_result))
```

计算器的结果是字符串 `'42'`。对于返回 JSON 的工具，直接使用 `model_result` 可以保留重复键和数字的原始写法。真实项目中请避免把包含个人资料的输入和输出写入日志。

### 离线体验停止

下面用示例模型最后一段文字的句号模拟点击停止。计算器已返回 `42`，本轮会标记为 `cancelled`，仍可核对工具结果。实际应用可以把 `stop.set` 绑定到停止按钮，每轮创建一个新的事件。

```python
from threading import Event

from examples.developers.offline_agent import run_demo
from deepseek_agent import AgentCancelledError

stop = Event()

def receive(chunk):
    if chunk.endswith("。"):
        stop.set()

try:
    run_demo(on_text=receive, should_cancel=stop.is_set)
except AgentCancelledError as error:
    if error.outcome:
        print(error.outcome.status.value)
        for record in error.outcome.tool_records:
            print(record.tool_name, record.model_result)
```

流式文本是临时输出。请等 `chat()` 返回或抛出异常后，再确定本轮状态。已经阻塞的网络读取可能要等到返回或超时。若中途停止时还没收到模型用量，运行检查会标记用量不完整。已消耗的调用额度仍然计入预算。

### 读取中断结果

取消时可读取 `AgentCancelledError.outcome`，其他异常后可检查 `agent.last_turn_outcome`。两者都可能为空。展示前请核对 `outcome.session_id` 与当前会话。已有工具记录时，`outcome.final_text` 包含中断摘要，`history_preserved` 表示消息仍在当前会话中，持久化失败仍会抛出异常。

同一实例的 `chat()` 返回或抛出异常后，再新建、切换、清空、删除、重命名、移动或保存会话。删除项目也会保存当前会话。这些操作与对话执行互斥，重叠调用会立即抛出 `RuntimeError`，包括在流式回调内调用。成功清空或删除最近一轮所属的会话后，`last_turn_outcome` 变为 `None`。已消耗的共享批次额度不会退回。

例如，同批两个请求在第一个审批框被停止。第一个是 `rejected`，第二个由中断处理补记为 `skipped`。`tool_calls_completed` 是补记前已有的结果数，此例为 1。`tool_records` 含两条记录。统计成功次数可用 `sum(r.status.succeeded for r in outcome.tool_records)`，此例为 0。补记的请求不会触发 `on_tool_result`，也不会产生新的 `TOOL_RESULT` 事件。

### 判断初始化是否失败

工具初始化或求职档案绑定抛出异常时，`chat()` 会把异常传给调用方。本轮结果为 `failed`，已完成步数为零，工具记录为空，问题已撤回。若会话版本检查在初始化前就拒绝请求，`last_turn_outcome` 可能仍是上次的结果。展示前可与发送前保存的对象比较。

下面用临时会话模拟工具初始化失败。首次计算成功，第二次没有发给模型，历史仍与首次计算后相同。示例输出 `failed 0 False`。

```python
from unittest.mock import patch
from examples.developers.offline_agent import offline_agent
from deepseek_agent.tools import ToolRegistry

with offline_agent() as agent:
    agent.chat("每组 14 份，3 组共多少份？")
    previous = agent.last_turn_outcome
    history = agent.history()
    with patch.object(ToolRegistry, "begin_turn", side_effect=RuntimeError("工具未就绪")):
        try:
            agent.chat("再核对一次")
        except RuntimeError:
            result = agent.last_turn_outcome
            if result is None or result is previous:
                raise
            assert not result.tool_records and agent.history() == history
            print(result.status.value, result.steps_completed, result.history_preserved)
```

### 上限提示发送失败时核对结果

当 `step_limit_reached` 或 `budget_exhausted` 的提示触发回调时，运行时已经确定本轮状态。即使接收端抛出异常，也可以查看 `agent.last_turn_outcome` 核对工具结果。任务可能还有未完成的部分，请勿自动重发原请求。

下面的离线示例只允许一步。计算器算出 42 后，脚本模拟显示上限提示时接收端断开。异常仍会传给调用方，输出为 `step_limit_reached 42`。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from deepseek_agent import Agent, RunStatus, Settings
from examples.developers.offline_agent import ScriptedModel

def disconnected(text):
    raise BrokenPipeError("接收端已关闭")

with TemporaryDirectory() as directory:
    root = Path(directory)
    settings = Settings(
        api_key="", base_url="https://example.invalid", model=ScriptedModel.model_name,
        system_prompt="示例", workspace_root=root, storage_root=root / "state",
        max_agent_steps=1, max_finalization_steps=0,
    )
    agent = Agent(settings, model=ScriptedModel())
    try:
        agent.chat("每组 14 份，3 组共多少份？", on_text=disconnected)
    except BrokenPipeError:
        result = agent.last_turn_outcome
        if result is None or result.status != RunStatus.STEP_LIMIT_REACHED:
            raise
        print(result.status.value, result.tool_records[0].model_result)
```

### 按页读取工具状态

在仓库根目录运行下面的 Python 示例。离线模型两次使用相同的调用 ID，计算器各执行一次。翻页只读取历史，不会重新调用工具。

```python
from examples.developers.offline_agent import offline_agent

with offline_agent() as agent:
    agent.chat("每组 14 份，3 组共多少份？")
    agent.chat("再算一次")
    before = None
    while True:
        start, messages, statuses = agent.history_page_with_statuses(4, before)
        for position, message in enumerate(messages, start):
            if message["role"] == "tool":
                print(position, message["name"], statuses.get(position, "无标签"))
        if start == 0:
            break
        before = start
```

输出依次为 `6 calculator succeeded` 和 `2 calculator succeeded`。位置从 0 开始，跳过系统消息，但计入请求调用工具的助手消息。原有 `history_page()` 仍返回起点和消息列表。新方法额外返回本页的状态字典，键为绝对位置。

请在一轮对话结束后读取。带状态的单次分页读取与对话、会话切换和写入互斥。重叠调用会立即抛出 `RuntimeError`。连续翻页时，请在调用方保持同一会话，切换会话后从最新页重新读取。

每个实例合计保留最近 1,024 条工具状态，超出上限或重启后可能查不到标签。缺少标签时不要推断操作是否成功。历史消息可能含有模型推理、工具参数或文件内容，向界面展示时只选择需要的字段。

### 在历史副本上隐藏敏感字段

源码版的 `agent.history()`、`agent.history_page()` 和 `agent.history_page_with_statuses()` 都返回独立的消息副本。可以为界面改写其中的提示词、工具参数或结果。原始内容仍保留在会话中，下一轮对话会继续使用它。长对话建议按页读取，只复制需要的消息。

下面用离线计算器隐藏一页中的输入和结果，再从原会话读回结果。

```python
from examples.developers.offline_agent import offline_agent

with offline_agent() as agent:
    agent.chat("每组 14 份，3 组共多少份？")
    start, page, statuses = agent.history_page_with_statuses(4)
    for message in page:
        if message["role"] in ("user", "tool"):
            message["content"] = "已隐藏"
        for call in message.get("tool_calls") or ():
            call["function"]["arguments"] = "{}"

    original = agent.history_page(4)[1]
    print(page[2]["content"], original[2]["content"], statuses[start + 2])
```

输出为 `已隐藏 42 succeeded`。这个示例只处理指定字段，助手回复也可能引用输入或工具结果。对外展示时请只选取允许公开的字段。

### 读取会话列表和修改标题

源码版的 `agent.list_sessions()` 默认返回含消息的独立会话副本。只展示列表时，传入 `include_messages=False` 可省去正文复制，每项仍保留 ID、标题、项目归属、时间和计划，`messages` 为空列表。计划和标题也可能含有个人信息。

`start_new_session()`、`load_session()`、`rename_session()` 和 `move_session()` 返回的 `Session` 可以在本地直接修改。这些修改只影响返回值。要保存新标题或项目归属，请显式调用改名或移动接口。

```python
from deepseek_agent.memory import SessionConflictError, SessionWriteConflictError
from examples.developers.offline_agent import offline_agent

with offline_agent() as agent:
    agent.chat("核对材料数量")
    item = agent.list_sessions(include_messages=False)[0]
    loaded = agent.load_session(item.id)
    loaded.title = "临时展示标题"
    print(agent.session_title)  # 核对材料数量
    try:
        agent.rename_session(item.id, "材料清单")
    except SessionConflictError as error:
        print("请另存本地副本。" if error.pending else "请核对当前会话。")
    except SessionWriteConflictError:
        print("请刷新列表并核对所选会话。")
    else:
        print(agent.session_title)  # 材料清单
```

保存、清空、改名和移动会在替换目标文件前核对版本。修改当前会话发生冲突时，按 `SessionConflictError.pending` 和 `unavailable` 决定是否提示另存或重新载入。若改名或移动的目标是另一条会话，目标写入冲突会抛出 `SessionWriteConflictError`，只需刷新列表。两者都继承 `SessionStoreError`。不要对冲突操作自动重试。

只想查看其他会话的消息时，可以用默认的 `list_sessions()` 读取副本，无需切换当前会话。列表会跳过无法读取的会话文件。`load_session()` 先检查目标，通过后才保存当前对话的本地修改。目标文件损坏时可以捕获 `SessionStoreError` 并留在当前会话。

```python
from deepseek_agent.memory import SessionStoreError

def open_session(agent, session_id):
    try:
        return agent.load_session(session_id)
    except SessionStoreError:
        print("无法切换会话，请检查文件或备份。")
        return None
```

应用不会自动改写异常目标。恢复文件后，可以再次调用 `open_session(agent, session_id)`。

### 判断当前会话是否需要保存

`Agent.has_unsaved_changes` 是只读属性。它比较当前对话、计划与最近载入或写入的版本，无需读取磁盘。输入框中的草稿由界面管理。另一个实例修改文件不会单独使该值变为 `True`，保存时仍需处理版本冲突。

请在当前轮结束后读取。对话正在处理时，从回调中访问会立即抛出 `RuntimeError`。界面可以根据属性显示重试按钮，用户点击后执行以下逻辑。

```python
from deepseek_agent.memory import SessionConflictError, SessionStoreError

def retry_save(agent):
    try:
        saved = agent.save_session()
    except SessionConflictError as error:
        return "请确认是否另存本地副本。" if error.pending else "请重新核对会话。"
    except (OSError, SessionStoreError):
        return "尚未保存，请检查存储空间和写入权限。"
    return "会话已保存。" if saved else "没有待保存的修改。"
```

### 多个实例读取同一会话目录

下面用临时目录和离线模型打开两个 Agent。第二个实例改名后，第一个实例刷新列表就能看到新标题。另一窗口追加回复后，旧窗口的发送会在调用模型前被拒绝。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from deepseek_agent import Agent, Settings
from deepseek_agent.memory import SessionConflictError, SessionListChangedError
from examples.developers.offline_agent import ScriptedModel

with TemporaryDirectory() as directory:
    root = Path(directory)
    settings = Settings(
        api_key="", base_url="https://example.invalid", model=ScriptedModel.model_name,
        system_prompt="示例", workspace_root=root, storage_root=root / "state",
    )
    reader = Agent(settings, model=ScriptedModel())
    reader.chat("初稿")
    writer = Agent(settings, model=ScriptedModel())
    print(reader.list_sessions(include_messages=False)[0].title)  # 初稿
    writer.rename_session(reader.session_id, "定稿")
    print(reader.list_sessions(include_messages=False)[0].title)  # 定稿
    print(reader.session_title, reader.save_session())  # 初稿 False
    print(reader.load_session(reader.session_id[:8]).title)  # 定稿
    writer.chat("补充材料")
    attempts = reader.runtime_metrics.api_attempts
    retries = reader.runtime_metrics.retries
    try:
        reader.chat("继续核对")
    except SessionConflictError as error:
        if error.during_turn:
            outcome = reader.last_turn_outcome
            if outcome is not None:
                for record in outcome.tool_records:
                    print(record.tool_name, record.status.value, record.execution_started)
        else:
            print("本次未启动，最近的结果仍属于上一轮。")
        if error.pending:
            print("请确认是否另存本地副本。")
        elif not error.unavailable:
            reader.load_session(reader.session_id)
            print("请核对记录，决定是否重发。")
        else:
            print("无法读取原会话，请保留草稿并检查备份。")
    print("本次尝试", reader.runtime_metrics.api_attempts - attempts)  # 0
    print("其中重试", reader.runtime_metrics.retries - retries)  # 0

    writer.chat("更新面试安排")
    try:
        reader.delete_session(reader.session_id[:8])
    except SessionConflictError as error:
        if not error.pending and not error.unavailable:
            reader.load_session(reader.session_id)
        print("会话未删除，请查看最新内容。")

    # 切换到另一条会话，在列表中选择原会话。确认期间另一窗口继续写入。
    active = reader.start_new_session()
    rows = reader.list_sessions(include_messages=False)
    selected = next(row for row in rows if row.id == writer.session_id)
    writer.chat("补充面试点评")
    try:
        reader.delete_session(selected.id, expected_session=selected)
    except SessionListChangedError:
        rows = reader.list_sessions(include_messages=False)
        assert reader.session_id == active.id
        print("请重新选择目标会话。", [row.title for row in rows])
```

源码版的 `agent.save_session()` 在写入成功后返回 `True`，本地消息和计划均未修改时返回 `False`，保存失败仍抛出异常。未修改时不会重建其他实例已删除的文件。新建或切换会话也遵守这一规则。

`SessionConflictError` 继承 `SessionStoreError`。仅改名或移动项目不阻止发送。若对话、计划或文件可用性发生变化，请保留输入并根据本地状态处理。

从列表删除**非当前会话**时，把展示给用户的那一行直接传给 `expected_session`。确认后重新取一份快照会丢失用户选择时的版本。目标已变化、丢失、切换为当前会话或无法核对时会抛出 `SessionListChangedError`。此时只刷新列表，让用户重新选择。旧调用方式仍可用，省略该参数时不会检查非当前会话的列表版本。

删除**当前会话**时省略 `expected_session`，助手会按已经加载的对话和计划检查。遇到 `SessionConflictError` 时不要自动重试删除。原会话的工具记录仍可查看，成功删除才会切换到替代会话。

- 没有本地修改时，可以用 `load_session()` 和完整 ID 或唯一短 ID 重新读取。文件已被删除或损坏时，读取仍会抛出 `SessionStoreError`。
- 本地有待保存内容时，征得用户同意后调用 `agent.save_session_copy()`。成功后返回新会话并切换到副本，原文件保持不变。不要把输入框草稿、上一会话的运行检查或工具状态标签当作副本的一部分。

捕获 `Agent.chat()` 的冲突时，`during_turn` 表示本轮是否已经启动。调度工具、审批后准备执行、进入模型步骤、自动重试和保存时都可能发现冲突。批准只表示用户同意，工具是否启动以 `execution_started` 为准。遇到冲突请勿自动重试。检查与执行或写入之间仍有时间差，请避免同时编辑。

上例在轮次开始前就发现了冲突。如果第一次模型请求遇到临时错误，另一窗口在等待重试时才续写对话，则本次尝试为 1，其中重试为 0。单轮额度和共享额度各消耗 1 次。首次请求已返回的 Token 用量会保留，缺少用量时仍会标记为不完整。

底层 `JsonSessionStore.list_sessions()` 返回共享对象，仅供读取。需要修改时，用 `load(session_id)` 单独读取。

### 项目删除失败后核对会话

调用 `agent.delete_project(project.id)` 前先让用户确认。失败后重新读取项目和会话列表，不自动重试。下面在临时目录里模拟另一个窗口更新标题后项目保存失败，整个示例不调用模型。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from deepseek_agent import Agent, Settings
from deepseek_agent.memory import JsonProjectStore, JsonSessionStore, ProjectStoreError
from examples.developers.offline_agent import ScriptedModel

with TemporaryDirectory() as directory:
    root = Path(directory)
    settings = Settings(
        api_key="", base_url="https://example.invalid", model=ScriptedModel.model_name,
        system_prompt="示例", workspace_root=root, storage_root=root / "state",
    )
    projects = JsonProjectStore(root / "projects.json")
    sessions = JsonSessionStore(root / "sessions")
    agent = Agent(settings, model=ScriptedModel(), project_store=projects, session_store=sessions)
    project = agent.create_project("秋招")
    agent.move_session(agent.session_id, project.id)
    other = JsonSessionStore(sessions.directory)

    def edit_then_fail(project_id):
        other.rename(agent.session_id, "面试复盘")
        raise ProjectStoreError("模拟项目保存失败")

    with patch.object(projects, "delete", side_effect=edit_then_fail):
        try:
            agent.delete_project(project.id)
        except ProjectStoreError:
            names = {p.id: p.name for p in agent.list_projects()}
            for row in agent.list_sessions(include_messages=False):
                print(names.get(row.project_id, "未分类"), row.title)  # 秋招 面试复盘
```

保存失败时也可能抛出 `SessionStoreError`。如果其他窗口更新了对话或计划，当前窗口仍需用户选择重新载入或另存。恢复项目归属不会替用户重发问题。详见[项目删除与恢复机制](architecture.md#删除项目时的会话归属)。

## 换用真实模型

把 `DEEPSEEK_API_KEY` 放入当前进程环境。下面的示例会向 DeepSeek 发送问题并消耗模型额度。它使用临时目录，并通过空注册表关闭通用工具。

```python
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from deepseek_agent import Agent, Settings
from deepseek_agent.tools import ToolRegistry

with TemporaryDirectory() as directory:
    root = Path(directory)
    settings = Settings(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro"),
        system_prompt="请用中文简洁回答。",
        workspace_root=root,
        storage_root=root / "state",
        max_model_calls_per_turn=3,
    )
    agent = Agent(settings, tools=ToolRegistry())
    result = agent.chat("用两句话介绍 Python 的生成器。")
    print(result.status.value, result.final_text)
```

需要保留历史时，把 `storage_root` 指向独立且可写的持久目录。为不同用户分配不同目录，避免会话混用。`workspace_root` 控制内置文件工具的访问范围。不要把密钥、完整会话或工具参数写入公开日志。

## 注册自己的只读工具

下面的工具只在本地统计字符数。注册表检查输入能否解析为 JSON 对象，具体类型、长度和允许的字段由工具自己验证。

```python
from deepseek_agent.tools import JsonObject, Tool, ToolExecutionError, ToolRegistry


class CountCharacters(Tool):
    name = "count_characters"
    description = "统计文本中的字符数，包含空格。"
    parameters = {
        "type": "object",
        "properties": {"text": {"type": "string", "maxLength": 2000}},
        "required": ["text"],
        "additionalProperties": False,
    }

    def execute(self, arguments: JsonObject) -> str:
        value = arguments.get("text")
        if set(arguments) != {"text"} or not isinstance(value, str) or len(value) > 2000:
            raise ToolExecutionError("请只提供一个不超过 2000 个字符的 text 字符串。")
        return str(len(value))


tools = ToolRegistry([CountCharacters()])
print(tools.get("count_characters").execute({"text": "你好"}))  # 2
```

将上例中的 `Agent(settings, tools=ToolRegistry())` 换为 `Agent(settings, tools=tools)` 即可让模型调用它。通用模式下，省略 `tools` 会加载默认工具集合。求职模式还会按业务规则筛选和添加工具。

写文件或调用外部服务的工具应设置对应的 `ToolEffect` 和 `requires_confirmation = True`，在执行前校验权限和目标。直接调用 `execute()` 会跳过运行时的确认流程，只适合这里的纯计算测试。自定义工具拥有宿主 Python 进程的权限，处理文件时应显式使用 `WorkspaceGuard`。
