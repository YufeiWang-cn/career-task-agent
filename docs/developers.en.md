# CareerTask developer mode

[简体中文](developers.md) · **English** · [Home](../README.en.md)

In the desktop app, open **Mode and settings**, enable **Developer mode** and save. This works in Career and General. Everyone can view code, tools and patches, copy text and read in full screen.

| Setting | Starting point |
| --- | --- |
| Tool loading | Expose all tools by default. On-demand retrieval initially exposes common tools and a lookup entry. It can cost an extra model round trip. |
| Steps per turn | Default 12, range 1–100. Lower it to check a task in stages. |
| Model calls per turn | Default 20, range 1–100. Retries count. Higher limits can increase the cost. |
| Output | Default 4096 tokens per call, range 256–8192. |
| Custom instructions | Up to 2000 characters. For example, “Give file names and line numbers when explaining code. Propose the smallest change first.” |

These settings apply across desktop workspaces for the same OS user. Custom instructions are stored locally in plain text and sent with model requests. Keep keys and sensitive information out. Disabling developer mode and saving restores defaults and stops appending instructions. Existing conversations and replies remain. Workspace boundaries, file approvals and career profile permissions still apply.

## Read the run inspector

After a task, open the run inspector, under [More](windows.en.md#shortcuts-in-small-windows) if space is tight. It shows statuses, counters and tool argument schemas. For actual inputs and results, open the corresponding conversation entry in full screen.

Use [Copy original](windows.en.md#inspect-and-copy-raw-tool-text) in the conversation or detail view to preserve forms such as `2.5000`, `1e+20` and `\u4e2d`. Check for paths and personal data before sharing.

| Panel | Scope |
| --- | --- |
| Latest turn in this session | Status, steps, per-turn call allowance and tool records if the latest completed turn in this run belongs to the active chat. |
| Run totals | Requests, attempts, retries and failures across sessions on this Agent instance. |
| Total tokens | Input and output for this instance, marked as model-reported, locally estimated or incomplete. |
| Registered tools | Search, copy or expand names and schemas available in this mode even before a turn. |

Run the calculator in A and create B. B shows only totals and tool definitions. Go straight back to A to see its calculator record. After you ask a question in B, B owns the latest turn. Use A’s conversation history for its older details.

The inspector isolates sessions starting with v0.3.0. In v0.2.2, check history because the previous turn may still appear after switching.

## Use the same runtime from Python

`Agent.chat()` runs one turn synchronously. Receive progress through callbacks and read the `TurnOutcome` afterwards. Use Python 3.10 or later in an activated virtual environment.

```sh
git clone https://github.com/YufeiWang-cn/career-task-agent.git
cd career-task-agent
python -m pip install -e .
python examples/developers/offline_agent.py
```

If you have the source, start at the dependency installation step. The [offline example](../examples/developers/offline_agent.py) needs no API key, `.env` or desktop app. The scripted sample prints the following Chinese output for one successful calculator call, a total of 42 copies and a completed turn.

```text
调用 calculator
工具状态 succeeded
共需准备 42 份材料。
本轮状态 completed，完成 1 次工具调用。
```

The example passes `Agent` a scripted model and a calculator-only `ToolRegistry`. The first call issues a `ToolCallRequest`. The runtime runs the calculator and records the result. The second call reads that message and streams the answer in two chunks. The example cleans up its temporary workspace and session directory.

## Receive events in your application

Import `run_demo` from the repository root.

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

- `on_event` receives `AgentEvent` objects. Order them by `turn_id` and `sequence`. They include text deltas, so render once when also subscribing to `on_text`.
- `result.succeeded` indicates that the turn finished. For an individual tool inspect `record.status.succeeded`. Check external effects before repeating a write with `result_unknown`.
- Pass a zero-argument function such as `threading.Event().is_set` to `should_cancel`. Cancellation raises `AgentCancelledError` and completed operations may remain. Model and storage exceptions can also propagate.

### Inspect assistant JSON

Select Copy original on the [desktop card](windows.en.md#copy-an-assistant-reply-or-code) or read `result.final_text` from `Agent.chat()`. To preserve repeated fields and the spelling of numbers, try this offline example.

```python
import json

reply = '{"match":0.9500,"skill":"Python","skill":"SQL"}\r\n'
fields = json.loads(reply, object_pairs_hook=list, parse_int=str, parse_float=str)
print(fields)  # [('match', '0.9500'), ('skill', 'Python'), ('skill', 'SQL')]
```

Keep `reply` for character-level comparisons. Parsed fields lose the original whitespace and escapes.

### Check raw tool text

Run this offline example from the repository root for the text behind the desktop arguments and result fields. Inspect newlines and escapes with `repr()`.

```python
from examples.developers.offline_agent import run_demo

record = run_demo().tool_records[0]
print(repr(record.raw_arguments))
print(repr(record.model_result))
```

The calculator returns the string `'42'`. For JSON tools, use `model_result` directly to preserve duplicate keys and number formats. Keep personal inputs and outputs out of logs.

### Try cancellation offline

Simulate Stop on the Chinese full stop at the end of the last scripted chunk. The calculator has already returned `42`. The turn is `cancelled` and its tool result is still available. In an app, bind `stop.set` to Stop and create a fresh event each turn.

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

Streaming text is provisional. Wait for `chat()` to return or raise before assigning status. A blocked network read may need to finish or time out. Stopping before model usage arrives marks totals as incomplete. Calls already consumed still count.

### Read interrupted results

Inspect `AgentCancelledError.outcome` on cancellation or `agent.last_turn_outcome` after another exception. Either may be empty. Check `outcome.session_id` against the current session. When tool records exist, `outcome.final_text` contains an interruption summary. `history_preserved` indicates whether the messages remain in the current conversation. Persistence failures still raise.

Wait until `chat()` returns or raises on this instance before starting, switching, clearing, deleting, renaming, moving or saving a session. Project deletion also saves the current chat. These operations are mutually exclusive with a turn. Overlapping calls raise `RuntimeError` immediately, including from streaming callbacks. Clearing or deleting the session owning the latest turn resets `last_turn_outcome` to `None`. Shared batch allowance already used stays spent.

For two calls stopped at the first approval, the first is `rejected` and recovery adds the second as `skipped`. `tool_calls_completed` counts the results before recovery, here 1. `tool_records` contains both entries. The successful count `sum(r.status.succeeded for r in outcome.tool_records)` is 0. Added records trigger neither `on_tool_result` nor a new `TOOL_RESULT` event.

### Detect initialization failures

A tool initialization or career profile binding error propagates from `chat()`. The outcome is `failed` with zero completed steps, no tool records and the question rolled back. If a session version check rejects the request before initialization, `last_turn_outcome` may still refer to the previous turn. Compare with the object saved before sending.

This temporary example succeeds once, then fails initialization before sending to the model. History stays as it was after the first calculation. Output is `failed 0 False`.

```python
from unittest.mock import patch
from examples.developers.offline_agent import offline_agent
from deepseek_agent.tools import ToolRegistry

with offline_agent() as agent:
    agent.chat("How many copies for 3 groups of 14?")
    previous = agent.last_turn_outcome
    history = agent.history()
    with patch.object(ToolRegistry, "begin_turn", side_effect=RuntimeError("Tools not ready")):
        try:
            agent.chat("Check again")
        except RuntimeError:
            result = agent.last_turn_outcome
            if result is None or result is previous:
                raise
            assert not result.tool_records and agent.history() == history
            print(result.status.value, result.steps_completed, result.history_preserved)
```

### Check the outcome if a limit notice fails

By the time a callback receives a `step_limit_reached` or `budget_exhausted` notification, the runtime has determined the outcome. Even if the receiver throws, check `agent.last_turn_outcome` for tool results. The task may be incomplete. Never resend automatically.

This one-step offline example simulates a disconnected receiver after calculating 42. The exception reaches the caller. Output is `step_limit_reached 42`.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from deepseek_agent import Agent, RunStatus, Settings
from examples.developers.offline_agent import ScriptedModel

def disconnected(text):
    raise BrokenPipeError("Receiver closed")

with TemporaryDirectory() as directory:
    root = Path(directory)
    settings = Settings(
        api_key="", base_url="https://example.invalid", model=ScriptedModel.model_name,
        system_prompt="Example", workspace_root=root, storage_root=root / "state",
        max_agent_steps=1, max_finalization_steps=0,
    )
    agent = Agent(settings, model=ScriptedModel())
    try:
        agent.chat("How many copies for 3 groups of 14?", on_text=disconnected)
    except BrokenPipeError:
        result = agent.last_turn_outcome
        if result is None or result.status != RunStatus.STEP_LIMIT_REACHED:
            raise
        print(result.status.value, result.tool_records[0].model_result)
```

### Page through tool status

From the repository root, run two offline turns that reuse the same call ID. The calculator runs once per turn. Paging only reads history.

```python
from examples.developers.offline_agent import offline_agent

with offline_agent() as agent:
    agent.chat("How many copies for 3 groups of 14?")
    agent.chat("Calculate again")
    before = None
    while True:
        start, messages, statuses = agent.history_page_with_statuses(4, before)
        for position, message in enumerate(messages, start):
            if message["role"] == "tool":
                print(position, message["name"], statuses.get(position, "unlabelled"))
        if start == 0:
            break
        before = start
```

Output is `6 calculator succeeded` followed by `2 calculator succeeded`. Positions start at zero, exclude system messages and include assistant messages requesting tools. `history_page()` still returns the start and messages. The additional status dictionary uses absolute positions on this page.

Read after the turn. A status page read excludes concurrent conversations, switches and writes. Overlap immediately raises `RuntimeError`. Keep the same session while paging and restart from the latest page after a switch.

Each instance retains the latest 1,024 tool statuses in total. Eviction or restart can remove labels. A missing label tells you nothing about success. History may contain model reasoning, tool arguments and file content. Select only required fields for display.

### Redact fields in a history copy

`agent.history()`, `agent.history_page()` and `agent.history_page_with_statuses()` return independent copies in the source version. Change prompts, arguments or results for display. The originals stay in the session and inform the next turn. Page through long chats to copy only what you need.

Hide the offline calculator input and result on one page, then reread the result from the session.

```python
from examples.developers.offline_agent import offline_agent

with offline_agent() as agent:
    agent.chat("How many copies for 3 groups of 14?")
    start, page, statuses = agent.history_page_with_statuses(4)
    for message in page:
        if message["role"] in ("user", "tool"):
            message["content"] = "hidden"
        for call in message.get("tool_calls") or ():
            call["function"]["arguments"] = "{}"

    original = agent.history_page(4)[1]
    print(page[2]["content"], original[2]["content"], statuses[start + 2])
```

Output is `hidden 42 succeeded`. The example only masks selected fields. Assistant text may repeat inputs or results. Expose only fields approved for sharing.

### List sessions and rename them

`agent.list_sessions()` normally returns independent session copies including messages. Set `include_messages=False` for lists to avoid copying bodies. Each entry retains its ID, title, project, time and plan, with `messages` an empty list. Plans and titles can contain personal data.

Edit the `Session` returned by `start_new_session()`, `load_session()`, `rename_session()` or `move_session()` locally without changing stored data. Call rename or move explicitly to persist changes.

```python
from deepseek_agent.memory import SessionConflictError, SessionWriteConflictError
from examples.developers.offline_agent import offline_agent

with offline_agent() as agent:
    agent.chat("Check quantities")
    item = agent.list_sessions(include_messages=False)[0]
    loaded = agent.load_session(item.id)
    loaded.title = "Temporary display title"
    print(agent.session_title)  # Check quantities
    try:
        agent.rename_session(item.id, "Checklist")
    except SessionConflictError as error:
        print("Save a local copy." if error.pending else "Check the current session.")
    except SessionWriteConflictError:
        print("Refresh the list and check the selection.")
    else:
        print(agent.session_title)  # Checklist
```

Save, clear, rename and move check the version before replacing files. For current-session conflicts, use `SessionConflictError.pending` and `unavailable` to decide whether to offer a copy or reload. A conflicting rename or move on another session raises `SessionWriteConflictError`. Refresh the list. Both inherit `SessionStoreError`. Do not retry automatically.

Use default `list_sessions()` to read other sessions without switching. The list skips unreadable files. `load_session()` checks its target before saving changes in the current chat. Catch `SessionStoreError` to stay put if the target is corrupt.

```python
from deepseek_agent.memory import SessionStoreError

def open_session(agent, session_id):
    try:
        return agent.load_session(session_id)
    except SessionStoreError:
        print("Cannot switch. Check the file or backup.")
        return None
```

The application leaves a damaged target untouched. Call `open_session(agent, session_id)` again after recovery.

### Check for unsaved changes

Read-only `Agent.has_unsaved_changes` compares chat and plan with the last loaded or saved version without disk access. The UI manages drafts. External edits alone do not set it to `True`. Saving still requires conflict handling.

Read after the turn. Access from a callback during a turn immediately raises `RuntimeError`. Show a retry button based on this property and use this logic on click.

```python
from deepseek_agent.memory import SessionConflictError, SessionStoreError

def retry_save(agent):
    try:
        saved = agent.save_session()
    except SessionConflictError as error:
        return "Ask before saving a local copy." if error.pending else "Recheck the session."
    except (OSError, SessionStoreError):
        return "Unsaved. Check disk space and permissions."
    return "Session saved." if saved else "No changes to save."
```

### Share a session directory between instances

Two offline Agents use a temporary directory. After the second renames a session, a list refresh in the first reveals the new title. After the other window adds a reply, the stale window’s request is blocked before reaching the model.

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
        system_prompt="Example", workspace_root=root, storage_root=root / "state",
    )
    reader = Agent(settings, model=ScriptedModel())
    reader.chat("Draft")
    writer = Agent(settings, model=ScriptedModel())
    print(reader.list_sessions(include_messages=False)[0].title)  # Draft
    writer.rename_session(reader.session_id, "Final")
    print(reader.list_sessions(include_messages=False)[0].title)  # Final
    print(reader.session_title, reader.save_session())  # Draft False
    print(reader.load_session(reader.session_id[:8]).title)  # Final
    writer.chat("Additional material")
    attempts = reader.runtime_metrics.api_attempts
    retries = reader.runtime_metrics.retries
    try:
        reader.chat("Continue checking")
    except SessionConflictError as error:
        if error.during_turn:
            outcome = reader.last_turn_outcome
            if outcome is not None:
                for record in outcome.tool_records:
                    print(record.tool_name, record.status.value, record.execution_started)
        else:
            print("Turn did not start. Previous outcome retained.")
        if error.pending:
            print("Ask before saving a local copy.")
        elif not error.unavailable:
            reader.load_session(reader.session_id)
            print("Check records before resending.")
        else:
            print("Unreadable session. Keep draft and check backup.")
    print("Attempts", reader.runtime_metrics.api_attempts - attempts)  # 0
    print("Retries", reader.runtime_metrics.retries - retries)  # 0

    writer.chat("Change the interview schedule")
    try:
        reader.delete_session(reader.session_id[:8])
    except SessionConflictError as error:
        if not error.pending and not error.unavailable:
            reader.load_session(reader.session_id)
        print("Session retained. Review the latest data.")

    # Switch sessions. The selected row changes during confirmation.
    active = reader.start_new_session()
    rows = reader.list_sessions(include_messages=False)
    selected = next(row for row in rows if row.id == writer.session_id)
    writer.chat("Add interview feedback")
    try:
        reader.delete_session(selected.id, expected_session=selected)
    except SessionListChangedError:
        rows = reader.list_sessions(include_messages=False)
        assert reader.session_id == active.id
        print("Select the session again.", [row.title for row in rows])
```

`agent.save_session()` returns `True` after a write, `False` with no local chat or plan changes, and raises on failure. An unchanged session cannot recreate a file another instance deleted. Starting or switching sessions follows this rule too.

`SessionConflictError` inherits `SessionStoreError`. A rename or project move alone allows sending. When the conversation, plan or file availability changes, preserve input and inspect local state.

To delete **another session**, pass the exact displayed row as `expected_session`. Taking a new snapshot after confirmation loses the selected version. A missing, changed, now active or unverifiable target raises `SessionListChangedError`. Refresh and ask for a new selection. Older callers omitting this argument skip the non-current list version check.

To delete **the active session**, omit `expected_session`. The loaded chat and plan are checked. Do not retry `SessionConflictError` automatically. Tool records remain accessible and only a successful deletion switches to a replacement.

- With no local changes, use `load_session()` with a full or unique short ID. Deleted or corrupt files still raise `SessionStoreError`.
- For pending changes, ask before calling `agent.save_session_copy()`. Success returns and activates the copy, preserving the original file. Drafts, the previous inspector and status labels are separate.

When `Agent.chat()` conflicts, `during_turn` indicates whether the turn started. Checks run around dispatch, after approval, at model steps, before retries and on save. Approval indicates consent. Check `execution_started` for actual tool launch. Never retry a conflict automatically. Avoid parallel edits because a gap remains between checks and execution or writes.

The example detects a conflict before the turn. If an initial request fails transiently and another window writes during the retry wait, there is one attempt and zero retries. Both turn and shared budgets spend one. Reported tokens remain, with missing usage marked incomplete.

Treat shared objects returned by low-level `JsonSessionStore.list_sessions()` as read-only. Use `load(session_id)` to get a separate object to edit.

### Check sessions after a failed project deletion

Ask for confirmation before `agent.delete_project(project.id)`. On failure reread both lists without automatically retrying. This temporary example simulates a project save failure after another window changes the title. No model call is made.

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
        system_prompt="Example", workspace_root=root, storage_root=root / "state",
    )
    projects = JsonProjectStore(root / "projects.json")
    sessions = JsonSessionStore(root / "sessions")
    agent = Agent(settings, model=ScriptedModel(), project_store=projects, session_store=sessions)
    project = agent.create_project("Recruitment")
    agent.move_session(agent.session_id, project.id)
    other = JsonSessionStore(sessions.directory)

    def edit_then_fail(project_id):
        other.rename(agent.session_id, "Interview review")
        raise ProjectStoreError("Simulated project save failure")

    with patch.object(projects, "delete", side_effect=edit_then_fail):
        try:
            agent.delete_project(project.id)
        except ProjectStoreError:
            names = {p.id: p.name for p in agent.list_projects()}
            for row in agent.list_sessions(include_messages=False):
                print(names.get(row.project_id, "Uncategorized"), row.title)  # Recruitment Interview review
```

Saving can also raise `SessionStoreError`. If another window changed the chat or plan, let the user reload or save a copy. Restoring membership never resends a question. See [project deletion and recovery](architecture.en.md#session-ownership-when-deleting-a-project).

## Use a live model

Set `DEEPSEEK_API_KEY` in the process environment. This example sends a question to DeepSeek and consumes model allowance. It uses a temporary directory and disables general tools with an empty registry.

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
        system_prompt="Answer briefly in English.",
        workspace_root=root,
        storage_root=root / "state",
        max_model_calls_per_turn=3,
    )
    agent = Agent(settings, tools=ToolRegistry())
    result = agent.chat("Explain Python generators in two sentences.")
    print(result.status.value, result.final_text)
```

For persistent history choose a separate writable `storage_root` per user. `workspace_root` bounds built-in file tools. Keep keys, full conversations and arguments out of public logs.

## Register a read-only tool

This local tool counts characters. The registry checks that input parses as a JSON object. The tool validates field names, types and lengths.

```python
from deepseek_agent.tools import JsonObject, Tool, ToolExecutionError, ToolRegistry


class CountCharacters(Tool):
    name = "count_characters"
    description = "Count characters, including spaces."
    parameters = {
        "type": "object",
        "properties": {"text": {"type": "string", "maxLength": 2000}},
        "required": ["text"],
        "additionalProperties": False,
    }

    def execute(self, arguments: JsonObject) -> str:
        value = arguments.get("text")
        if set(arguments) != {"text"} or not isinstance(value, str) or len(value) > 2000:
            raise ToolExecutionError("Provide only a text string of at most 2,000 characters.")
        return str(len(value))


tools = ToolRegistry([CountCharacters()])
print(tools.get("count_characters").execute({"text": "Hi"}))  # 2
```

Replace `Agent(settings, tools=ToolRegistry())` with `Agent(settings, tools=tools)` to expose it to the model. Omitting `tools` in General loads defaults. Career filters and adds tools according to its business rules.

Tools writing files or calling external services should specify the appropriate `ToolEffect` and `requires_confirmation = True` and validate permissions and targets before execution. Calling `execute()` directly bypasses runtime confirmation. Reserve it for pure computation tests like this one. Custom tools have the Python process’s privileges. Use `WorkspaceGuard` explicitly for files.
