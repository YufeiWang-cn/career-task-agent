#!/bin/bash
# Run only inside a fresh, disposable Ubuntu/Debian Docker container. The
# candidate, prior release and this script are mounted read-only by Actions.
set -euo pipefail
if [[ ! -f /.dockerenv || ${GITHUB_ACTIONS:-} != true || ${RUNNER_ENVIRONMENT:-} != github-hosted ]]; then
    echo "Refusing system installation outside the hosted container" >&2
    exit 1
fi

package=career-task-agent
app=/opt/$package
menu=/usr/share/applications/$package.desktop
icon=/usr/share/icons/hicolor/scalable/apps/$package.svg
candidate=/input/candidate.deb
previous=/input/previous.deb
arch=$(dpkg --print-architecture)
release=$(dpkg-deb --field "$candidate" Version)
for file in "$candidate" "$previous"; do
    [[ $(dpkg-deb --field "$file" Package) == "$package" ]]
    [[ $(dpkg-deb --field "$file" Architecture) == "$arch" ]]
done
for path in "$app" "$menu" "$icon"; do
    [[ ! -e $path && ! -L $path ]]
done
if dpkg-query -W "$package" 2>/dev/null; then
    echo "Refusing to overwrite an existing installation" >&2
    exit 1
fi

# Test same-release rebuilds too. Only the fixture's control version changes.
# On Jammy/Bookworm where no older compatible release exists the fixture is
# made from the candidate. Never modify a published or distributable package.
old=$(dpkg-deb --field "$previous" Version)
if dpkg --compare-versions "$old" eq "$release"; then
    old="$old~upgradecheck"
    dpkg-deb --raw-extract "$previous" /tmp/baseline
    sed -i "s/^Version: .*/Version: $old/" /tmp/baseline/DEBIAN/control
    previous=/tmp/baseline.deb
    dpkg-deb -Znone --build /tmp/baseline "$previous"
fi
dpkg --compare-versions "$old" lt "$release"
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 update -qq
apt-get -o Acquire::Retries=3 install -y --no-install-recommends "$previous" desktop-file-utils
[[ $(dpkg-query -W -f='${Version}' "$package") == "$old" ]]

useradd --create-home --user-group probe
home=/home/probe
profile=$home/.local/share/$package
workspace=$home/CareerTaskWorkspace
workspace_id=$(printf '%s' "$workspace" | sha256sum | cut -d' ' -f1)
storage=$profile/workspaces/$workspace_id/data/career/default
mkdir -p "$storage/sessions" "$workspace"
printf '{"schema":1,"workspace":"%s","mode":"career"}\n' "$workspace" > "$profile/settings.json"
printf 'en\n' > "$profile/language.txt"
printf 'Usage test sentinel\n' > "$profile/usage.sqlite3"
printf '{"text":"原文 Original conversation"}\n' > "$storage/sessions/check.json"
printf 'Career profile test sentinel\n' > "$storage/profile.sqlite3"
printf '简历 / Resume\n' > "$workspace/Resume.txt"
chown -R probe:probe "$profile" "$workspace"
sha256sum "$profile/settings.json" "$profile/language.txt" "$profile/usage.sqlite3" \
    "$storage/sessions/check.json" \
    "$storage/profile.sqlite3" "$workspace/Resume.txt" > /tmp/expected

check_data() {
    runuser -u probe -- sha256sum --check /tmp/expected
}

check_app() {
    desktop-file-validate "$menu"
    test -s "$icon"
    runuser -u probe -- env -i HOME="$home" PATH=/usr/bin:/bin LANG=C.UTF-8 \
        XDG_RUNTIME_DIR="$home" QT_QPA_PLATFORM=offscreen timeout 120 "$app/CareerTask" --self-check
}

check_app
apt-get -o Acquire::Retries=3 install -y --no-install-recommends "$candidate"
[[ $(dpkg-query -W -f='${Version} ${Status}' "$package") == "$release install ok installed" ]]
check_data
check_app
check_data
plugins=$app/_internal/PySide6/Qt/plugins
test -s "$plugins/imageformats/libqico.so"
shopt -s nullglob
for plugin in "$plugins/platforms/libqxcb.so" "$plugins/platforms"/libqwayland*.so \
    "$plugins/imageformats"/lib*.so; do
    report=$(LC_ALL=C LD_LIBRARY_PATH="$app/_internal" ldd "$plugin" 2>&1)
    if [[ $report == *'not found'* ]]; then
        printf '%s\n%s\n' "$plugin" "$report" >&2
        exit 1
    fi
done
dpkg --purge "$package"
for path in "$app" "$menu" "$icon"; do
    [[ ! -e $path && ! -L $path ]]
done
check_data
printf 'PASS %s (%s) %s -> %s and purge\n' "$package" "$arch" "$old" "$release"
