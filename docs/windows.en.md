# Windows desktop

[简体中文](windows.md) · **English** · [Home](../README.en.md)

[Download CareerTask v0.4.2](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2) · [Career guide](career.en.md) · [Developer mode](developers.en.md)

v0.4.2 targets **Windows 10 version 1809 or later and Windows 11 on x64, plus native Windows 11 ARM64**. Start from the desktop or Start menu. Qt Widgets provides native windows. No separate Python or browser is needed. Model conversations require network access.

See the [installation guide](desktop-packages.en.md) for Mac, Ubuntu and Debian.

## Download and install

1. Check system type under Settings → System → About. Expand **Assets** on the official release. Use `CareerTask-Setup-0.4.2.exe` for 64-bit Intel or AMD and `CareerTask-Setup-0.4.2-arm64.exe` for Windows 11 ARM64. The matching `.sha256` file holds the checksum. Source code archives are for developers.
2. Confirm the repository is `YufeiWang-cn/career-task-agent`. The installer is **unsigned**. Windows may block it or show an unknown publisher. Compare the entire SHA-256 with the published digest. This checks file consistency only. Stop if uncertain, if values differ or if organization policy blocks installation. Keep system protections enabled.
3. Double-click the package. Choose the installation and removal language, folder and desktop shortcut. The default is `%LOCALAPPDATA%\Programs\CareerTask` for this user. Start **CareerTask Agent** from Start, the shortcut or `CareerTask.exe` in the installation directory. Keep that directory intact.

## First launch

![Career selected by default with an optional developer mode](images/desktop-setup-en.png)

