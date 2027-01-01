# CareerTask Agent · Desktop guide

[Project home](../README.en.md) · [中文使用说明](desktop-zh.md) · [Platform and build matrix](desktop-platforms.md) · [Official downloads](https://github.com/YufeiWang-cn/career-task-agent/releases) · [Installation guide](desktop-packages.md)

CareerTask helps you turn project experience into résumé bullets, check recommendations against your own words, and review changes to local files before approving them. **The current source supports English and Simplified Chinese (简体中文).** CareerTask remembers your choice. Your résumé, messages and source documents stay in their original language.

[![Career workspace in English showing the library search project and the language button at bottom right](images/desktop-en.png)](images/desktop-en.png)

Select the screenshot to enlarge it. The example uses a fictional library project and scripted offline replies. The chat preserves the original messages.

## Switch languages

Wait for the current task to finish before switching.

| Interface | Where to switch | What persists |
| --- | --- | --- |
| Standard Qt | Top right during initial setup or bottom right next to **About** in the workspace. Select **English / 中文** for English or **简体中文** for Chinese. | Qt and Tk share your local preference. |
| Classic Tk (source only) | **English** or **中文** next to **Find** at the top. | Reopen the other app to pick up the shared preference. |
| [Optional Web workspace](workbench.md) (local development build) | **English** or **简体中文** next to the model selector at the top. | The Web service reads the shared Qt and Tk preference at startup. Finish the current task and any approvals before switching. |
| Experimental Windows 7 client | **English** or **简体中文** above **Check for updates** at the bottom of the sidebar. | This app saves its own language preference. Chats, drafts and the API key expire on exit. |

The Windows installer language applies to setup and removal. Choose the app language separately. System file dialogs follow the operating system. The experimental client supports text chat but lacks file tools, résumé import and career profiles.

## Balance and token usage

**Available in the current Qt source build.** The top right of the workspace shows the DeepSeek balance for the configured API key. Select **Balance · Usage** to see top-ups, grants and the last update time. **Account ↗** opens the [DeepSeek platform](https://platform.deepseek.com/) in your default browser. Sign in there if needed. The link never contains your API key. Check that the signed-in account owns the key you use in CareerTask.

[![Local token usage showing date and model filters, input and output tokens, and each day's share](images/usage-en.png)](images/usage-en.png)

The screenshots use fictional balances and usage. CareerTask checks the [balance API](https://api-docs.deepseek.com/api/get-user-balance/) in the background when the workspace opens and after a turn reports usage. Select **Refresh balance** to check again. A failed check shows the last known balance or an unavailable status.

- Start with the last 30 days, choose today, this week or this month, or pick an inclusive range in the calendars.
- Select **Daily**, **Weekly** or **By model**. Weeks start on Monday and include only the selected dates. Filter by requested model to isolate its usage.
- Each model call with a [reported token count](https://api-docs.deepseek.com/quick_start/token_usage/) counts once. One question may require multiple calls. Estimates and missing reports from interrupted streams are excluded.
- The local totals combine all keys and workspaces used in this Qt app. The profile's `usage.sqlite3` stores daily totals per requested model, without keys or message content. It cannot reconstruct earlier history or activity on other devices or clients. Use DeepSeek for account-wide billing.

## Get the bilingual preview

**The six public v0.3.0 installers do not include language switching.** [Run from source](#run-from-source) or use a preview package supplied by the maintainer. A preview may have the same version number as the public release. Match the build commit and SHA-256 before installing. The in-app updater lists official releases only.

The published v0.3.0 Mac downloads use PySide6 binaries that require macOS 15. Do not use those images on macOS 13 or 14. Native Windows ARM64 and the additional Linux ARM64 package for older systems are also preview builds.

## Run from source

[Download the master_wyf ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) and extract it. Open the project root and use a fresh Python 3.12 environment.

- **Windows 10/11 and standard Linux targets** can use `python -m pip install -e ".[desktop]"`. Use native ARM64 Python on Windows ARM64.
- **On the systems below**, run `python -m pip install -e .` and then the matching command. These builds need a specific Qt version. Keep `.[desktop]` out of this environment.

| System | Qt dependencies |
| --- | --- |
| macOS 13+ (Intel / Apple Silicon) | `python -m pip install --only-binary=:all: --require-hashes -r packaging/macos/macos13.txt` |
| Ubuntu 22.04 / Debian 12 ARM64 | `python -m pip install --only-binary=:all: --require-hashes -r packaging/linux/jammy-arm64.txt` |

Run `python main.py` to open Qt. Close the installed app first because both use the same local profile. Classic Tk requires Tk and a [separate configuration](usage.md). Run `python main.py classic --career` for Career mode.

The [Windows 7 client](../apps/windows-legacy/) uses WPF. On 64-bit Windows with .NET Framework 4.8, open Windows PowerShell 5.1 in the repository root and run `.\packaging\windows-legacy\build.ps1 -SelfCheck`. Open the resulting `CareerTaskLegacy.exe` in the build directory printed by the script.

## Choose a preview package

| Device | Package | How to install |
| --- | --- | --- |
| Windows 10/11 x64 | Setup EXE | Run setup as the current user. Choose the folder and optional desktop shortcut. |
| Windows on ARM64 | Setup EXE ending in `-arm64.exe` | Use the native package on ARM64 Windows. |
| Windows 7 SP1 x86/x64 | Legacy Setup EXE, experimental | Requires .NET Framework 4.8. See the limits below. |
| macOS 13 or later | DMG for Intel x86_64 or Apple Silicon arm64 | Drag CareerTask to Applications. Hardware and minimum-OS verification are separate. |
| Ubuntu 22.04/24.04 or Debian 12/13 x64 | amd64 DEB | Open the DEB with your software installer. |
| Ubuntu 22.04 or Debian 12 ARM64 | jammy-arm64 DEB | Use the build for older system libraries. |
| Ubuntu 24.04 or Debian 13 ARM64 | arm64 DEB | Use the standard ARM64 package. |

Windows installers are unsigned. The Mac app is not notarized. Compare the downloaded file with the matching SHA-256 from the same trusted build. If the file differs or its origin is unclear, stop. The compatibility matrix describes targets and validation methods. A successful build alone does not establish support on every desktop.

## Start a conversation

1. Choose your language at first setup. You can change it later at the bottom right of the workspace. Get a [DeepSeek API key](https://platform.deepseek.com/api_keys). In the standard app, choose a workspace outside the application and private data folders. Use a folder dedicated to your task.
2. Select **Career** or **General**. Windows protects a saved key for the current Windows user. On macOS and Linux, re-enter the key at startup. The legacy client keeps the key only until exit.
3. Pick an example, review the text, then send. Chat and relevant material go to DeepSeek and may incur charges. Never paste passwords or access tokens. The model is instructed to honor an explicit language request, otherwise follow the question. Language switching leaves original messages, quotations, source documents and code intact.

## Career

Choose **Import résumé** and select a PDF, DOCX, Markdown or text file. If it is outside your workspace, review the copy prompt. Sending the prepared message starts the review. For a first résumé, try “Ask me one question at a time about a single project. Use only facts I confirm.”

Review source quotations before saving facts in **Career memory**. In **Career reports**, compare revisions against their evidence, then accept, reject or export Markdown. Approval changes the review status only. After changing the report language or evidence, export to a new name. The app will not overwrite an existing report. Old files remain in their original language.

## General and developer tools

Ask “Read this project without editing it. List the entry points and main dependencies. Propose a plan and wait for my approval.” Inspect tool arguments, file paths and proposed changes before approving. Use **Full screen** to read code, differences and tool results. In Qt, F11 toggles full screen, Ctrl+F finds text, and Ctrl+L focuses the editor.

Use **Settings → Developer mode** for tool loading, model budgets and custom instructions. Approvals still apply. The classic Tk interface is available from the source installation. The standard installers start Qt. See the [developer guide](developers.md) for source entry points.

## Updates, removal and data

**Check for updates** reads official GitHub release information. It does not install software automatically. If rate-limited, open the official release page manually. Temporary previews do not appear in the updater.

Keep a copy of unsent drafts, quit the app and back up your workspace and profile. Install the same package family over the existing installation. On Mac replace the app in Applications. On Linux use the matching DEB through the software installer. Use Windows Installed apps, move the Mac app to Trash, or remove the Linux package through the software manager to uninstall.

| System | Standard profile |
| --- | --- |
| Windows | `%LOCALAPPDATA%\CareerTask` |
| macOS | `~/Library/Application Support/CareerTask` |
| Linux | `$XDG_DATA_HOME/career-task-agent` or `~/.local/share/career-task-agent` |

Keep the profile and workspace separate from program files. Removing the application is not a request to erase either. Keep backups private.

## Windows 7 experimental client

The WPF client offers Career and General text conversations, templates, full-screen reading and update checking. It does not run workspace tools, import files or maintain the standard app's persistent career profile. Copy anything you need before quitting. Chats, drafts and the API key are in memory. An older Windows system can fail to connect to GitHub or DeepSeek. Do not disable certificate checks. Installation, startup, network access, upgrade and removal on actual Windows 7 SP1 systems still need validation.
