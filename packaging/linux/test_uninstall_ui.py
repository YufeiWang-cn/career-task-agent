"""Run the installed Qt client in a throwaway Actions login and virtual display."""

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

PACKAGE = "career-task-agent"
APP = Path("/opt") / PACKAGE / "CareerTask"
AGENT = "/usr/lib/policykit-1-gnome/polkit-gnome-authentication-agent-1"
HOME = Path("/home/ctdesktop")
PROFILE = HOME / ".local/share" / PACKAGE
WORKSPACE = HOME / "CareerTaskWorkspace"
PREFERENCES = (PROFILE / "settings.json", PROFILE / "language.txt")
FAILED = "Removal could not be confirmed. Personal settings were kept."
CLOSE = "Close"


def fixture():
    workspace_id = hashlib.sha256(os.fsencode(WORKSPACE)).hexdigest()
    storage = PROFILE / "workspaces" / workspace_id / "data/career/default"
    return {
        PREFERENCES[0]: json.dumps({"schema": 1, "mode": "career", "workspace": str(WORKSPACE)}),
        PREFERENCES[1]: "en\n",
        PROFILE / "usage.sqlite3": "Usage",
        PROFILE / "logs/run.log": "Log",
        storage / "sessions/check.json": '{"text":"原文 Original conversation"}',
        storage / "profile.sqlite3": "Career profile",
        WORKSPACE / "Resume.txt": "简历 / Resume",
    }


def check_files(cleared=False):
    for path, value in fixture().items():
        if cleared and path in PREFERENCES:
            assert not path.exists(), path.name
        else:
            assert path.read_text(encoding="utf-8") == value, path.name


def children(node):
    for index in range(node.get_child_count()):
        child = node.get_child_at_index(index)
        if child is not None:
            yield child


def descendants(node):
    for child in children(node):
        yield child
        yield from descendants(child)


def find(process, name="", role=None, *, checked=None):
    """Match only the process this test started in the private Xvfb session."""
    end = time.monotonic() + 30
    loop = GLib.MainContext.default()
    roles = set()
    while time.monotonic() < end:
        # AT-SPI queues child and state changes while the Qt/GTK dialogs transition.
        while loop.pending():
            loop.iteration(False)
        if process.poll() is not None:
            raise RuntimeError(f"Exited while waiting for {name or role}: {process.returncode}")
        try:
            for app in children(Atspi.get_desktop(0)):
                if app.get_process_id() != process.pid:
                    continue
                for item in descendants(app):
                    item_role = item.get_role()
                    roles.add(item_role.value_nick)
                    if role is not None and item_role != role:
                        continue
                    if name and not (item.get_name() or "").startswith(name):
                        continue
                    state = item.get_state_set()
                    if not state.contains(Atspi.StateType.SHOWING):
                        continue
                    if checked is None or state.contains(Atspi.StateType.CHECKED) is checked:
                        return item
        except GLib.Error:
            # The outgoing modal may still appear in the accessibility tree.
            pass
        time.sleep(0.15)
    raise RuntimeError(f"Timed out waiting for {name or role}. Roles seen: {sorted(roles)}")


def click(process, label):
    control = find(process, label, Atspi.Role.PUSH_BUTTON)
    assert control.get_action_iface().do_action(0), label


def authenticate(agent, action, password):
    if action == "cancel":
        click(agent, "Cancel")
        return
    field = find(agent, role=Atspi.Role.PASSWORD_TEXT)
    assert field.get_process_id() == agent.pid
    assert field.get_editable_text_iface().set_text_contents(password)
    click(agent, "Authenticate")


def main():
    if (
        not __debug__
        or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        or not os.environ.get("DISPLAY", "").startswith(":")
        or os.geteuid() == 0
        or Path.home() != HOME
        or Path.cwd() != HOME
        or "XDG_DATA_HOME" in os.environ
    ):
        raise RuntimeError("Only run via the disposable hosted desktop check")
    action = sys.argv[1]
    password = sys.stdin.readline().rstrip("\n")
    assert len(password) == 48
    assert action in ("unavailable", "cancel", "keep", "clear")
    if action == "unavailable":
        for path, value in fixture().items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as output:
                output.write(value)
    check_files()
    Atspi.init()
    agent = None
    if action != "unavailable":
        agent = subprocess.Popen([AGENT])
    app = subprocess.Popen([APP])
    try:
        click(app, "Uninstall options")
        choice = find(app, "Clear personal settings", Atspi.Role.CHECK_BOX)
        assert not choice.get_state_set().contains(Atspi.StateType.CHECKED)
        if action != "keep":
            assert choice.get_action_iface().do_action(0)
            find(app, "Clear personal settings", Atspi.Role.CHECK_BOX, checked=True)
        click(app, "Quit and uninstall")
        if agent:
            find(agent, "Cancel", Atspi.Role.PUSH_BUTTON)
            check_files()  # Even the checked case must keep settings while authorization is pending.
            authenticate(agent, action, password)
        expected = {
            "unavailable": FAILED,
            "cancel": FAILED,
            "keep": "Uninstalled. Your personal settings were kept.",
            "clear": "Uninstalled. Personal settings were cleared.",
        }
        find(app, expected[action])
        click(app, CLOSE)
        assert app.wait(timeout=15) == 0
        check_files(cleared=action == "clear")
        query = subprocess.run(
            ["dpkg-query", "-W", "-f=${Status}", PACKAGE], capture_output=True, text=True,
        )
        if action in ("unavailable", "cancel"):
            assert APP.is_file() and query.stdout == "install ok installed"
        else:
            assert not APP.exists()
            assert query.returncode == 1 or query.stdout == "deinstall ok config-files"
        print(f"PASS Qt + pkexec {action}, user files verified", flush=True)
    finally:
        for process in (app, agent):
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


if __name__ == "__main__":
    main()
