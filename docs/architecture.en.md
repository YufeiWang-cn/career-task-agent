# CareerTask Agent architecture

[简体中文](architecture.md) · **English** · [Home](../README.en.md)

[Windows](windows.en.md) and the default source launcher use native PySide6 Qt Widgets. Qt, Web and CLI share the Agent runtime and career API. Clients collect input, show progress and request permission. The runtime coordinates models, tools and sessions. Career persists facts and dependencies in local SQLite profiles (v3). See [Python API](developers.en.md), [Web](workbench.en.md), [Career](career.en.md) and [validation history](history.en.md).

Both `python main.py` and installed `career-task` delegate to `launcher.py`. It loads `desktop.app` by default or only the selected `web`, `cli` or `eval` module. `--check` reports interpreter, source and dependencies separately. On Windows `scripts/start.cmd` selects the interpreter first.

## Call graph and dependencies

```text
Qt → desktop/app.py → desktop/window.py ───┐
Web → web/server.py → web/controller.py ───┤
CLI ───────────────────────────────────────┴─→ Agent → bootstrap.assemble_runtime
                                                │
                                          AgentRuntime
                                      ┌─────────┼──────────┐
                                Model gateway  Plan/session  ToolExecutor
                                                            │
Direct UI queries ────────────→ CareerApplication ←── Career tool adapters
                                    │
                              CareerUseCases
                              │            │
                        Domain rules  CareerRepository
                                           │
                                SqliteCareerRepository
```

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `desktop/app.py`, `desktop_profile.py`, `desktop_secrets.py` | Launch Qt, isolate workspaces, switch settings and protect Windows keys. |
| `updates.py`, `update_download.py` | Select stable assets by OS and CPU. Verify version, size and SHA-256 around the download independently of Qt. |
| `desktop/updates.py`, `desktop/update_install.py` | Show progress and cancellation, verify the install location and handle drafts and session saves before OS handoff. |
| `desktop/window.py`, `desktop/sidebar.py`, `desktop/transcript.py` | Main window, session and project navigation, history paging and streamed messages. |
| [desktop/turn.py](../src/deepseek_agent/desktop/turn.py) | Manage worker and stop signals. Deliver text, plan and approval events in ordered batches. Unlock only after the end event and worker exit. |
| [desktop/draft_editor.py](../src/deepseek_agent/desktop/draft_editor.py), `desktop/drafts.py` | Keep and rotate per-session drafts. Restore input when appropriate and retain queues across language changes with new controls. |
| `desktop/quick_actions.py` | Allocate shortcuts and More by available width, sharing actions and disabled states. |
| `desktop/bridge.py`, `desktop/viewer.py` | Pass approvals between threads and display arguments and patch differences on the main thread. |
| `developer_config.py`, `desktop/settings.py`, `desktop/inspection.py` | Validate and apply developer settings and show metrics, tool status and schemas. |
| `presentation/inspector.py` | Build read-only Qt snapshots, check turn ownership and separate turn counters from run totals. |
| [presentation/recovery.py](../src/deepseek_agent/presentation/recovery.py) | Decide whether a prompt can be restored. Clients recheck session ownership when consuming the event. |
| `desktop/career.py` | Qt résumé, fact and report windows. |
| `career/resume_selection.py`, `career/presentation.py` | Validate paths, confirm copies and present review state and versioned evidence. |
| `web/static/` | Layout, frame-batched text streaming, plans and approval dialogs. |
| `web/server.py` | Bind to loopback, validate origin and temporary credentials, and serve static assets, JSON and NDJSON. |
| `web/controller.py` | Serialize session operations, project allowed event fields and match single-use approval decisions. |
| `tools/web_sources.py`, `tools/tavily.py` | Shared source validation, outbound text checks, fixed endpoints, response limits and bilingual errors. |
| `runtime/outcome.py` | Turn status, outcome and cancellation contracts usable by Qt and Web without application assembly imports. |
| `agent.py` | Preserve `Agent(settings, ...)`, history methods and exception import paths. Delegate assembly and execution. |
| `bootstrap.py` | Select concrete models, stores and business extensions and assemble dependencies. |
| [runtime/engine.py](../src/deepseek_agent/runtime/engine.py) | Coordinate models, tools, interruption and saving. Normal and closing steps use one flow. |
| [runtime/model_step.py](../src/deepseek_agent/runtime/model_step.py) | Build temporary requests from plan, language, date and feedback. Keep text, reasoning and tool requests separate per response. |
| [runtime/tool_batch.py](../src/deepseek_agent/runtime/tool_batch.py) | Check sessions per call, handle approvals and pauses, record outcomes and account for unexecuted requests after interruption. |
| [runtime/callbacks.py](../src/deepseek_agent/runtime/callbacks.py), `runtime/state.py` | Keep event sequence continuous across steps and batches. Dispatch unified events before individual callbacks. |
| [plan_runtime.py](../src/deepseek_agent/plan_runtime.py) | Manage plan snapshots, execution scope, single-step targets and pauses. |
| [runtime/recording.py](../src/deepseek_agent/runtime/recording.py) | Decide which logging failures must stop work and order turn completion and session saves. |
| `runtime/interruption.py` | Identify unfinished batch requests and generate summaries from structured state. |
| `runtime/contracts.py` | Immutable `RunContext` and business context extension protocol. |
| `runtime/tool_feedback.py` | Suggest corrections from tool status and identify repeated failures, denials and uncertain requests. |
| `runtime/tool_history.py` | Match retained records with history and provide common paging for Qt, Web and Python. |
| `tools/discovery.py` | Search the current mode’s allowed catalog and limit definitions per request. |
| [tools/web_search_results.py](../src/deepseek_agent/tools/web_search_results.py) | Filter and deduplicate snippets offline and merge Chinese and English results. The search tool owns networking and allowances. |
| `career/commands.py` | Typed commands and confirmation policies shared by clients and tools. |
| `career/application.py` | Dispatch commands, enforce approval and input source checks, and coordinate exports. |
| `career/use_cases.py` | Manage revisions, review validation, decisions and recall through transaction protocols. |
| `career/domain.py` | Pure validation and dependency rules independent of SQL, models and UI. |
| `career/ports.py` | Transaction, document reading and report export protocols. |
| `career/context.py` | Select current facts by relevance and allocate profile, document and index space by serialized JSON length. |
| `career/rendering.py` | Render Markdown from a snapshot without database access. |
| `career/tool_adapters.py`, `career/tools.py` | Convert model arguments into commands and define schemas and allowlists. |
| `career/service.py` | Compatibility assembly for local career extensions, turn context and caching. |
| `infrastructure/sqlite_career.py` | SQLite v3 schema, v1/v2 backup and migration, SQL, commit and rollback. |
| `infrastructure/local_reports.py` | Pass workspace limits to export, recheck size and create files exclusively. |
| `career/store.py` | Keep `CareerStore(path)` compatibility. New business code depends on use cases and storage protocols. |

