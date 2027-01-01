# CareerTask Agent · Desktop guide

[Project home](../README.en.md) · [中文使用说明](desktop-zh.md) · [Platform and build matrix](desktop-platforms.md#macos-and-linux-packages) · [Official downloads](https://github.com/YufeiWang-cn/career-task-agent/releases) · [Installation guide](desktop-packages.en.md)

CareerTask helps you turn project experience into résumé bullets, check recommendations against your own words, and review changes to local files before approving them. **The v0.4.2 Qt app supports English and Simplified Chinese (简体中文) whether installed or run from source.** CareerTask remembers your choice. Your résumé, messages and source documents stay in their original language.

[![Career workspace in English showing the library search project and the language button at bottom right](images/desktop-en.png)](images/desktop-en.png)

Select the screenshot to enlarge it. The example uses a fictional library project and scripted offline replies. The chat preserves the original messages.

## Switch languages

Wait for the current task to finish before switching.

| Interface | Where to switch | What persists |
| --- | --- | --- |
| Standard Qt | Top right during initial setup or bottom right next to **About** in the workspace. Select **English / 中文** for English or **简体中文** for Chinese. | Qt shares your local preference with the Web workspace. |
| [Optional Web workspace](workbench.en.md) (source only) | **English** or **简体中文** next to the model selector at the top. | The Web service reads the preference it shares with Qt at startup. Finish the current task and any approvals before switching. |

The Windows installer language applies to setup and removal. Choose the app language separately. System file dialogs follow the operating system.

## Balance and token usage

**Available in the v0.4.2 Qt app.** The top right of the workspace shows the DeepSeek balance for the configured API key. Select **Balance · Usage** to see top-ups, grants and the last update time. **Account ↗** opens the [DeepSeek platform](https://platform.deepseek.com/) in your default browser. Sign in there if needed. The link never contains your API key. Check that the signed-in account owns the key you use in CareerTask.

[![Local token usage showing date and model filters, input and output tokens, and each day's share](images/usage-en.png)](images/usage-en.png)

The screenshots use fictional balances and usage. CareerTask checks the [balance API](https://api-docs.deepseek.com/api/get-user-balance/) in the background when the workspace opens and after a turn reports usage. Select **Refresh balance** to check again. A failed check shows the last known balance or an unavailable status.

- Start with the last 30 days, choose today, this week or this month, or pick an inclusive range in the calendars.
- Select **Daily**, **Weekly** or **By model**. Weeks start on Monday and include only the selected dates. Filter by requested model to isolate its usage.
- Each model call with a [reported token count](https://api-docs.deepseek.com/quick_start/token_usage/) counts once. One question may require multiple calls. Estimates and missing reports from interrupted streams are excluded.
- The local totals combine all keys and workspaces used in this Qt app. The profile's `usage.sqlite3` stores daily totals per requested model, without keys or message content. It cannot reconstruct earlier history or activity on other devices or clients. Use DeepSeek for account-wide billing.

## Get the bilingual app

[Download v0.4.2 and its SHA-256 file](../README.en.md#download-v042). Choose one package for your [system and processor](#choose-an-installer). The installer includes Qt and Python. [Run from source](#run-from-source) for the Web workspace. The updater lists official releases only.

The v0.4.2 Mac packages target macOS 13 or later. Since v0.4.1, CareerTask has offered a native Windows 11 ARM64 installer and a Linux ARM64 package for Ubuntu 22.04 and Debian 12. **The older v0.3.0 installers lack language switching.** Their Mac downloads require macOS 15. Do not use those images on macOS 13 or 14.

## Get the bilingual preview

If the maintainer offers a preview, [check the package and build](#choose-a-preview-package) before installing.

## Run from source

[Download the master_wyf ZIP](https://github.com/YufeiWang-cn/career-task-agent/archive/refs/heads/master_wyf.zip) and extract it. Open the project root and use a fresh Python 3.12 environment.

- **Windows 10/11 x64, Windows 11 ARM64 and standard Linux targets** can use `python -m pip install -e ".[desktop]"`. Use native ARM64 Python on Windows ARM64.
- **On the systems below**, run `python -m pip install -e .` and then the matching command. These builds need a specific Qt version. Keep `.[desktop]` out of this environment.

| System | Qt dependencies |
| --- | --- |
| macOS 13+ (Intel / Apple Silicon) | `python -m pip install --only-binary=:all: --require-hashes -r packaging/macos/macos13.txt` |
| Ubuntu 22.04 / Debian 12 ARM64 | `python -m pip install --only-binary=:all: --require-hashes -r packaging/linux/jammy-arm64.txt` |

Run `python main.py` to open Qt. Close the installed app first because both use the same local profile. The [Web workspace](workbench.en.md) uses a [separate configuration](usage.en.md). Run `python main.py web` for General or `python main.py web --career` for Career.

## Choose an installer

| Device | Package | How to install |
| --- | --- | --- |
| Windows 10 (1809+) or 11 x64 | Setup EXE | Run setup as the current user. Choose the folder and optional desktop shortcut. |
| Windows 11 on ARM64 | Setup EXE ending in `-arm64.exe` | Use the native package on ARM64 Windows. |
| macOS 13 or later | DMG for Intel x86_64 or Apple Silicon arm64 | Drag CareerTask to Applications. Hardware and minimum-OS verification are separate. |
| Ubuntu 22.04/24.04 or Debian 12/13 x64 | amd64 DEB | Open the DEB with your software installer. |
| Ubuntu 22.04 or Debian 12 ARM64 | jammy-arm64 DEB | Use the build for older system libraries. |
| Ubuntu 24.04 or Debian 13 ARM64 | arm64 DEB | Use the standard ARM64 package. |

Windows installers are unsigned. The Mac app is not notarized. Compare the downloaded file with the matching SHA-256 from the same trusted build. If the file differs or its origin is unclear, stop. The compatibility matrix describes targets and validation methods. See the [release notes](releases/v0.4.2.md) and [checks for all seven packages](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980) for the scope of testing.

## Choose a preview package

Use the [same system and processor table](#choose-an-installer) for previews. A preview may have the same version number as the public release. Match the build commit and SHA-256 before installing.

## Start a conversation

1. Choose your language at first setup. You can change it later at the bottom right of the workspace. Get a [DeepSeek API key](https://platform.deepseek.com/api_keys). In the standard app, choose a workspace outside the application and private data folders. Use a folder dedicated to your task.
2. Select **Career** or **General**. Windows protects a saved key for the current Windows user. On macOS and Linux, re-enter the key at startup.
3. Pick an example, review the text, then send. Chat and relevant material go to DeepSeek and may incur charges. Never paste passwords or access tokens. The model is instructed to honor an explicit language request, otherwise follow the question. Language switching leaves original messages, quotations, source documents and code intact.

## Career

Choose **Import résumé** and select a PDF, DOCX, Markdown or text file. If it is outside your workspace, review the copy prompt. Sending the prepared message starts the review. For a first résumé, try “Ask me one question at a time about a single project. Use only facts I confirm.”

Review source quotations before saving facts in **Career memory**. In **Career reports**, compare revisions against their evidence, then accept, reject or export Markdown. Approval changes the review status only. After changing the report language or evidence, export to a new name. The app will not overwrite an existing report. Old files remain in their original language.

## General and developer tools

Ask “Read this project without editing it. List the entry points and main dependencies. Propose a plan and wait for my approval.” Inspect tool arguments, file paths and proposed changes before approving. Use **Full screen** to read code, differences and tool results. In Qt, F11 toggles full screen, Ctrl+F finds text, and Ctrl+L focuses the editor.

Use **Settings → Developer mode** for tool loading, model budgets and custom instructions. Approvals still apply. The standard installers start Qt. See the [developer guide](developers.en.md) for source entry points.

## Updates, removal and data

**Check for updates** reads official GitHub release information. It does not install software automatically. If rate-limited, open the official release page manually. Temporary previews do not appear in the updater.

Keep a copy of unsent drafts, quit the app and back up your workspace and profile. Install the same package family over the existing installation. On Mac replace the app in Applications. On Linux use the matching DEB through the software installer. On Windows, run the installer.

### Update now

**If you use v0.4.1 or earlier, install [v0.4.2](../README.en.md#download-v042) manually once.** Starting with v0.4.2, the installed Qt app can download the installer when a newer stable release is available. If you run Qt from source, you can only check for updates and open the release page.

1. Finish your current task. From startup settings, the sidebar or **About**, select **Check for updates**. Checking alone does not download an installer.
2. When a new version appears, select **Update now** to download the package for your system and processor. You can follow the progress and select **Cancel download** while the transfer is running. CareerTask checks the SHA-256 checksum and will not launch a package that fails verification.
3. If you have unsent drafts or unsaved settings, review the prompt before discarding them. To keep them, cancel the exit and copy your drafts or save your settings first. CareerTask exits after successfully handing the package to the operating system.

| System | What happens next |
| --- | --- |
| Windows | For installations registered with Windows, the installer shows progress as it upgrades the app in place. The installer is unsigned, so Windows may display an unknown publisher warning. Verify the source and follow the system prompts. |
| macOS | When the DMG opens, drag CareerTask into Applications and confirm replacement. The app has no Apple notarization. |
| Linux | When the DEB opens, confirm the upgrade in the software installer and authorize it when prompted. |

If **Update now** is unavailable or the package fails to download, verify or open, get a fresh installer and the matching `.sha256` file from the [official release page](https://github.com/YufeiWang-cn/career-task-agent/releases/latest). Verify the file before installing it manually. Keep system protections enabled and never run a file that fails verification.

### Uninstalling and personal data

In v0.4.2, **Clear personal settings** is unchecked by default. Chats, career profiles, usage history, logs and workspace files remain in either case.

- On [Windows](windows.en.md#updates-and-removal), select Uninstall in Installed apps. If you opt in, the uninstaller clears the locally saved API key, mode, workspace path, developer settings and language preference after confirming removal of the executable.
- On [Mac and Linux](desktop-platforms.md#optional-settings-cleanup-during-uninstall), open **Uninstall options** in the installed app's startup settings or About. Settings are cleared only if you opt in and the app confirms successful removal. Cancelling, denying authorization, dragging the app directly to Trash or using the software manager keeps settings.

| System | Standard profile |
| --- | --- |
| Windows | `%LOCALAPPDATA%\CareerTask` |
| macOS | `~/Library/Application Support/CareerTask` |
| Linux | `$XDG_DATA_HOME/career-task-agent` or `~/.local/share/career-task-agent` |

Keep the profile and workspace separate from program files. Keep backups private.
