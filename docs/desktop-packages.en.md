# Choose a CareerTask desktop installer

[简体中文](desktop-packages.md) · **English** · [Home](../README.en.md)

[Windows guide](windows.en.md) · [Run from source](../README.en.md#developer-quick-start) · [v0.4.2 release notes](releases/v0.4.2.md)

**v0.4.2 supports English and Simplified Chinese.** Switch at the top right of setup or beside About at the bottom right of the Qt workspace. Start Web separately from source. [English guide](desktop-en.md) · [简体中文](desktop-zh.md)

## Download v0.4.2 by platform

**Upgrading from v0.4.1 or earlier requires one manual install.** Save drafts, quit, verify the download and install over the older version. For later stable releases use [Update now](desktop-en.md#update-now). See [v0.4.1 notes](releases/v0.4.1.md).

Select one installer matching your system and processor and its matching checksum. Python and Qt are included. These are build targets. For verification coverage see [Windows builds](windows.en.md#build-from-source) and [Mac and Linux verification](desktop-platforms.md#verification).

| Target | Processor | File | Checksum |
| --- | --- | --- | --- |
| Windows 10 1809 or later, Windows 11 | Intel / AMD x64 | [CareerTask-Setup-0.4.2.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2.exe.sha256) |
| Windows 11 | ARM64 native | [CareerTask-Setup-0.4.2-arm64.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-Setup-0.4.2-arm64.exe.sha256) |
| macOS 13 or later | Apple silicon | [CareerTask-0.4.2-macos-arm64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-arm64.dmg.sha256) |
| macOS 13 or later | Intel | [CareerTask-0.4.2-macos-x86_64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-macos-x86_64.dmg.sha256) |
| Ubuntu 22.04 / 24.04, Debian 12 / 13 | Intel / AMD x64 | [CareerTask-0.4.2-linux-amd64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-amd64.deb.sha256) |
| Ubuntu 24.04, Debian 13 | ARM64 | [CareerTask-0.4.2-linux-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-arm64.deb.sha256) |
| Ubuntu 22.04, Debian 12 | ARM64 | [CareerTask-0.4.2-linux-jammy-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb) | [SHA-256](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.4.2/CareerTask-0.4.2-linux-jammy-arm64.deb.sha256) |

Both Mac builds target macOS 13 or later. Windows installers are unsigned and the Mac app lacks Apple notarization. Read [Download and verify](#download-and-verify) first.

<details>
<summary>Older v0.3.0 installers and examples in Chinese</summary>

## Download v0.3.0 by platform

[v0.3.0 release notes](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.3.0) · Older Chinese-only windows for [Career](images/desktop-career.png) and [General](images/desktop-general.png)

Download only the matching installer. Python and Qt are included.

| System | Processor | File |
| --- | --- | --- |
| Windows 10 1809 or later, Windows 11 | Intel / AMD x64 | [CareerTask-Setup-0.3.0.exe](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-Setup-0.3.0.exe) |
| macOS 15 or later | Apple silicon | [CareerTask-0.3.0-macos-arm64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-arm64.dmg) |
| macOS 15 or later | Intel | [CareerTask-0.3.0-macos-x86_64.dmg](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-macos-x86_64.dmg) |
| Ubuntu 24.04 Desktop | Intel / AMD x64 | [CareerTask-0.3.0-linux-amd64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-amd64.deb) |
| Ubuntu 24.04 Desktop | ARM64 | [CareerTask-0.3.0-linux-arm64.deb](https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/CareerTask-0.3.0-linux-arm64.deb) |

> **Mac compatibility correction** Both published v0.3.0 packages use PySide6 6.10.3. Checking the Intel and Apple silicon libraries revealed a macOS 15 minimum. Do not use these older packages on macOS 13 or 14.

</details>

### Download and verify

1. Confirm the [v0.4.2 release](https://github.com/YufeiWang-cn/career-task-agent/releases/tag/v0.4.2) belongs to `YufeiWang-cn/career-task-agent`. Each installer has a matching `.sha256` text file. You do not need the automatic GitHub source archives.
2. Compute the installer SHA-256 and compare all 64 hex digits with the release or checksum file. This checks file consistency but cannot authenticate the publisher.
3. Windows may show an unknown publisher. Mac uses an ad hoc local signature without Apple Developer ID or notarization. The OS may block startup. Stop if the source is uncertain, checksums differ or organization policy forbids installation. Keep system protections enabled.

### Install and remove the standard app

- **Windows** Check system type and version in Settings → System → About. Double-click the EXE and select the installation language, directory and desktop shortcut. About → Manage installation opens the app list. Select whether to clear personal settings in the uninstaller. See the [Windows guide](windows.en.md).
- **Mac** Check About This Mac. Select `arm64` for Apple silicon or `x86_64` for Intel. Open the DMG and drag CareerTask into Applications. Quit before moving it to Trash.
- **Ubuntu and Debian** Check system information for the processor and OS version. On Ubuntu open Settings → System → About. Use `amd64` on Intel or AMD. On ARM64 select `jammy-arm64` for Ubuntu 22.04 or Debian 12 and `arm64` for Ubuntu 24.04 or Debian 13. Open the DEB with the software installer and launch from the app menu. First installation may need network access for dependencies. Remove `career-task-agent` through the software manager. Other Linux distributions remain unverified.

**Upgrades and data** Check for updates lists stable releases. If an older version misses the correct package, select it on the [official release page](https://github.com/YufeiWang-cn/career-task-agent/releases/latest). Save unsent text, back up your workspace and personal data, quit, and install the matching replacement. Removal normally keeps [personal data and workspaces](architecture.en.md). On Mac and Linux, open [Uninstall options](desktop-platforms.md#optional-settings-cleanup-during-uninstall) from the installed app’s setup or About. Opting in clears personal settings only after successful removal is confirmed. Direct removal through Finder or a software manager preserves settings. Mac and Linux require your DeepSeek API key at every launch. Using the model sends relevant content to the provider and can incur charges.

## Maintainer builds

### Validate candidate packages

Manually start [candidate validation](../.github/workflows/preview-packages.yml) from `master_wyf`. When changing packaging scripts or related workflows, commits starting with `ci: 验收候选安装包` can also trigger it. The [seven-package run](https://github.com/YufeiWang-cn/career-task-agent/actions/runs/53184416980) changed `0.4.1` to `0.4.2` only in temporary hosted checkouts. Actions retains the seven test builds and checksums for one day. Signed-in GitHub users may download them. This read-only workflow creates no tags or releases.

Check the [previous installer digests](../packaging/preview.py) first. Validate upgrades from the matching architecture of `v0.4.1` for launch, removal and user data retention. When versions change, update the test version, stable baseline and digests before running.

The official `v0.4.1` requires manual installation for its first upgrade. Windows also simulates an older Qt client from current source, reads the actual installation registration and serves a candidate through mock release metadata and download connections. Verification checks the file, origin mark and launch arguments. The runner upgrades using its build with the same digest. This excludes OS trust prompts. Mac and Linux hand the verified file to the OS. Users must still approve app replacement or DEB installation.

### Build a stable release

Default-branch commits starting with `build: 准备发布 v` trigger [release checks](../.github/workflows/tests.yml), reusing the builds below with one-day artifacts. Verify every job and digest before pushing a version tag.

For accepted candidates, use a commit starting with `build: 发布已验收的 v`. The workflow compares the [acceptance manifest](../packaging/accepted/0.4.2.json) with the original build, application and packaging code, project configuration except the version and SHA-256 of all 14 assets. First confirm normal tests, Docker integration and original package verification succeeded on the default branch. For this release only the first push of `v0.4.2` at the checked current default-branch commit triggers publication. Each of seven installers and seven checksum files is checked in the draft before publication.

The [Windows workflow](../.github/workflows/windows-packages.yml) builds x64 and ARM64 EXEs. See [Windows builds](windows.en.md#build-from-source). Default-branch changes to that workflow, Windows packaging, version checks, downloads or installation also validate file-in-use handling, upgrades, removal and data retention on independent runners. Ordinary pushes retain no installers and publish no release.

The [Mac and Linux workflow](../.github/workflows/desktop-packages.yml) runs manually on the default branch. Two Mac and three Linux packages build on native runners with offscreen Qt self-checks in temporary user directories. Mac verifies and mounts the DMG, checks the enclosed app and tests upgrades and Trash removal in a temporary directory. Linux checks shared libraries, installation and graphical authorization for removal on Ubuntu runners, then upgrades and data retention in Ubuntu and Debian containers. Offscreen checks exclude physical displays, OS security prompts and live model responses.

The default `all` builds and checks only. Select `macos` or `linux` to work on one platform independently. Opt into artifact storage only when needed. Actions retains files for one day and signed-in users may download public repository artifacts. This read-only workflow creates no tags or releases.

For [local platform commands and dependencies](desktop-platforms.md#build-commands), use a separate Python 3.12 environment. Mac needs Xcode Command Line Tools. The Mac targets and the older-distribution Linux ARM64 build have dedicated Qt dependency lists.

Output goes to `dist`. See [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [Qt 6.10 platforms](https://doc.qt.io/qt-6.10/supported-platforms.html) and [Linux runtime libraries](https://doc.qt.io/qt-6.10/linux-requirements.html).

Run `python packaging/desktop.py --self-check` before building. Packaging repeats this on the bundled app. SDK chat completion, streamed tool calls and usage accounting exercise dependencies first loaded during chat. In-memory responses cannot validate actual keys, network or model availability.

### Ubuntu image plugins

Ubuntu 24.04 provides [libtiff6](https://packages.ubuntu.com/en/noble/libs/libtiff6) for amd64 and ARM64. The two 0.2.2 DEBs differed in their dependencies for [Qt’s optional TIFF plugin](https://doc.qt.io/qt-6/qtimageformats-index.html). These rows document the v0.3.0 approach on Ubuntu 24.04. For v0.4.2 consult the corresponding platform run.

| Processor | Original requirement | Build handling |
| --- | --- | --- |
| Intel / AMD x64 | `libtiff.so.5` | Skip the TIFF plugin requiring the old library. No extra legacy library is needed. |
| ARM64 | `libtiff.so.6` | Keep the compatible plugin and check that its libraries load. |

The icon uses ICO. Builds require the ICO plugin and check architecture and dependencies for each bundled image plugin. For `not found` inspect the plugin path and library name on the target. Avoid renaming or linking different library major versions as substitutes.

With development dependencies installed on Windows, macOS or Linux, run this offline packaging rule check. It uses simulated dependency reports and installs no DEB. Actual library resolution and installation checks require Ubuntu on the corresponding architecture.

```bash
python -I packaging/linux/test_build.py
```