- **Language** Switch between English and Simplified Chinese at the top right of setup or beside About at the bottom right of the workspace. Installer and app languages are independent. The app remembers your choice. Materials and chat history keep their original text.
- **Key** Use Get API key to visit the [DeepSeek platform](https://platform.deepseek.com/api_keys). Create and paste your own key, then select Open workspace. Model use can incur charges. No shared key is provided. Leave it blank when editing settings later to keep the current key.
- **Balance and usage** Check the top right of the workspace for [DeepSeek balance and local token counts](desktop-en.md#balance-and-token-usage). Account ↗ opens the official platform.
- **Workspace** Use `%USERPROFILE%\CareerTaskWorkspace` or a dedicated project folder. Chats, plans and profiles are separate per workspace. Select the original path to resume.
- **Career** Import a PDF, DOCX, TXT or Markdown résumé up to 5 MB. Confirm before copying an external file. The original stays untouched. Review the message and send to begin. Without a résumé, start from scratch.
- **General** Open Settings and choose General. Try “What is in this folder? Inspect only and leave it unchanged.” Review the path, arguments or patch before a write. You can deny it or stop the turn.

> Conversation text, résumé details and tool results may go to DeepSeek. Remove unnecessary identity numbers and private contact details first. The desktop app provides no Python environment for running user scripts directly. Developer mode leaves file permissions unchanged.

## Read and interact

![Tool argument controls, a calculator result and Python code using sample data](images/desktop-tools-en.png)

| Goal | Action |
| --- | --- |
| Read long code or tool details | Choose Full screen or Copy next to the relevant item. Arguments and results have separate controls. F11 toggles full screen. Esc returns. |
| Search conversations | Ctrl+Shift+F searches sessions. Ctrl+F finds loaded text. Use F3 and Shift+F3 to navigate. Load earlier messages for more history. |
| Send or insert a line | Enter sends, Shift+Enter inserts a line. Drafts stay in this window by session. Save them before quitting. |
| Recover drafts since v0.2.2 | Use Drafts under the editor to rotate through saved drafts in order. Switching chats clears sidebar search and keeps the original input. Wait until tasks finish to switch. |
| Manage projects | Create a project, then right-click a project or chat to rename, move a chat or delete. |
| Review career information | Career memory shows sources and lets you delete facts. Reports show evidence and support review and export. |
| Tune calls | Enable [developer mode](developers.en.md) in Settings for tool loading, budgets and instructions. The [run inspector](developers.en.md#read-the-run-inspector) separates the current session’s turn from cumulative usage. |

### Toggle full screen and return

Press F11 in code, tool details or patch approval. CareerTask remembers the previous window state and reading position. At the lower right of a long patch the view adapts to available space. Press F11 again to return to the previous maximized state and bring the earlier lines and columns back into view. Deliberate vertical scrolling in full screen keeps your new line.

In patch approval, switch between the diff and full arguments, then press F11 to exit full screen. Resizing cannot approve an operation. With Find closed, Esc denies an approval or closes ordinary details. Only explicit approval authorizes execution.

### Find text in detail and approval windows

v0.4.2 installed and source Qt can search code, tool arguments and results, patches and plans. The v0.3.0 installers lack this feature.

1. Choose **Find** at the top right or press Ctrl+F (⌘F on Mac).
2. Enter `resume.md` in a patch, then select Next or press Enter. F3 advances and Shift+F3 goes back. Search wraps in both directions.
3. Switch to full arguments and press F3. The query stays, but search applies only to the active tab. A miss preserves selection and reading position.

Enter in Find never decides approval. **The first Esc closes Find.** A second closes details or denies the operation. Copy original still copies all original text after a match is selected.

### Copy an assistant reply or code

Choose the scope you need.

| Content | Control |
| --- | --- |
| Whole reply including explanations and Markdown | Copy beside CareerTask. |
| One code block | Copy on the code card excludes fences and explanations. |
| A directly returned JSON array or object | Copy original on the generated JSON card matches the complete reply character for character. |

For `{"match":0.9500,"skill":"Python","skill":"SQL"}`, open Full screen for a multiline preview. Switch to Original for the original layout. Copy original on either tab retains both skill fields, `0.9500` and original newlines. When formatting is unnecessary or too large, only Original appears.

### Inspect and copy raw tool text

Choose Copy original beside Parameters or Result. Use Full screen to inspect first. When helpful, JSON objects and arrays have JSON preview and Original tabs. Copy original on either returns the full recorded text.

For `{"count":2.5000,"tag":"A","tag":"B"}` the preview separates all three fields. Copy preserves duplicate tags, trailing zeros and newlines. Select part of a tab and press Ctrl+C for a smaller excerpt.

Plain text, invalid JSON, identically formatted JSON and oversized content show Original only. Copying cannot recover content already truncated by the tool.

### Shortcuts in small windows

The conversation width determines available shortcuts. If opening the sidebar or dragging the divider hides project interview, career memory or reports, open More above the chat. The run inspector may move there in developer mode. When space returns, the buttons reappear and More disappears.

Hover over a shortened title to see the full name.

Keep a project description in the editor and select the interview shortcut under More. The prompt appends to your draft. Continue editing and press Send to begin. Esc closes the menu.

Quick actions and earlier messages are disabled during a task. The progress control still shows the current plan step.

### Continue editing unsent text

Type a question without sending, start a new conversation and use Drafts to return. Here the current chat and two others each have a draft.

![Sample text in the editor with two other drafts](images/desktop-drafts-en.png)

### Recover a question after stopping or losing the stream

After pressing Stop, check the status beneath the editor.

- **Stopping** The app may be waiting for network cleanup. You can still search and copy. Feedback appears beside the notice. Queued tool requests may arrive. Check final tool records for actual execution.
- **Stopped** The unfinished reply was rolled back. Review any tool results before continuing.
- **Complete** A response already saved when you pressed Stop remains. A model may still be closing its response after the final text appears. Rely on status.

Suppose you send “Analyze my résumé”, then type “Prepare interview questions for this job”. If the reply breaks off without tool records, the editor keeps the second question. Use Drafts to review the first before sending it again. Without a second question, the first returns directly.

**If quitting after Stop fails**, v0.4.2 also keeps the rolled-back question when saving fails or you return to the workspace after a conflict. It never resends automatically. With v0.3.0, stop first and copy drafts somewhere safe before closing.

One session can have several drafts. The badge counts only valid drafts outside the editor. Ordinary session switches resume the last edit. Inspect any recorded tool arguments and results before repeating work. Closing the window or deleting a session discards the associated drafts.

If a session temporarily cannot open, its draft goes to the back. Press Drafts again to see the rest. Restore access before closing because drafts have no separate disk copy.

### Review an interrupted task

Since v0.3.0 the interruption notice counts tool outcomes by type.

For two file writes, stopping at the first confirmation produces one denied and one skipped. The first lacked approval and the second never started. Open Full screen next to Parameters or Result for details, then press Esc.

| Status | Next step |
| --- | --- |
| Success | Read the result. Stopping cannot undo completed operations. |
| Failed | Check the cause, file location or input. |
| Denied | Permission was withheld. Confirm what you want before continuing. |
| Skipped | This operation did not run. Decide what to do from the current state. |
| Needs verification | The effect may already exist. For interrupted writes inspect the target before repeating. |

Previous tool labels survive subsequent questions, history paging and switching back. If a second calculation was skipped and later succeeded in a separate turn, each retains its own status.

Each Agent instance keeps the latest 1,024 statuses across sessions in memory. Restarting, changing workspaces or exceeding the limit can remove labels. Saved interruption summaries and details remain accessible. The developer inspector shows only the latest turn on this instance and only in its owning session.

### Unsaved session

Complete means the task ended. A pale yellow notice above the editor flags chat or plan changes still waiting for disk.

1. Keep the window open. Check free space and write permissions. Wait for any task to finish.
2. Choose **Retry save**. Only this chat and plan are saved. Models and tools do not run again. The draft stays in the editor.
3. The notice disappears on success. If another window changed the session, save a local copy to keep both versions or return to the workspace to compare.

Avoid forcing a quit if retry fails because in-memory changes may be lost. A saved confirmation still counts even when list refresh fails.

### Settings unchanged when switching

Save and switch first attempts to save the active session. If another window updated it, the original mode and workspace stay active. The new key, folder and developer options are left unsaved.

- Return to the workspace or press `Esc` to keep the current view.
- For local unsaved chat or plan changes, save a local copy. It appears under Uncategorized in the original workspace. The other window’s changes stay in the original. If this fails, keep the window open and check disk space and permissions.
- Reload, when offered, shows the saved version from the other window.

Reopen Settings and confirm when ready. The app never switches or resends on its own.

### View one session in two windows

Closing a read-only window cannot overwrite new replies or recreate deleted sessions. The same applies to starting or switching chats and changing workspaces.

Before sending, CareerTask checks the session. A title or project change alone allows sending. Changes to the conversation or plan keep the question in the editor or drafts without calling a model or tool.

**Changes during save, clear, rename or move** trigger another check before file replacement. A conflict stops the write. A failed clear keeps the chat and plan visible. For a different sidebar session only the list refreshes. The current input remains. Verify the target before proceeding.

If a conflict occurs when saving a reply after tools ran, save a local copy and review the results. A turn without tool results rolls back with the original question in drafts. Model usage may already have accrued.

Temporary network failures can cause a delayed retry. If another window continues the conversation meanwhile, the retry stops. The initial call still counts and the blocked retry spends nothing. Review the current chat.

If another window edits the chat during approval, a change detected before launch stops the tool even after approval. For three writes and a conflict at the second prompt, only the first file is written. The other two are skipped. The first result stays and the whole request stays out of the editor. A conflict at the first approval without tool records restores the question as a draft.

**Another session was not deleted** if a recent change or unreadable file prevented verification. The active chat stays open and both drafts remain. Open the target from the refreshed list and check the latest content before deleting. If missing, [check backups](#find-a-missing-session).

**The active session was not deleted** if the chat or plan changed during confirmation. The session, editor and other drafts remain. Reloading or saving a copy never resumes deletion. Check the content, then right-click and confirm again if needed.

- Reload for the other window’s progress or return to keep the current view. Review before resending.
- Save pending chat or plan changes as a local copy under Uncategorized. The original remains intact. Tool messages carry over. The inspector and status labels remain with the original and the editor draft stays outside the copy.
- Reload may fail for deleted or corrupt files. Preserve drafts before starting a chat or [checking backups](#find-a-missing-session).

Prefer editing in one window. A model or tool may have run before a concurrent change was detected. Inspect results before retrying. Exactly simultaneous saves can still overwrite each other.

### Where sessions go after project deletion

Sessions move to Uncategorized where you can continue them.

If deletion fails, the app tries to restore sessions moved by this attempt. Feedback, plans and titles changed elsewhere survive. Sessions moved elsewhere stay there and sessions deleted by another window stay deleted.

The sidebar refreshes after failure and input remains. For incomplete recovery, check both the original project and Uncategorized before moving sessions. If refresh also fails, preserve drafts and check permissions and space. Avoid organizing one project from two windows together.

### Find a missing session

Check the workspace, career profile and mode. Clear sidebar search. Startup opens the latest saved readable session. Reading and quitting alone leaves save time unchanged. The list skips corrupt files while keeping other chats usable. With no available session, the app starts an empty one.

**Skipped files stay in place.** A failed switch keeps the current conversation. Preserve drafts, check the data location in About, quit and back up the original directory. Restore the corresponding file from a known good backup and reopen the app. Keep résumés and conversation data out of public issues.

The app never repairs corrupt files automatically.

## Updates and removal

> Like v0.3.0, v0.4.2 x64 requires at least **Windows 10 1809 (build 17763)**. Native ARM64 targets **Windows 11**. Check Settings → System → About.
>
> Before upgrading from v0.2.0 or v0.2.1, save unsent text in every session. Neither version warns before discarding drafts. Since v0.2.2, quitting shows how many chats contain drafts and defaults to returning to the workspace. Confirming exit discards drafts and stops running tasks.

![About with Check for updates and Manage installation, using a sample data path](images/desktop-about-en.png)

Only selecting Check for updates in setup, the sidebar or About queries GitHub for stable releases. Checking never downloads or runs files automatically. For manual upgrades, download and verify the matching installer, save work, quit and use the same installation folder. No prior uninstall is needed.

If GitHub limits anonymous requests, v0.2.1 and later let you check the latest version manually. For v0.2.0 open the [official latest release](https://github.com/YufeiWang-cn/career-task-agent/releases/latest). An unavailable check leaves version status unknown.

### Update now

**For v0.4.1 and earlier, first run the matching [v0.4.2 installer](../README.en.md#download-v042) manually.** Registered Windows Qt installations from v0.4.2 can initiate later upgrades. Source Qt supports checking and opening the release page.

1. Wait for tasks to finish. Select Check for updates in setup, the sidebar or About. For a newer release, only Update now starts downloading.
2. Check progress or cancel the download. The app verifies SHA-256 and refuses to launch a mismatch.
3. Unsent drafts and unsaved settings trigger confirmation before exit. Cancel to copy drafts or save settings. The app exits after handing the installer to Windows.
4. The installer shows progress and replaces the existing app. System trust prompts may appear. This installer is unsigned. Check its source for unknown publisher warnings and keep protections enabled. Reopen About to check the version.

If Update now is missing or download, verification or launch fails, get the matching installer and `.sha256` from the [latest official release](https://github.com/YufeiWang-cn/career-task-agent/releases/latest). Follow [Download and install](#download-and-install) manually. Never run a file that failed verification.

### Uninstall and retain data

Since v0.2.1, About → Manage installation opens the Windows apps list in installed builds. Quit CareerTask and select **CareerTask Agent** (or **职行助手 CareerTask Agent** for a Chinese installation) under Settings → Apps → Installed apps or Apps & features. Check About for the data path.

In v0.4.2, **Clear personal settings** starts unchecked. Only opting in, confirming removal and verifying that the executable is gone clears the current user’s `settings.json` and `language.txt`, including the saved key. Cancellation, silent removal and in-place upgrades preserve settings. Chats, career profiles, usage, logs and workspace files remain either way.

| Location | Content |
| --- | --- |
| `%LOCALAPPDATA%\CareerTask\settings.json` | Mode, workspace, developer options and the key protected by DPAPI for this Windows user. Custom instructions are plain text. |
| `%LOCALAPPDATA%\CareerTask\language.txt` | Qt and Web language choice. |
| `%LOCALAPPDATA%\CareerTask\usage.sqlite3` | Qt’s local token totals by date and model. |
| `%LOCALAPPDATA%\CareerTask\workspaces` | Sessions, projects, task records and career profiles separated by actual workspace path. |
| `%LOCALAPPDATA%\CareerTask\logs` | Local runtime logs. |
| Selected workspace | User files, confirmed résumé copies and exports survive profile removal. |

For full cleanup quit, back up needed content and separately remove the personal data directory and unwanted résumé copies. Keep workspaces containing other projects intact. Moving computers may require reentering the key.

## Build from source

v0.4.2 reads `_runtime-<architecture>-py<version>\deepseek_agent\desktop-version.txt`. v0.3.0 used `_internal`. Architectures and Python runtimes are kept separately without clearing the installation folder during upgrades. The version file is updated with the app, so About and update checks see the new version despite stale Python package metadata.

The [Windows workflow](../.github/workflows/windows-packages.yml) uses native Windows Server 2025 x64 and Windows 11 ARM64 runners. It checks installation in both languages, offscreen startup, removal options and retention. The [acceptance run](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980) covered upgrades from v0.2.2 and v0.3.0 x64 and manual upgrades from matching v0.4.1 architectures. A simulated older Qt client and download response verify digests and arguments before upgrading with the same installer digest. See [release notes](releases/v0.4.2.md). Coverage excludes some Windows desktop versions and live model requests.

On Windows x64 install Python 3.10 or 3.12 and Inno Setup 6. Reproduce the release with Python 3.12 and Inno Setup 6.7.4. ARM64 requires native ARM64 Python 3.12, `-Architecture arm64` on the build script and checksum verification of `CareerTask-Setup-0.4.2-arm64.exe`. From the repository root in PowerShell, use a separate virtual environment and adjust local installation paths.

```powershell
python -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -m pip install -e ".[desktop]" "pyinstaller==6.22.3" packaging
& $python packaging/desktop.py --self-check
.\packaging\windows\build.ps1 -Python $python -ISCC "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
Get-FileHash .\dist\CareerTask-Setup-0.4.2.exe -Algorithm SHA256
```

The [build script](../packaging/windows/build.ps1) uses PyInstaller directory mode, checks prompts and icons, generates notices, runs an offscreen self-check on a temporary profile and compiles the installer. [pyproject.toml](../pyproject.toml) supplies the version. Qt, PySide6 and Shiboken link dynamically. For licenses, source locations and replacement instructions see `THIRD-PARTY-NOTICES.txt` in the installation directory.
