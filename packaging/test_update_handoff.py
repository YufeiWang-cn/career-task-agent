"""Exercise the current Qt updater against real package bytes on a disposable Windows runner.

The published 0.4.1 client predates this updater. Supply its installed identity to
the new source client, substitute the unpublished release feed and intercept the
OS launch. The installation test independently checks and executes the runner build.
"""

import argparse
import json
import os
import sys
from contextlib import ExitStack
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview import BASE, BASELINE, PREVIEW, require, sha256


class LocalDownload:
    """Supply the runner's files through the normal streaming and digest checks."""

    status = 200

    def __init__(self, host, timeout, assets):
        require(host == "github.com", "Unexpected download host")
        self.assets = assets
        self.headers = Message()

    def request(self, method, path, headers):
        require(method == "GET", "Unexpected download method")
        self.file = self.assets["https://github.com" + path]

    def getresponse(self):
        return self

    def __enter__(self):
        self.body = self.file.open("rb")
        return self

    def __exit__(self, *exc):
        self.body.close()

    def close(self):
        pass

    def getheader(self, name):
        return str(self.file.stat().st_size) if name == "Content-Length" else None

    def read1(self, size):
        return self.body.read1(size)


def probe(package, installed, version):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

    from deepseek_agent import update_download, updates
    from deepseek_agent.desktop import update_install
    from deepseek_agent.desktop.updates import _UpdateDialog, check_updates
    from deepseek_agent.i18n import using_language

    tag = "v" + PREVIEW
    files = {f"{BASE}/download/{tag}/{p.name}": p
             for p in (package, package.with_suffix(".exe.sha256"))}
    feed = dict(
        tag_name=tag, draft=False, prerelease=False, html_url=f"{BASE}/tag/{tag}",
        assets=[dict(name=p.name, state="uploaded", size=p.stat().st_size,
                     browser_download_url=url, digest="sha256:" + sha256(p))
                for url, p in files.items()],
    )
    app = QApplication([])
    require(app.platformName() == "offscreen", "Use an isolated Qt surface")
    app.setQuitOnLastWindowClosed(False)
    parent = QWidget()
    with ExitStack() as stack:
        stack.enter_context(using_language("en"))
        stack.enter_context(patch.object(sys, "frozen", True, create=True))
        stack.enter_context(patch.object(sys, "executable", str(installed)))
        require(installed.is_file() and update_install.supports_install(version),
                "Installed EXE and Windows registration must match")
        release = stack.enter_context(patch.object(updates, "_latest_release", return_value=feed))
        stack.enter_context(patch.object(
            update_download, "HTTPSConnection",
            side_effect=lambda host, timeout: LocalDownload(host, timeout, files),
        ))
        launch = stack.enter_context(patch.object(os, "startfile"))
        warning = stack.enter_context(patch.object(QMessageBox, "warning"))
        leave = Mock(return_value=True)
        check_updates(parent, version, leave=leave)
        dialog = parent.findChild(_UpdateDialog)
        poll = QTimer()

        def activate():
            if dialog.install.isVisible() and dialog.install.isEnabled():
                poll.stop()
                dialog.install.click()
            elif not dialog.timer.isActive():
                print(dialog.status.text(), flush=True)
                app.exit(2)

        poll.timeout.connect(activate)
        poll.start(50)
        QTimer.singleShot(60_000, lambda: app.exit(3))
        require(app.exec() == 0, "Qt did not finish update handoff")
        warning.assert_not_called()
        leave.assert_called_once_with()
        launch.assert_called_once()
        require(release.call_count == 2, "Must recheck release before downloading")
        target, verb, arguments, directory = launch.call_args.args
        require(verb == "open" and Path(target).parent == Path(directory), "Unexpected shell handoff")
        return dict(package=target, arguments=arguments)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--installed-exe", type=Path, required=True)
    parser.add_argument("--current-version", choices=[BASELINE], required=True)
    parser.add_argument("--handoff", type=Path, required=True)
    args = parser.parse_args()
    require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_OS") == "Windows"
            and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted",
            "The installed baseline must be on a disposable hosted Windows runner")
    result = probe(args.installer, args.installed_exe, args.current_version)
    with args.handoff.open("x", encoding="utf-8") as file:
        json.dump(result, file)


if __name__ == "__main__":
    main()
