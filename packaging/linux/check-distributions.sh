#!/bin/bash
# Native runners only. Do not mount the checkout, home or Docker socket in a test container.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $(dpkg --print-architecture) == "$ARCH" ]]
files=("$PWD"/dist/CareerTask-*-linux-"$VARIANT".deb)
[[ ${#files[@]} == 1 && -f ${files[0]} ]]
candidate=${files[0]}

# The rehearsal workflow verifies the published digest before passing this file.
# A real upgrade must not fall through to the same-version fixture in test-upgrade.sh.
baseline=${CAREERTASK_BASELINE_041:-}
if [[ -n $baseline ]]; then
    [[ $baseline == /* && -f $baseline && ! -L $baseline ]]
    [[ ${baseline##*/} == "CareerTask-0.4.1-linux-$VARIANT.deb" ]]
    [[ $(dpkg-deb --field "$baseline" Version) == 0.4.1 ]]
    dpkg --compare-versions "$(dpkg-deb --field "$candidate" Version)" gt 0.4.1
fi

check_image() {
    local prior
    local sources=("$2")
    if [[ -n $baseline ]]; then sources+=("$baseline"); fi
    for prior in "${sources[@]}"; do
        echo "::group::Upgrade $VARIANT on $1 from ${prior##*/}"
        docker run --rm --platform "linux/$ARCH" -e GITHUB_ACTIONS -e RUNNER_ENVIRONMENT \
            -v "$PWD/packaging/linux/test-upgrade.sh:/check.sh:ro" \
            -v "$candidate:/input/candidate.deb:ro" -v "$prior:/input/previous.deb:ro" \
            "$1" bash /check.sh
        echo "::endgroup::"
    done
}

if [[ $VARIANT == amd64 || $VARIANT == jammy-arm64 ]]; then
    echo "The 0.3.0 build requires newer glibc. Retain the earlier-version fixture."
    check_image ubuntu:22.04 "$candidate"
    check_image debian:12-slim "$candidate"
fi

if [[ $VARIANT == amd64 || $VARIANT == arm64 ]]; then
    case "$ARCH" in
        amd64) sha=030566016a94a2ceb9c5c7a247312efce0da24484bccfb1103473453330c106f ;;
        arm64) sha=041877e344ec5f889f20db3f5532e672b564d78b7b5d75b78f2fa2ca1aaa9895 ;;
        *) exit 1 ;;
    esac
    previous="$RUNNER_TEMP/CareerTask-0.3.0-linux-$ARCH.deb"
    curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 --max-time 180 \
        "https://github.com/YufeiWang-cn/career-task-agent/releases/download/v0.3.0/${previous##*/}" \
        -o "$previous"
    printf '%s  %s\n' "$sha" "$previous" | sha256sum --check
    check_image ubuntu:24.04 "$previous"
    check_image debian:13-slim "$previous"
fi

echo "::group::Verify graphical uninstall of $VARIANT on the native runner"
bash packaging/linux/check-uninstall.sh "$candidate"
echo "::endgroup::"
