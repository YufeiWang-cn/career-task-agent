# CareerTask Agent · Desktop guide

[中文使用说明](desktop-zh.md) · [Platform and build matrix](desktop-platforms.md) · [Official downloads](https://github.com/YufeiWang-cn/career-task-agent/releases)

This guide covers the current source and preview builds. The six installers already published for v0.3.0 predate the language switch, Windows ARM64 and the additional Linux compatibility package. Check the build folder and SHA-256 before installing. Preview packages may carry the same product version as the release.

The published v0.3.0 Mac downloads use PySide6 binaries that require macOS 15. Do not use those images on macOS 13 or 14. The table below applies to preview builds only.

## Choose a package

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

## Start in your language

Select **English / 中文** on first setup or at the bottom of the Qt workspace. The classic Tk interface and experimental Windows client also offer a language switch. Changes persist on this computer. The standard interfaces share one preference. The legacy app stores its own. Finish an active task before switching. The installer language controls setup and removal. Choose the app language independently.

1. Get a [DeepSeek API key](https://platform.deepseek.com/api_keys). In the standard app, choose a workspace outside the application and private data folders. Use a folder dedicated to your task.
2. Select **Career** or **General**. Windows protects a saved key for the current Windows user. On macOS and Linux, re-enter the key at startup. The legacy client keeps the key only until exit.
3. Pick an example, review the text, then send. Chat and relevant material go to DeepSeek and may incur charges. Never paste passwords or access tokens. The model is instructed to honor an explicit language request, otherwise follow the question. Language switching leaves original messages, quotations, source documents and code intact.

## Career

Choose **Import résumé** and select a PDF, DOCX, Markdown or text file. If it is outside your workspace, review the copy prompt. Sending the prepared message starts the review. For a first résumé, try “Ask me about one project at a time. Use only facts I confirm.”

Review source quotations before saving facts in **Career memory**. In **Career reports**, compare revisions against their evidence, then accept, reject or export Markdown. Approval changes the review status only. After changing the report language or evidence, export to a new name. The app will not overwrite an existing report. Old files remain in their original language.

## General and developer tools

Ask “Read this project without editing it. Summarize the entry points and propose a plan.” Inspect tool arguments, file paths and proposed changes before approving. Use **Full screen** to read code, differences and tool results. In Qt, F11 toggles full screen, Ctrl+F finds text, and Ctrl+L focuses the editor.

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
