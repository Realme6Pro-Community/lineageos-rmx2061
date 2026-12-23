#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -eo pipefail
scripts=$(cd "$(dirname "$0")" && pwd)
src=${1:?Usage: sync.sh /absolute/empty/source/path [--upstream | --local-mirrors DIRECTORY]}
shift
[[ $src == /* && $src != *' '* && $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]] || {
    echo 'Use an absolute path without spaces on an unprivileged Linux x86-64 builder.' >&2
    exit 2
}
if (( $# )) && [[ ! ( $# == 1 && $1 == --upstream ) && ! ( $# == 2 && $1 == --local-mirrors ) ]]; then
    echo 'Expected --upstream or --local-mirrors DIRECTORY' >&2
    exit 2
fi
mkdir -p "$src"
[[ -z $(ls -A "$src") ]] || { echo 'Initial sync requires an empty directory.' >&2; exit 2; }
if [[ $(df -Pk "$src" | awk 'END {print $4}') -lt 419430400 ]]; then
    echo 'Need at least 400 GiB free on the build volume.' >&2
    exit 2
fi
tmp=$(mktemp -d)
trap 'rm -f "$tmp/input.xml" "$tmp/resolved.xml"; rmdir "$tmp"' EXIT
python3 "$scripts/manifest.py" --output "$tmp/input.xml" "$@"
cd "$src"
export GIT_TERMINAL_PROMPT=0
repo init --standalone-manifest -u "file://$tmp/input.xml" --git-lfs --no-clone-bundle --depth=1
repo sync -c --no-clone-bundle --no-tags --retry-fetches=2 -j6
repo manifest -r -o "$tmp/resolved.xml"
python3 "$scripts/manifest.py" --resolved "$tmp/resolved.xml"
python3 "$scripts/patches.py" check "$src"