`CareerService.current_user` is a compatibility property for this turn’s user text. It conveys no identity. The runtime explicitly binds a `RunContext` with profile, session, run and turn identifiers and input. Each Agent owns a service instance for one user.

### Change execution and recovery rules

- **Session ownership.** The engine holds the session lock from preflight through interruption recording. Model retries and returning approvals recheck plan and session version through the same entry. Model steps and tool batches cannot independently switch or save sessions.
- **Steps.** After ordinary steps run out, only `update_plan` is exposed. A closing batch containing another tool is rejected before recording history, keeping plans consistent with actual work.
- **Logs.** Operations with possible external effects need a start record first. For successful or uncertain results, log turn completion only after a successful session save. Restart scanning can then find operations needing review.
- **Recovery.** Qt and Web use `presentation/recovery.py` to compare outcomes, sessions and tool records before and after sending. The desktop worker queues a decision and Qt rechecks ownership before filling the editor. Web returns `restore_prompt: false` when rollback is uncertain.
- **Deletion.** `memory/coordinator.py` passes expected versions when deleting current or other sessions and rolling back temporary replacements. Changes survive conflicts. Version checks and OS deletion remain separate operations without cross-process atomicity.
- **Evidence.** Review reuses verified fact versions in one transaction. Rendering uses that same read. File checks during export precede a fresh transaction and new fact validation.

[Architecture tests](../tests/test_architecture.py) check direct `runtime/` imports and constrain UI and database dependencies for career domain, use cases, application and storage protocols. Model steps, batches and callbacks cannot import the engine. Desktop turn control and draft editing cannot import the main window. Connect new UI and storage adapters at assembly.

## Ubuntu desktop package dependencies

