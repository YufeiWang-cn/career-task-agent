<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong> ｜
  <a href="#download-v042"><strong>Download</strong></a> ·
  <a href="docs/desktop-en.md#choose-an-installer">Setup</a> ·
  <a href="#career">Preview</a>&nbsp;·&nbsp;<a href="https://github.com/YufeiWang-cn/career-task-agent/issues">Feedback</a>
</p>

[![CareerTask Agent for Windows, macOS and Linux. The Career and General workspaces help you prepare a résumé, assess a job, review code and plan tasks.](docs/images/hero-en.png)](docs/images/hero-en.png)

<p align="center">
  <a href="https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2"><strong>Download v0.4.2 (English and Chinese)</strong></a> ·
  <a href="docs/desktop-packages.en.md">Installation</a> ·
  <a href="docs/career.en.md">Career guide</a> ·
  <a href="docs/workbench.en.md">Web workspace</a> ·
  <a href="docs/developers.en.md">Developer mode</a>
</p>

# CareerTask Agent

> The [current stable release](https://github.com/YufeiWang-cn/career-task-agent/releases/latest) includes seven installers. Choose one for your operating system and processor, then download its matching SHA-256 file.

[Desktop guide](docs/desktop-en.md) · [Run from source](docs/desktop-en.md#run-from-source) · [Developer quick start](#developer-quick-start) · [Report an issue](https://github.com/YufeiWang-cn/career-task-agent/issues)

The [English desktop guide](docs/desktop-en.md) covers both modes. Each detailed guide links to its Simplified Chinese edition. [中文使用说明](docs/desktop-zh.md) · [从源码启动](docs/desktop-zh.md#从源码启动)

**Turn project experience into a résumé you can back up. Review a plan before an agent changes your files.** CareerTask brings both workflows into a native desktop app powered by DeepSeek.

The default v0.4.2 desktop app uses Qt and supports **English and Simplified Chinese**. Choose **English / 中文** at the top right during initial setup or next to **About** at the bottom right of the workspace. Select **简体中文** to switch back. CareerTask remembers your choice and leaves your documents, chat history and code intact. In the optional Web workspace launched from source, switch languages next to the model selector. Wait for the current task to finish before switching. The assistant follows explicit language requests and otherwise uses the language of your question.

[Download the latest source ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) · [Choose your platform](docs/desktop-en.md#choose-an-installer) · [Platform and build notes](docs/desktop-platforms.md#macos-and-linux-packages)

> [v0.4.2 release notes](docs/releases/v0.4.2.md) · [Find your installer](#download-v042). Run the Web workspace from source. It shares the Qt language preference. The [older v0.3.0 installers](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) have a Chinese interface only.

**Balance and usage** · The v0.4.2 Qt app shows your DeepSeek balance in the workspace. Open [Usage](docs/desktop-en.md#balance-and-token-usage) for local token counts by day, week, date range or model. **Account ↗** opens the official platform. The screenshots use demo figures.

<details>
<summary>View a sample balance and local token breakdown</summary>

[![Local usage by date and model with input tokens, output tokens and each day’s share](docs/images/usage-en.png)](docs/images/usage-en.png)

The initial range covers the last 30 days. Weeks start on Monday and include only the selected dates. Select **Refresh balance** to check the account associated with your key. Usage combines reported counts across keys and workspaces in this Qt app on this device. For the full bill, check the [DeepSeek platform](https://platform.deepseek.com/).

</details>

## Career

Start with a résumé or a single project. Import a PDF, DOCX, Markdown or text file, compare it with a job description, and practice answering questions about your role.

In a new Career chat, choose **Import résumé** if you have a draft or **Build my résumé** to start from scratch. Use **Assess a role** to compare a job description with your experience, or **Practice an interview** to rehearse.

[![Career welcome screen with Import résumé, Build my résumé, Assess a role and Practice an interview](docs/images/desktop-welcome-en.png)](docs/images/desktop-welcome-en.png)

**From a project to a résumé bullet** · Describe your part in the project, then add details you can verify.

[![Career workspace in English showing a résumé bullet for a library search API](docs/images/desktop-en.png)](docs/images/desktop-en.png)

In this fictional conversation, the applicant adds a detail about 5,000 sample records. The revised bullet makes clear what the number measures. The example uses scripted offline replies. Select the screenshot to enlarge it.

**Try asking** “I worked on a course registration system. Ask about my responsibilities and technical decisions first. Then suggest changes for a backend internship.” [Career guide](docs/career.en.md)

**Try asking** “Interview me about one project. Ask one question at a time and use only details I confirm.”

- **Career memory** keeps the original quotations behind your confirmed facts.
- In **Career reports**, review suggestions, inspect their evidence and export Markdown. Updating a fact marks dependent reports as outdated. Existing exports are protected from accidental overwrites.
- You decide what to submit. CareerTask does not apply for jobs automatically.

## General

Open a dedicated project folder. Explore the workspace, review code, plan a change or organize documentation. Inspect tool arguments, target paths and proposed edits before approving an operation. You can also search and edit files in the workspace and read code or tool results in full screen.

[![General workspace in English with shortcuts to explore a project, plan a task, review code and organize documentation](docs/images/desktop-general-en.png)](docs/images/desktop-general-en.png)

**Try asking** “Read this project without editing it. Show me the entry points and dependencies, propose a plan and wait for my approval.” [Developer mode](docs/developers.en.md)

Rejecting a single operation skips that request. Stopping the turn also cancels later steps. Completed actions stay in effect. After an interruption, check any uncertain results before retrying. Use **F11** for full-screen reading and **Ctrl+F** to search in Qt.

Under **Settings → Developer mode**, adjust tool loading, budgets and custom instructions or inspect the current run. Operations that need approval still ask first. Optional search and Docker command isolation are configured separately in the CLI and Web clients when running from source.

## Quick start

### Choose a desktop client

| Client | Where to switch languages | Availability |
| --- | --- | --- |
| Standard Qt | Top right at first setup, then bottom right next to **About** | [Install v0.4.2](docs/desktop-en.md#choose-an-installer) or run from source. The updater lists official releases only. Check the commit and SHA-256 for any [preview](docs/desktop-en.md#choose-a-preview-package). |
| Optional Web | **English** or **简体中文** next to the model selector at the top | Launch separately from source. Web reads the language preference it shares with Qt when the service starts. |

### Download v0.4.2

Choose one installer for your operating system and processor. No separate Python installation or terminal is required. [All release files and checksums](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2)

| Target system | Processor | Installer | Checksum |
| --- | --- | --- | --- |
| Windows 10 (1809+) or 11 | Intel / AMD x64 | [Windows x64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe.sha256) |
| Windows 11 | Native ARM64 | [Windows ARM64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe.sha256) |
| macOS 13+ | Apple silicon | [Mac ARM64 · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg.sha256) |
| macOS 13+ | Intel | [Intel Mac · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg.sha256) |
| Ubuntu 22.04 / 24.04 or Debian 12 / 13 | Intel / AMD x64 | [Linux amd64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb.sha256) |
| Ubuntu 24.04 or Debian 13 | ARM64 | [Linux arm64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb.sha256) |
| Ubuntu 22.04 or Debian 12 | ARM64 | [Linux jammy-arm64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb.sha256) |

The native Windows ARM64 package targets Windows 11. On Linux ARM64, choose `jammy-arm64` for Ubuntu 22.04 or Debian 12, and `arm64` for Ubuntu 24.04 or Debian 13. Both Mac builds target macOS 13 or later. The table shows build targets. For the scope of testing, see the [release notes](docs/releases/v0.4.2.md) and [platform notes](docs/desktop-platforms.md#macos-and-linux-packages).

<details>
<summary>Older v0.3.0 installers (Chinese only) and checksums</summary>

### Download v0.3.0

Choose one installer for your operating system and processor. You can install it without Python or a terminal. [All release files and checksums](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0)

| System | Processor | Installer | Checksum |
| --- | --- | --- | --- |
| Windows 10 (1809+) or 11 | Intel / AMD x64 | [Windows x64 · EXE](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe.sha256) |
| macOS 15+ | Apple silicon | [Apple silicon · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg.sha256) |
| macOS 15+ | Intel | [Intel Mac · DMG](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg.sha256) |
| Ubuntu 24.04 Desktop | Intel / AMD x64 | [Ubuntu x64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb.sha256) |
| Ubuntu 24.04 Desktop | ARM64 | [Ubuntu ARM64 · DEB](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb.sha256) |

> **Mac compatibility correction** · The PySide6 6.10.3 libraries in both published DMGs require macOS 15 or later. Do not use these downloads on macOS 13 or 14.

</details>

Check **About This Mac** for the chip, or **Settings → System → About** on Ubuntu for processor details. Windows installers are unsigned and the Mac app is not notarized. Review the [installation requirements and precautions](docs/desktop-packages.en.md) and compare your download with its SHA-256 file.

### First launch

1. On Windows, double-click the EXE and choose an installation folder and whether to create a desktop shortcut. On Mac, open the DMG and drag CareerTask to Applications. On Ubuntu or Debian, open the DEB with your software installer.
2. Open CareerTask, select your language at the top right of setup and enter your [DeepSeek API key](https://platform.deepseek.com/api_keys). On macOS and Linux, enter it again at each launch. Choose a dedicated workspace outside the installation and personal data folders.
3. In Career, import a résumé or start with your experience. Review the prepared message before sending it. For files and code, switch to General in Settings.

Before upgrading, save unsent drafts, back up your workspace and profile, and quit the app. Choose the package for your system and processor. The v0.4.2 uninstaller keeps personal settings by default. Windows offers a checkbox during removal. On Mac and Linux, open [Uninstall options](docs/desktop-platforms.md#optional-settings-cleanup-during-uninstall) from setup or About. See [installation, upgrades and removal](docs/desktop-packages.en.md) and [updates, removal and backups](docs/desktop-en.md#updates-removal-and-data).

**Upgrading from v0.4.1 or earlier?** [Download v0.4.2](#download-v042) and install it manually once. When you run Qt from source, you can only check for updates and open the release page.

## What's new in the standard v0.4.2 release

**Update from the app.** When a newer stable release is available, choose [Check for updates → Update now](docs/desktop-en.md#update-now) in the installed Qt app. CareerTask selects the installer for your system and processor, then verifies its SHA-256. You can cancel the download. If verification fails, the installer won’t run.

- **Windows** starts the upgrade and shows progress. You may need to confirm a system prompt because the installer is unsigned.
- **macOS** opens the disk image. Drag CareerTask to Applications and confirm replacement.
- **Linux** opens the DEB in your system installer. Confirm the upgrade there.

CareerTask also checks for changes from other windows before deleting a chat. A fix prevents slow writes from causing gaps when several conversations record token usage at once. [Read the v0.4.2 release notes](docs/releases/v0.4.2.md)

## What's new in the standard v0.4.1 release

Switch languages, check balance and usage from the main window, and [find text](docs/windows.en.md#find-text-in-detail-and-approval-windows) in detail and approval windows. Switching career reports clears the previous report’s export and review messages. You can also choose whether to clear personal settings during removal. [Read the v0.4.1 release notes](docs/releases/v0.4.1.md) · [v0.4.1 installers and checksums](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.1)

## What's new in the standard v0.3.0 release

These features remain available in v0.4.2.

| Situation | What you can do |
| --- | --- |
| A reply stops after you start typing your next question | A rolled-back question returns to the editor. If you have new text, switch between the two under [Other drafts](docs/windows.en.md#recover-a-question-after-stopping-or-losing-the-stream). Drafts last only for the current window. |
| You are unsure which tools ran | [Review the interrupted task](docs/windows.en.md#review-an-interrupted-task) in the original chat. Check any uncertain result before trying again. |
| A response arrives but the chat fails to save | [Retry saving](docs/windows.en.md#unsaved-session) the chat and plan without sending the question or running tools again. |
| Two windows edit the same chat | CareerTask checks for changes when sending, after approval and before automatic retries. [Compare both versions](docs/windows.en.md#view-one-session-in-two-windows) and keep a local copy if they conflict. |
| You need room to read a job description alongside long code | Extra controls move into [More](docs/windows.en.md#shortcuts-in-small-windows). Press [F11](docs/windows.en.md#toggle-full-screen-and-return) in the code, tool or patch viewer to toggle full screen and keep your place. |
| You need the exact JSON | Copy the original [assistant reply](docs/windows.en.md#copy-an-assistant-reply-or-code) or [tool output](docs/windows.en.md#inspect-and-copy-raw-tool-text) from the formatted preview. Duplicate keys, number formats and line breaks stay intact. |

At startup, CareerTask skips [unreadable chat files](docs/windows.en.md#find-a-missing-session) and opens the remaining chats. Enable [Developer mode](docs/developers.en.md) in the same window to change the model budget and inspect the current run.

> [!IMPORTANT]
> Standard desktop sessions and career profiles are stored locally. Requests send relevant messages, material and tool output to DeepSeek and may incur charges. Keep your API key and private data out of shared workspaces. Enable local commands only in trusted folders. Search needs separate configuration. Keep local launch links and personal profiles private.

[![CareerTask Agent. Build a résumé from evidence and review your tasks step by step.](docs/images/brand-en.svg)](docs/images/brand-en.svg)

## Trace a résumé suggestion to its source

Try the [fictional student résumé](examples/career/student_resume.md) with the [internship posting](examples/career/agent_backend_internship.md). Paste the material and choose **Job fit**.

1. **Confirm facts.** Check your own responsibilities against the quoted source. Job requirements stay separate from your experience.
2. **Review suggestions.** Claims about your work must cite confirmed facts. General advice appears separately. Ask follow-up questions if the evidence is thin.
3. **Correct and export.** Changing a fact marks affected reports as outdated. Regenerate and review the report before exporting. A repeat export checks the existing file to protect your edits.

When you [switch reports](docs/career.en.md#check-notices-for-the-current-report) in the v0.4.2 Qt app, the previous export path and review prompts clear, even for reports with the same name. Career mode limits tools to profiles, reports, plans and related tasks. You decide whether to apply. See the [Career walkthrough](docs/career.en.md).

## Stay in control of file changes

Check the tool name, destination and arguments before allowing a write. Rejecting skips one request. Stopping ends the rest of the turn and keeps a record of completed actions. Local commands run with your system user's permissions. Enable them only in trusted folders.

The desktop shortcut and `python main.py` open Qt. The optional [Web workspace](docs/workbench.en.md) runs separately from the v0.4.2 source on your computer. Wait until tasks and approvals finish, then switch without refreshing the page. Your draft stays in the editor. Web shares chats with the CLI in the same mode. Qt saves its own chats per workspace.

<details>
<summary>Review a Web tool request and work in a narrow window</summary>

**File approval** · This offline example uses a temporary workspace. For a `write_text_file` request, check that `hello.txt` is the intended destination and `Hello` is the entire text you want to write. An existing file could be overwritten. Approve once, reject this request or stop the turn.

[![Web approval dialog for writing Hello to hello.txt, with full arguments and controls to allow, reject or stop](docs/images/approval-en.png)](docs/images/approval-en.png)

**Narrow window** · Start a new chat. Choose **Explore the project**, **Review code** or **Make a plan**. You can also type a question in the editor at the bottom.

[![Narrow Web workspace with three shortcuts, a language switch and a message editor](docs/images/narrow-en.png)](docs/images/narrow-en.png)

[Enlarge the narrow view](docs/images/narrow-en.png) · [Keep a local copy after a conflict](docs/workbench.en.md#keep-a-local-copy-after-a-conflict) · [Workspace and command permissions](docs/usage.en.md)

</details>

## Developer quick start

Python 3.10 is the recommended and minimum version for day-to-day development. The [desktop source guide](docs/desktop-en.md#run-from-source) uses Python 3.12 to match the package builds. **On all Macs and on ARM64 devices running Ubuntu 22.04 or Debian 12**, follow the guide's platform-specific Qt steps instead of installing the `desktop` extra.

For other supported desktop environments, run these commands from the repository root in a virtual environment.

```sh
python -m pip install -e ".[desktop]"
python examples/developers/offline_agent.py
python main.py
```

The example uses a temporary directory and needs no API key. The last command opens Qt. Enter your own [DeepSeek API key](https://platform.deepseek.com/api_keys) for live requests. Close any installed copy first because it shares the local profile. Qt Widgets runs in its own window without a browser or local port. Avoid opening the same workspace twice.

**Desktop improvements in v0.4.1**

- Qt checks interrupted turns and chats. Rolled-back questions can return to the editor. If a tool might have run, check the record before repeating it.
- In Qt, use [Find](docs/windows.en.md#find-text-in-detail-and-approval-windows) in code, tool or patch approval windows to jump to a function, field or file name.
- If **Stop and quit** encounters a save error or conflict, return to Qt to [recover the rolled-back question](docs/windows.en.md#recover-a-question-after-stopping-or-losing-the-stream).

| Entry point | Career | General |
| --- | --- | --- |
| Native desktop | `python main.py` and select Career | Choose General in Settings |
| [Command line](docs/usage.en.md#save-and-exit-the-cli) | `python main.py cli --career` | `python main.py cli` |
| Optional Web workspace | `python main.py web --career` | `python main.py web` |

The optional clients have their own [source configuration](docs/usage.en.md).

### Inside the agent

Qt, Web and the CLI use the same runtime. The interface handles interaction, the runtime coordinates the model, plan and tools, and the career layer tracks evidence and persistence. See the [architecture and design decisions](docs/architecture.en.md).

| Component | What it does |
| --- | --- |
| [Qt workspace](src/deepseek_agent/desktop/window.py) | Keeps interaction on the Qt event loop and runs the agent on a worker thread. Text updates arrive in batches. The first page contains the latest 60 messages. Each workspace keeps its own chats, plans and career profile. |
| [Tool discovery](src/deepseek_agent/tools/discovery.py) | Offers optional on-demand tool loading with `AGENT_TOOL_MODE=search`. The default supplies complete definitions. In General mode with search offline, the first request goes from 10 tool definitions to 6, or 6,291 to 3,450 bytes of compact UTF-8 JSON. Discovery can add a model round trip. |
| [Tool feedback](src/deepseek_agent/runtime/tool_feedback.py) | Detects repeated requests by tool name and normalized arguments. Blocks identical retries after repeated failures or an uncertain result. The cutoff is two consecutive failures. A rejected or uncertain operation cannot run again with the same arguments in that turn. |
| [Search and verify sources](docs/usage.en.md#search-and-verify-source-text) | When running from source, configure Tavily in the CLI or Web client to search Chinese and English sources in parallel and check page text in batches. Stopping need not wait for the network. A timeout before submission leaves the automatic allowance intact. Submitted requests may incur charges. |
| [Streaming workspace](docs/workbench.en.md#tool-approvals) | NDJSON separates text, tools, plans and final status. Start with the latest 60 messages and load earlier pages on demand. After stopping, distinguish completed, rejected, skipped and uncertain operations. |
| [Career context](src/deepseek_agent/career/context.py) | Tracks facts and their dependencies in SQLite and selects relevant evidence for the conversation. The profile JSON attached automatically is limited to 8,000 characters. Retrieve full sources separately. |
| [Offline evaluation](evals/career/README.en.md) | Checks state changes, tool calls and exports against 14 synthetic cases across 30 turns. Live model quality requires separate evaluation. |

The [Python API guide](docs/developers.en.md) covers paginated tool history, session metadata, redacted copies and recovery from interrupted turns. Start with the [offline example](examples/developers/offline_agent.py) or inspect the [CI workflow](.github/workflows/tests.yml) for the full check sequence.

- [Read session metadata and edit titles](docs/developers.en.md#list-sessions-and-rename-them), [page through tool status](docs/developers.en.md#page-through-tool-status) and [redact sensitive fields in a copy](docs/developers.en.md#redact-fields-in-a-history-copy). The source Web client can [retry saving](docs/workbench.en.md#retry-saving-the-current-session) independently.
- If tools or the career profile fail to initialize, continue in the same chat. [Check which turn failed](docs/developers.en.md#detect-initialization-failures) to avoid displaying a previous turn’s output.
- If streaming disconnects while sending a step limit notice, [inspect the turn and tool results](docs/developers.en.md#check-the-outcome-if-a-limit-notice-fails) before attempting the operation again.

[Build for Windows](docs/windows.en.md#build-from-source) · [Build for macOS and Ubuntu](docs/desktop-packages.en.md#maintainer-builds)

<details>
<summary>Run code checks and offline evaluations</summary>

On all Macs and on ARM64 devices running Ubuntu 22.04 or Debian 12, install [the required Qt version](docs/desktop-en.md#run-from-source) first. Replace the first command below with `python -m pip install -e ".[dev]"` to keep that version.

```sh
python -m pip install -e ".[dev,desktop]"
python packaging/desktop.py --self-check
python -I packaging/linux/test_build.py
python -m ruff check src tests
python -m mypy
python -m coverage run tests/run_suite.py
python -m coverage report
python -m deepseek_agent.evaluation.career_cli --compare-controls --repeat 2
```

The desktop self-check uses a temporary workspace. The real SDK receives a simulated stream locally and the agent calls a calculator and returns its result. No API key or internet connection is needed. Before using a paid model, check [evaluation budgets and controls](evals/career/README.en.md).

Local tests skip the container integration case if Docker or the image is unavailable. On every push to `master_wyf`, GitHub Actions pulls `python:3.10-slim` on Ubuntu and runs the [Docker integration and POSIX file protection checks](.github/workflows/tests.yml) in a separate job. Any skipped test in that job causes it to fail.

</details>

[Configuration](docs/usage.en.md) · [Architecture](docs/architecture.en.md) · [Project history](docs/history.en.md) · [Report an issue](https://github.com/YufeiWang-cn/career-task-agent/issues)
