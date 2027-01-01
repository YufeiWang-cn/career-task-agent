#!/bin/bash
# Only a disposable Actions VM. Do not use the runner account, a real desktop,
# a stored password, a policy exception or a replacement for pkexec.
set -euo pipefail
[[ $EUID != 0 && ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ${RUNNER_OS:-} == Linux && -d /run/systemd/system && ! -f /.dockerenv ]]
candidate=$1
package=career-task-agent
[[ $(dpkg-deb --field "$candidate" Package) == "$package" ]]
[[ $(dpkg-deb --field "$candidate" Architecture) == "$(dpkg --print-architecture)" ]]
[[ ! -e /opt/$package && ! -L /opt/$package ]]
if dpkg-query -W "$package" 2>/dev/null; then
    echo "Refusing to replace an installed package" >&2
    exit 1
fi

sudo -n env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    policykit-1-gnome policykit-1 dbus-x11 xvfb xauth at-spi2-core python3-gi gir1.2-atspi-2.0
probe=ctdesktop
home=/home/$probe
[[ ! -e $home && ! -L $home ]]
if getent passwd "$probe"; then exit 1; fi
# Use Ubuntu's normal administrator challenge on an isolated login session.
sudo -n useradd -m -G sudo -s /bin/bash "$probe"
cleanup() {
    sudo -n passwd -l "$probe" >/dev/null
    sudo -n loginctl terminate-user "$probe" || true
    sudo -n userdel "$probe"
}
trap cleanup EXIT
sudo -n install -m 0644 packaging/linux/test_uninstall_ui.py "$home/check.py"
# Never write the disposable fixture's password to a file, command line or log.
set +x
password=$(/usr/bin/python3 -I -c 'import secrets; print(secrets.token_hex(24))')
printf '%s:%s\n' "$probe" "$password" | sudo -n chpasswd
for action in unavailable cancel keep clear; do
    if [[ $action == unavailable || $action == clear ]]; then
        sudo -n dpkg --install "$candidate"
    fi
    echo "Testing installed desktop uninstall ($action)"
    printf '%s\n' "$password" | sudo -n systemd-run --quiet --collect --wait --pipe \
        --uid="$probe" --working-directory="$home" -p PAMName=login -p RuntimeMaxSec=160 \
        --setenv=HOME="$home" --setenv=LANG=C.UTF-8 --setenv=QT_QPA_PLATFORM=xcb \
        --setenv=QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 --setenv=RUNNER_ENVIRONMENT=github-hosted \
        /usr/bin/xvfb-run -a /usr/bin/dbus-run-session -- /usr/bin/python3 -I "$home/check.py" "$action"
    if [[ $action == keep || $action == clear ]]; then
        [[ ! -e /opt/$package && ! -e /usr/share/applications/$package.desktop ]]
        [[ ! -e /usr/share/icons/hicolor/scalable/apps/$package.svg ]]
    fi
done