The [Linux builder](../packaging/linux/build.py) collects QtGui dependencies through [PyInstaller hooks](https://pyinstaller.org/en/stable/hooks.html). The [project hook](../packaging/linux/hooks/hook-PySide6.QtGui.py) retains defaults and reads the ELF dynamic section only for image plugin `libqtiff.so`. It omits the optional plugin only when `DT_NEEDED` lists `libtiff.so.5`. Compatible dependencies retain TIFF on the same processor.

`check_qt_plugins` requires offscreen, XCB and ICO plugins. It also checks bundled Wayland and all image plugins, comparing ELF architecture before invoking `ldd` with bundled libraries first. The same check runs before packaging, after unpacking and after installation on hosted runners. Preinstalled system libraries may resolve dependencies. Verify the target too. See [Ubuntu plugins](desktop-packages.en.md#ubuntu-image-plugins).

## Configuration and storage

`workspace_root` bounds file access and `storage_root` selects application data.

| Client | Configuration | Data root |
| --- | --- | --- |
| Installed and source Qt on Windows | `%LOCALAPPDATA%\CareerTask\settings.json` without project `.env` | `%LOCALAPPDATA%\CareerTask\workspaces\<workspace ID>\data` |
| `web` and `cli` | Process environment and project `.env` | Project `data/` independent of `AGENT_WORKSPACE` |

Qt derives identity from the normalized absolute workspace path. Sessions and profiles vary by workspace. Key and developer options are shared. macOS uses `~/Library/Application Support/CareerTask` and Linux uses `$XDG_DATA_HOME/career-task-agent`, defaulting to `~/.local/share/career-task-agent`. Only Windows persists keys using current-user DPAPI. Other platforms ask on launch. Workspaces must remain separate from personal data and, for installed builds, the program directory.

All three Qt targets share `packaging/desktop.py` and `packaging/notices.py`. Native scripts verify Qt modules and source manifests against actual libraries. Updates select matching DMG or DEB by system and processor while retaining older universal DMG, AppImage and Windows EXE naming. [Manual builds](desktop-packages.en.md) leave Releases unchanged.

Only `--self-check` loads the [offline chat probe](../src/deepseek_agent/desktop/sdk_check.py). It injects an SDK client with memory transport into `DeepSeekModel`. Two simulated SSE responses split calculator arguments in two chunks, invoke the only registered tool, then verify call ID, result, protocol fields, visible text and both usage records. Incompatibility fails without network fallback. Normal startup creates a client on first request.

General stores `sessions/`, `projects.json` and `runs/` under the data root. Career stores these with `profile.sqlite3` under `career/<profile ID>/`. Résumé copies and exports stay in the workspace.

`JsonSessionStore` takes ownership of decoded JSON to avoid copying the message tree twice. Low-level `list_sessions()` returns shared cached objects treated as read-only. `SessionCoordinator` copies the latest cached session for recovery but takes ownership of explicitly loaded messages. `Session.snapshot()` copies nested messages for callers and shares immutable strings and plans.

Qt, Web and CLI use [`list_sessions(include_messages=False)`](developers.en.md#list-sessions-and-rename-them) to avoid copying all history. Initial scans and changed files still require parsing. Runtime accesses current ID, title and plan as individual fields.

Cache identity includes device, file ID, size, modification time and `ctime`. A hit only queries metadata. A miss reads metadata and content through the same handle and then checks against the path. This catches [another instance](developers.en.md#share-a-session-directory-between-instances) replacing a file while preserving length and modification time.

Replacement allows one reread. With continuous changes, the current result can be the just-read version. Refresh checks again. Missing identity disables caching for that read. The lock protects only the dictionary. A slow read cannot overwrite a newer refresh. Successful saves and deletes invalidate this instance’s entry. External in-place edits preserving all metadata may go unnoticed.

Both scanning and loading by ID use `JsonSessionStore._read_session()`. It checks the root object, first system message, call fields, plan and ID against the filename. Message containers are limited to 128 levels so copying decoded data stays within recursion limits. JSON arguments inside strings do not contribute.

Only validated sessions are cached. Bad files generate warnings without paths, bodies or plan arguments and scanning continues to the latest usable session. Explicit failures raise `SessionStoreError`. The coordinator checks the target before saving pending chat changes. Reloading the same ID retains any newly saved local version. Otherwise it restores disk messages and plan and revalidates tool statuses.

`Conversation` appends complete messages and rolls back from the end without mutating earlier entries. After recovery or successful saving, `SessionCoordinator` tracks message count, last message object and immutable plan. Unchanged state on read-only exit or complete rollback skips copying and writing. A different last object or plan alone triggers saving even at the same count.

Rename and move read fresh disk content without replacing the active chat or those three markers. Comparing against the last actual load or save prevents a rename from hiding external additions.

### Turn completion and saving

A completed text reply and outcome survive a session write failure. Turns containing tool results still report save failures and version conflicts are reported separately. Read [`Agent.has_unsaved_changes`](developers.en.md#check-for-unsaved-changes) after completion for pending conversation or plan changes.

Qt shows a separate warning after the worker finishes. Manual `save_session()` retries update only the title, notice and sidebar on success, preserving selection and draft. Starting a session or changing settings can save the old session before a subsequent step fails, so the window rechecks save status.

### Switch Qt settings

`Application.configure()` validates proposed settings and saves the original session. Only `SessionConflictError` from that save returns control to the original window and stops switching. Once the settings dialog closes, `WorkspaceWindow.resolve_settings_conflict()` reuses recovery controls, defaulting to return. Even a successful copy stops short of opening a new window or writing settings.

Normally the replacement is created first, then settings are saved before swapping windows and restoring geometry. Failure discards the unused window and keeps the original. Initial setup has no original session. Unchanged settings skip saving.

### CLI exit and save

`CliApplication.run()` treats `Ctrl+C` like `/exit` only while awaiting commands. Both preserve the current Agent after write failure for a retry or explicit copy. Interrupts during generation belong to the turn.

EOF at the main prompt attempts one save. `Agent.save_session()` returning `False` means no changes and normal exit. Write or version exceptions produce a short stderr notice and return `1`. The module entry, `cli.main()` and unified launcher propagate the same code.

Windows `scripts/start.cmd cli` chooses the interpreter through the launcher. If the waiting parent Python also receives `Ctrl+C`, it keeps waiting for the same child and returns its status without interrupting an ongoing copy or restarting a command.

### Multiple-window conflicts

`Agent.chat()` checks disk within session exclusion. A preflight `SessionConflictError` leaves the previous outcome unchanged and starts no turn. Qt and Web distinguish this from interruption with `during_turn` and offer a copy based on `pending` after rollback.

Within a turn, checks precede model steps, tool dispatch and writing `tool_started`. The last check follows request callbacks and approval. `ToolExecutionBlocked` returns the cause and decision to the runtime and stops later calls in the batch. A lone `confirmation_requested` is never reported as an unknown outcome on restart.

One model step can involve several requests. `AgentRuntime` checks the first. `RetryingChatModel.stream(before_retry=...)` rechecks after backoff, even with zero delay, before spending turn or shared allowance. Stop signals are checked around that operation. Retry code has no session storage dependency and avoids disk reads per chunk.

`SessionConflictError` goes directly to the runtime. Original usage remains. Unsent attempts count toward neither retries, budget refusals nor model successes or failures. Log `phase=scheduled` indicates intent. `RuntimeMetrics.retries` gives the actual count.

Custom models signal temporary failures with `RetryableModelError`. Without an HTTP response, local backoff avoids importing the OpenAI SDK for headers. SDK `RateLimitError` still honors `Retry-After` within the per-wait cap.

Without tool results the runtime rolls back the question and restores the plan. With results it keeps them, fills missing requests as `skipped` and adds a local interruption summary. Approved but blocked requests retain approval with `execution_started` set to `False`. Filled records do not count in `tool_calls_completed`. No further write to the conflicting file is attempted. Logs flag unsaved effects for verification.

Storage keeps file identity and times from reads. It records the temporary file version at save to avoid mistaking immediate replacement by another process for its own write. Matching versions need metadata only. Missing or changed identity triggers rereading by full ID and comparison of creation time, messages and plan. Title, project or update-time-only changes inherit disk values. Legacy plans without IDs receive stable session-based identities.

Save and clear use the version from `check_current()`. Rename and move use the freshly read target version and copy only comparison metadata. `JsonSessionStore.save(expected_session=...)` rechecks after writing the temporary file and before replacement. Without identity it compares text digests. Changes, disappearance or unreadability discard the temporary file and raise `SessionWriteConflictError`. New sessions and copies get fresh IDs. Idle exit skips writing.

`SessionCoordinator` identifies the active chat by full ID and converts its write conflicts to `SessionConflictError`. The runtime avoids reporting this as successful text completion or rewriting tool records. Other session conflicts require a list refresh without reloading the active conversation.

No cross-process lock covers the final check and replacement. Concurrent writes remain possible and started tools cannot be undone. On user choice [`save_session_copy()`](developers.en.md#share-a-session-directory-between-instances) saves the local chat and plan under a new ID and activates it on success. Run records and tool statuses remain with the original.

To delete the active session, `SessionCoordinator` checks the loaded full ID and then verifies a short ID still uniquely selects it. A vanished original cannot cause deletion of another matching prefix. It checks again after creating a blank replacement and before deleting. On failure it tries to remove only an unchanged replacement and keeps anything used elsewhere or unverifiable.

The Qt sidebar clears drafts through the main window only on deletion success. An active conflict offers reload or save a copy. The user must choose the operation again after recovery.

For another session, the Qt sidebar keeps the selected row and active ID from menu opening. Refresh or switching invalidates the action. Confirmation passes the original row as `expected_session` to check full ID and file version. A short ID must still uniquely match. `SessionListChangedError` triggers only list refresh, leaving active chat recovery controls untouched.

Rows omit message copies. Where available, file identity enables metadata checks without rereading. Otherwise the initial read computes a text digest and only the target is reread before deletion. Metadata and digests stay out of JSON. A gap prevents cross-process atomic deletion.

For conflicts with local changes, Web keeps a temporary `copy_id` on the current session. It appears in the chat’s terminal NDJSON event, HTTP 409 for failed switches or read-only `state`. Rejection before sending restores the draft. Retained tool results require verification.

When the user [saves a local copy](workbench.en.md#keep-a-local-copy-after-a-conflict), `Workbench` checks full source ID and `copy_id` under exclusion. Success invalidates the token before rendering page data. Repeating a lost response after switching back cannot create another copy. Failure retains it for manual retry. A successful switch or new turn invalidates old tokens.

### Save a Web session

`Workbench` reads `Agent.has_unsaved_changes` after a turn while holding its lock. Read-only `state` returns `unsaved`. Terminal NDJSON adds it only for pending changes. A text reply can have both `status: "completed"` and `unsaved: true`.

- An eligible session receives `save_id`. [Retry save](workbench.en.md#retry-saving-the-current-session) posts `action: "save"`, full `expected_session_id` and `save_id` to `/api/state`. The server checks idle state, then both IDs, and storage checks disk version.
- Failed writes permit manual retry. New turns, switches and successful saves invalidate old IDs. File conflicts use `copy_id` for a user decision. Both IDs are process-local.
- Save responses include result, ID, title and available list metadata without resending message bodies. List failure omits `sessions` without invalidating the save. Read-only sync on an unsaved session can report `sessions_unavailable` while history and retry remain available.

### Session ownership when deleting a project

`SessionCoordinator.delete_project()` first saves pending local changes. It checks each member by full ID and creation time, moving only sessions still in the target project. It records versions before and after each successful move to Uncategorized. It rechecks the project and members before deletion and stops on project changes or remaining members.

On exception, verify the project still exists and process completed moves individually. Restore original ownership and update time for unchanged uncategorized sessions. For edited ones restore only membership, keeping latest messages, plan, title and timestamp. Skip records deleted, replaced or moved elsewhere. Continue other recoveries after a failure, then report `ProjectStoreError` without raw file errors.

Both move and recovery check versions after writing a temporary file and before replacement. Concurrent writes remain possible and there is no transaction spanning project and session files. A crash requires [manual verification](windows.en.md#where-sessions-go-after-project-deletion).

### Developer mode and tool scope

Developer options tune tool loading, model calls, output limits, steps and instructions under the same mode-specific allowlist and approval policies. Career has no commands. Installed General permits selected Git commands and rejects local Python because `sys.executable` points at the app. Source Qt uses a local interpreter. Project-configured clients also offer Docker isolation.

## Confirmation boundaries

Saving or deleting facts, accepting or rejecting reviews and exporting reports require approval. After `ToolExecutor` approval, model adapters call `CareerApplication.execute(..., confirmed=True)`. Qt career memory rechecks the selected version after delete confirmation. CLI `/forget` and desktop review and export commands use local confirmation without calling a model.

Qt `CareerReportDialog` compares complete reports including ID, state and evidence versions across refreshes. After accepting or rejecting, the `DecideReview` result becomes the comparison baseline, preserving that notice. Switching reports, changed content or read failure clears it. Notices are window-local. Files and records remain.

The application defaults to `confirmed=False`. Only a trusted local caller that obtained approval may set `confirmed=True`. The browser sends the pending request ID and decision. Server `ApprovalGate` verifies liveness. A 180-second timeout, cancellation or repeated submission cannot authorize execution. This single-user service omits cross-process approval recovery and multi-user identity management.

Selecting an internal résumé inserts a verified relative path into the prompt. External selections require copy permission and create renamed copies. Only sending lets the model request import. Internal `CareerStore` and `CareerUseCases` do not display dialogs.

## Transactions and compatibility

- Current fact changes, history append and history trimming share a SQLite transaction.
- Store `generation` changes only after commit. Within a turn, cache profile context by generation and current user text. Replace only after successful construction. New turns clear the cache to see other instances’ commits.
- Keep database paths compatible. Back up before v1/v2 to v3 migration and roll back failures. Preserve content without authenticating old dependencies or inventing export records.
- Draft and report save transactions capture fact versions. Reports combine references from drafts, findings and individual changes.
- A pure renderer produces Markdown from findings, general_advice and changes. Legacy markdown input archives unverified material only.
- `CareerStore.connection()` remains for existing local diagnostics. New code uses storage protocols.
- Database transactions and file exports remain independent without cross-system atomicity.

## Events and client compatibility

Qt uses `AgentChatRunner` in `presentation/chat_runner.py`. A worker queues events. Main-thread `QTimer` drives rendering and approvals. Closing approval or cancelling cannot authorize execution. Startup requires no browser service.

Detail and approval dialogs share `desktop/viewer.py`. F11 records horizontal and vertical positions per tab. Qt may constrain positions to smaller scroll ranges as the view expands. On return, `rangeChanged` restores affected positions, including hidden tabs when shown. User scrolling preserves the new position for that axis. Resizing leaves approvals and original copy text unchanged.

Both dialogs use [ViewerSearch](../src/deepseek_agent/desktop/viewer_search.py). Search reads only the active `QTextDocument` from the selection edge in the requested direction and wraps once if needed. Only matches move the cursor. Switching tabs clears previous feedback and retains query and selections. Find handles Enter and Esc separately from the approval decision.

`presentation/markdown.py` detects whole-reply JSON arrays and objects before newline normalization. Generated code blocks display formatted `MarkdownBlock.text` with `json_source` referencing the complete reply. Qt previews a few lines and retains originals for full screen and copying. Fenced JSON remains ordinary code with explanations excluded from copying.

Qt tool controls reference argument and result strings directly from history. Details format on demand. Paging releases previous references. Shared `presentation/json_preview.py` validates syntax and adjusts whitespace outside strings only, retaining repeated keys, numeric spelling and escapes. Inputs above 131,072 characters, nesting over 64 levels or formatted output above 524,288 characters show original only. Copy original on either tab uses the same source string to avoid widget newline conversion. Approval still has an independent argument and diff review flow.

Qt decides stopping state from task and signal together. While waiting it processes queued tools, plans, approvals and completion without letting progress overwrite the status bar. Search and copy feedback coexist with the stopping notice. Final status comes from the runtime after the terminal event and worker exit. The stop signal clears next turn and has no idle effect.

Mode and developer settings determine shortcuts. Earlier messages and plan progress have separate positions. Actual widths and spacing determine which actions fit. Remaining items keep their order under More, invoking the same buttons with main-window task locking. Splitter and font changes recalculate layout.

Qt keeps the current draft in the editor and others by session ID in memory. Exit and settings count only nonblank drafts. Confirmation omits text. Returning keeps tasks running.

On confirmed exit during a task, Qt locks the editor and requests cancellation. After completion `drain()` restores drafts according to the outcome before requesting close. `closeEvent()` cancels closing and restores editing on save failure or conflict. Another exit recounts drafts. Successful close never writes drafts into history.

The [draft queue](../src/deepseek_agent/desktop/drafts.py) restores the most recently edited draft on sidebar selection and rotates other drafts in storage order. An unreadable file can vanish from the list temporarily. Only confirmed sidebar deletion removes its drafts. Failed opening preserves current input and filters and moves the target draft to the end.

After version checks `AgentRuntime` saves message and plan rollback points, assigns a turn ID and initializes model allowance, tools and career context. Initialization failure rolls back input and plan and records failure under the new ID. Keyboard interruption counts as cancellation. Only limits reached inside the execution loop add a notice to chat.

Qt retains original input for the turn and releases the reference afterwards. On failure or cancellation, `history_preserved` and tool records indicate rollback. An empty editor receives the question. A newer nonblank draft stays put and the question joins the queue. Turns with retained tool results cannot become pending sends. Recovery sends nothing. New drafts during exit confirmation require another confirmation.

`RetryingChatModel` checks cancellation before forwarding chunks, after callbacks, on usage and at stream end. Active synchronous reads need to return or time out. Stopping prevents another chunk request or retry but retains spent allowance. Reported usage takes priority, otherwise observed content is estimated and marked incomplete. `DeepSeekModel` explicitly closes the current stream at iteration end and keeps the client reusable.

`AgentRuntime` rechecks cancellation after ordinary or single-step closing text callbacks and before appending assistant text. A stop in the last tool callback gives a stopped outcome without a step-limit notice. Clients rely on terminal status for drafts and tool records so a saved reply remains completed.

At a step or call limit, normal save policy and outcome determination precede local notices through `on_event` and `on_text`. Session exclusion still applies but rollback handling has ended. A disconnected receiver propagates an exception without changing the outcome, appending interruption text or saving tool results again. Mid-generation callbacks still use interruption rules.

Batches run serially in request order. On interruption with any tool results this turn, the runtime inspects only the last batch and immediately following results. In order it adds `skipped` records and paired `tool` messages for remaining calls. Call IDs may repeat across batches. Recovery issues no approvals, calls or execution events. Future concurrent dispatch would need per-batch pairing instead of slicing by returned count.

Interruption summaries contain fixed text and counts and are saved as assistant messages. Turn-end status recording includes `skipped` entries without live events. The runtime walks back from history end to the turn boundary and checks session, name, call ID and returned text in order. Only complete matches enter the cache. Files and model inputs stay unchanged.

Each Agent instance keeps the latest 1,024 statuses across sessions. Keys use session ID and absolute position excluding system messages. Values contain status and an in-process comparison hash without arguments, result text or message objects. Reload removes truncated or mismatched entries. Successful clear or deletion frees all session labels. Qt and Web read [`history_page_with_statuses()`](developers.en.md#page-through-tool-status) without guessing by call ID.

`AgentRuntime.history()` copies visible messages including nested calls and argument dictionaries. `history_page()` slices before copying and can share immutable strings. `history_page_with_statuses()` checks the same page copy. [Redacting copies](developers.en.md#redact-fields-in-a-history-copy) preserves future model input and tool results. Internal saves read `Conversation` directly.

The inspector reads only the latest turn on this instance and shows per-turn allowance and tool statuses only in its owning session. Switching keeps the result until the next turn. Successful clear or deletion releases the result and temporary records. Storage failure leaves them intact. Run metrics and shared allowance remain tied to their instance or batch.

A nonblocking instance lock covers `chat()`, `history_page_with_statuses()` and public operations writing or replacing sessions, including project removal that moves chats. Paging holds it until messages match labels. Turns hold it from rollback checkpoint through tool execution and interruption persistence. Reentrant callbacks fail immediately to avoid waiting on themselves. Runtime state reads use a separate lock released during tool initialization.

Clients display text, tool calls, results and plans through `AgentEvent` with `run_id`, `turn_id` and increasing per-turn `sequence`.

`Agent.chat` retains `on_text`, `on_tool_call` and `on_tool_result` for existing callers. Clients subscribe only to unified events to prevent double rendering. The terminal result remains `TurnOutcome` or an exception carrying it.

Web converts in-process events to NDJSON. Text, plan, tool start and result stream separately, matched by tool ID. A distinct `done` or `error` ends the run. History paging omits system prompts, reasoning and arguments. Returned tool text may still contain private data. Check saved history after disconnect because streaming lacks resume.

Clients bind stopping to the current request. Late events update cards without replacing the stopping notice or reopening approval. A failed stop submission can be repeated for that request.

## Tool discovery and failure feedback

Project `AGENT_TOOL_MODE=all` corresponds to loading all in Qt developer settings and `search` to on-demand retrieval. Assembly first creates the General or Career allowlist, then a searchable catalog. Initial requests include planning, time, calculation and common mode-specific reads. Unconfigured online tools and writes or commands outside Career’s allowlist stay out. Callers managing injected registries can explicitly call `enable_search(always)` after registration.

For example, search with `{"query":"write_text_file"}`. Matching considers exact names, name words, adjacent Chinese characters and descriptions, sorting by score descending then name. Exact matches expose one definition and keywords up to three. Definitions remain visible on subsequent requests until the next turn. Discovery never runs tools or bypasses approvals, workspace limits, call allowances or closing restrictions.

Offline General starts with 6 instead of 10 definitions, reducing compact UTF-8 JSON from 6,291 to 3,450 bytes. This measures definition transfer only. Each lookup can add a model round trip. Live total cost and success rates remain unmeasured.

Repeated requests are identified by name and normalized JSON arguments regardless of key order, indentation or call ID. Raw errors and arguments stay out of system prompts.

| Result | Next step |
| --- | --- |
| First failure | Suggest checking parameters and prerequisites or changing approach. |
| Two consecutive identical failures | Skip further identical requests with paired results and ask for another strategy or an explanation. |
| Denial or unknown outcome | Block identical requests for this turn. Verify unknown outcomes read-only first. |
| Success | Clear ordinary failure counts. Denial and uncertain-result protection still applies. |

Turn-end resets this policy. Business idempotency across turns needs separate handling. Model alternatives still need evaluation. Check offline with `python tests/run_suite.py --pattern test_tool_discovery.py` and `python tests/run_suite.py --pattern test_tool_feedback.py`.

## Stopping and allowances for search and extraction

Single and balanced search and page extraction share [`WebRequestBatch`](../src/deepseek_agent/tools/web_requests.py). The tool thread checks cancellation and deadlines before each submission and registers usage and deduplication only after acceptance. Workers wait for pool acceptance before network access so a failed thread launch cannot leave another worker sending a queued task.

| Tool | Network requests | Automatic allowance |
| --- | --- | --- |
| `web_search` | One for a single scope or parallel domestic and international for `balanced`. | Count each submitted branch with one shared deduplication entry. Stopping between submissions spends one. |
| `read_web_page` | All URLs submitted in one request. | Count submitted pages and record normalized URLs. Expiry before submission registers nothing. |

Both tools share four process-wide slots, allowing a second balanced batch while the first finishes. Reserve all required slots before starting. Insufficient capacity releases reservations and rejects the whole batch without queuing. Submitted work returns slots on completion or cancellation. A new turn resets allowances while ongoing requests still occupy slots.

`wait(..., return_when=FIRST_COMPLETED)` wakes when any branch is ready. With cancellation or a deadline, each wait is at most 100 ms and bounded by remaining time. Scheduling and processing add overhead. Otherwise wait directly for completion.

Ordinary single-branch errors enter `errors`. The other branch remains available with `partial_failure`. Cancellation and batch deadlines apply outside branch error handling. Interruption after search or extraction submission records `result_unknown` for provider usage verification.

`shutdown(wait=False, cancel_futures=True)` cancels pending work. Active synchronous HTTP requests continue to return or timeout and may delay interpreter exit. Workers return responses only. The tool thread merges and accounts for them. Late responses cannot affect the next turn.

## Design references

| Reference | Application here |
| --- | --- |
| [Tencent tRPC-Agent-Go events](https://trpc-group.github.io/trpc-agent-go/zh/event/) | Separate text deltas, tool results and completion. Clients choose rendering for shared event meanings. |
| [Python wait and shutdown](https://docs.python.org/zh-cn/3.10/library/concurrent.futures.html#concurrent.futures.wait) and [bounded semaphores](https://docs.python.org/zh-cn/3.10/library/threading.html#threading.BoundedSemaphore) | Collect network results on completion and limit requests still in flight across turns. |
| [Tencent tRPC-Agent-Go sessions](https://trpc-group.github.io/trpc-agent-go/zh/session/) | Separate session context and shared data. Filter the latest turn by session within local workspaces and profiles. |
| [CloudWeGo Eino ToolSearch](https://www.cloudwego.io/zh/docs/eino/core_modules/eino_adk/eino_adk_chatmodelagentmiddleware/middleware_toolsearch/) and [Anthropic tool discovery](https://www.anthropic.com/engineering/advanced-tool-use) | Expose frequent tools and a catalog, adding definitions on demand using local keyword ranking. |
| [Google ADK loop control](https://adk.dev/agents/workflow-agents/loop-agents/) and [LangGraph workflows](https://docs.langchain.com/oss/python/langgraph/workflows-agents) | Separate execution, feedback and stop conditions. Use the next bounded request for failure feedback. |
| [CloudWeGo Eino human intervention](https://www.cloudwego.io/zh/docs/eino/core_modules/eino_adk/agent_hitl/) and [OpenAI Agents SDK approvals](https://openai.github.io/openai-agents-python/human_in_the_loop/) | Pending operations live in server process memory. Decisions apply to one call and stop applies to the turn. |
| [DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/) | Separate intermediate chunks, tool completion and usage. Never execute a truncated batch. |
| [OpenAI Agents SDK streaming](https://openai.github.io/openai-agents-python/results/#streaming-lifecycle-and-diagnostics) | Distinguish final visible text from completion. Wait for runtime cleanup before updating terminal status. |

## Add a capability

1. Define the command and confirmation policy in `commands.py`.
2. Connect it at the application entry. Place rules in domain functions or use cases.
3. Extend specific ports and infrastructure only for new external access.
4. For model calls add a schema and mapping without duplicating business rules.
5. Test invariants, transaction failure and consistency across clients.
