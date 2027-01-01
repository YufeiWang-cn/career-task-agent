# CareerTask Agent

[简体中文](README.md) · [Desktop guide](docs/desktop-en.md) · [Run from source](docs/desktop-en.md#run-from-source) · [Developer quick start](#developer-quick-start) · [Report an issue](https://github.com/YufeiWang-cn/career-task-agent/issues)

**Turn project experience into a résumé you can back up. Review a plan before an agent changes your files.** CareerTask brings both workflows into a native desktop app powered by DeepSeek.

**English and Simplified Chinese** are available in the current source. Choose **English / 中文** at the top right during initial setup or next to **About** at the bottom right of the workspace. Select **简体中文** to switch back. CareerTask remembers your choice and leaves your documents, chat history and code intact.

[Download the latest source ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) · [Choose your platform](docs/desktop-en.md#choose-a-preview-package)

> The six [public v0.3.0 installers](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) have a Chinese interface only. To use English, run the current source or use a bilingual preview supplied by the maintainer. Preview builds can carry the same version number. Check the build commit and SHA-256.

**Balance and usage** · The Qt source build shows your DeepSeek balance in the workspace. Open [Usage](docs/desktop-en.md#balance-and-token-usage) for local token counts by day, week, date range or model. **Account ↗** opens the official platform. The screenshots use demo figures.

## Career

Start with a résumé or a single project. Import a PDF, DOCX, Markdown or text file, compare it with a job description, and practice answering questions about your role.

[![Career workspace in English showing a résumé bullet for a library search API](docs/images/desktop-en.png)](docs/images/desktop-en.png)

In this fictional conversation, the applicant adds a detail about 5,000 sample records. The revised bullet makes clear what the number measures. The example uses scripted offline replies. Select the screenshot to enlarge it.

**Try asking** “Interview me about one project. Ask one question at a time and use only details I confirm.”

- **Career memory** keeps the original quotations behind your confirmed facts.
- In **Career reports**, review suggestions, inspect their evidence and export Markdown. Updating a fact marks dependent reports as outdated. Existing exports are protected from accidental overwrites.
- You decide what to submit. CareerTask does not apply for jobs automatically.

## General

Open a dedicated project folder. Explore the workspace, review code, plan a change or organize documentation. Inspect tool arguments, target paths and proposed edits before approving an operation.

[![General workspace in English with shortcuts to explore a project, plan a task, review code and organize documentation](docs/images/desktop-general-en.png)](docs/images/desktop-general-en.png)

**Try asking** “Read this project without editing it. Show me the entry points and dependencies, then wait for my approval.”

Rejecting a single operation skips that request. Stopping the turn also cancels later steps. Completed actions stay in effect. After an interruption, check any uncertain results before retrying. Use **F11** for full-screen reading and **Ctrl+F** to search in Qt.

Under **Settings → Developer mode**, adjust tool loading, budgets and custom instructions or inspect the current run. Operations that need approval still ask first. Optional search and Docker command isolation are configured separately in the source CLI, Web and classic Tk clients.

## Choose a desktop client

| Client | Where to switch languages | Availability |
| --- | --- | --- |
| Standard Qt | Top right at first setup, then bottom right next to **About** | Windows x64 and ARM64, Intel and Apple silicon Macs, Ubuntu and Debian on x64 and ARM64. See the [preview matrix](docs/desktop-en.md#choose-a-preview-package). |
| Classic Tk | Next to **Find** at the top | Run from source. Qt and Tk share the local language preference. Reopen the other app to pick up a change. |
| Experimental Windows 7 client | Above **Check for updates** in the sidebar | Separate WPF client for Windows 7 SP1 x86/x64 with .NET Framework 4.8. Saves its own language preference. |

The experimental client offers text chat, templates, full-screen reading and update checks. It has no file tools, résumé import or persistent career profiles. Copy anything you need before quitting. Installation, launch, network access, upgrades and removal still need testing on Windows 7 SP1 hardware.

The published v0.3.0 Mac images require macOS 15. New builds target macOS 13 or later. Windows installers are unsigned and the Mac app is not notarized. See [updates, removal and backups](docs/desktop-en.md#updates-removal-and-data).

> [!IMPORTANT]
> Standard desktop sessions and career profiles are stored locally. Requests send relevant messages, material and tool output to DeepSeek and may incur charges. Keep your API key and private data out of shared workspaces. Enable local commands only in trusted folders.

## Developer quick start

Python 3.10 is the recommended and minimum version for day-to-day development. The [desktop source guide](docs/desktop-en.md#run-from-source) uses Python 3.12 to match the package builds. **On all Macs and on ARM64 devices running Ubuntu 22.04 or Debian 12**, follow the guide's platform-specific Qt steps instead of installing the `desktop` extra.

For other supported desktop environments, run these commands from the repository root in a virtual environment.

```sh
python -m pip install -e ".[desktop]"
python examples/developers/offline_agent.py
python main.py
```

The example uses a temporary directory and needs no API key. The last command opens Qt. Enter your own [DeepSeek API key](https://platform.deepseek.com/api_keys) for live requests. Close any installed copy first because it shares the local profile.

| Entry point | Career | General |
| --- | --- | --- |
| Native desktop | `python main.py` and select Career | Choose General in Settings |
| Classic Tk | `python main.py classic --career` | `python main.py classic` |
| Command line | `python main.py cli --career` | `python main.py cli` |
| Optional Web workspace | `python main.py web --career` | `python main.py web` |

The optional clients have their own [source configuration](docs/usage.md) (Chinese). The [Windows 7 client](apps/windows-legacy/) is an independent C# application.

### Inside the agent

| Component | What it does |
| --- | --- |
| [Qt workspace](src/deepseek_agent/desktop/window.py) | Keeps interaction on the Qt event loop and runs the agent on a worker thread. Recent messages load first. |
| [Tool discovery](src/deepseek_agent/tools/discovery.py) | Offers optional on-demand tool loading with `AGENT_TOOL_MODE=search`. The default supplies complete definitions. |
| [Tool feedback](src/deepseek_agent/runtime/tool_feedback.py) | Detects repeated requests by tool name and normalized arguments. Blocks identical retries after repeated failures or an uncertain result. |
| [Career context](src/deepseek_agent/career/context.py) | Tracks facts and their dependencies in SQLite and selects relevant evidence for the conversation. |
| [Offline evaluation](evals/career/README.md) (Chinese) | Checks state changes, tool calls and exports against scripted scenarios. Live model quality requires separate evaluation. |

The [Python API guide](docs/developers.md) (Chinese) covers paginated tool history, session metadata, redacted copies and recovery from interrupted turns. Start with the [offline example](examples/developers/offline_agent.py) or inspect the [CI workflow](.github/workflows/tests.yml) for the full check sequence.
